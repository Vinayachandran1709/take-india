BEGIN;

-- typein Release 3, PRODUCTION database only: the way back to schema 10ac00000008.
-- Use it only as docs/RELEASE_3_PRODUCTION_PLAN.md says. It stops and changes nothing
-- when any Release 3 data exists.

-- Give up after 10 seconds instead of making the app wait.
SET LOCAL lock_timeout = '10s';

DO $$ BEGIN
    IF EXISTS (SELECT FROM merchants WHERE slug = 'stage-one-test') THEN
        RAISE EXCEPTION 'Wrong database: this file is for production. Nothing was changed.';
    END IF;
END $$;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000009') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

-- Nobody can add Release 3 data between the check below and the end of this file.
LOCK TABLE merchants, bookings, trial_reminder_deliveries, manual_access_records,
    login_attempts, affiliate_deliveries IN ACCESS EXCLUSIVE MODE;

DO $$ DECLARE found text; BEGIN
    SELECT string_agg(name, ', ') INTO found FROM (
        SELECT 'demo stores' AS name WHERE EXISTS (SELECT FROM merchants WHERE is_demo_store)
        UNION ALL SELECT 'manual access' WHERE EXISTS (
            SELECT FROM merchants WHERE manual_access_until IS NOT NULL)
            OR EXISTS (SELECT FROM manual_access_records)
        UNION ALL SELECT 'partner codes' WHERE EXISTS (
            SELECT FROM merchants WHERE referral_code IS NOT NULL
                OR referral_captured_at IS NOT NULL OR referral_note IS NOT NULL)
            OR EXISTS (SELECT FROM affiliate_deliveries)
        UNION ALL SELECT 'new plan bookings' WHERE EXISTS (
            SELECT FROM bookings WHERE customer_request_id IS NOT NULL)
        UNION ALL SELECT 'new trial emails' WHERE EXISTS (
            SELECT FROM trial_reminder_deliveries WHERE first_attempt_at IS NOT NULL)
        UNION ALL SELECT 'failed sign-ins' WHERE EXISTS (SELECT FROM login_attempts)
    ) AS data;
    IF found IS NOT NULL THEN
        RAISE EXCEPTION 'Release 3 data exists (%). Nothing was changed. Fix forward.', found;
    END IF;
END $$;


-- Running downgrade 10ac00000009 -> 10ac00000008

ALTER TABLE trial_reminder_deliveries DROP COLUMN first_attempt_at;

DROP TABLE affiliate_deliveries;

DROP TABLE login_attempts;

DROP TABLE manual_access_records;

ALTER TABLE bookings
        DROP CONSTRAINT uq_bookings_customer_request,
        DROP COLUMN customer_request_id;

ALTER TABLE merchants
        DROP CONSTRAINT ck_merchants_demo_store,
        DROP CONSTRAINT ck_merchants_referral,
        DROP COLUMN referral_note,
        DROP COLUMN referral_captured_at,
        DROP COLUMN referral_code,
        DROP COLUMN manual_access_until,
        DROP COLUMN is_demo_store;

UPDATE alembic_version SET version_num='10ac00000008' WHERE alembic_version.version_num = '10ac00000009';

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000008') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
