BEGIN;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000005') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


-- Running upgrade 10ac00000005 -> 10ac00000006

ALTER TABLE merchants
        ADD COLUMN customer_cancellations_allowed boolean NOT NULL DEFAULT true,
        ADD COLUMN show_staff_to_customers boolean NOT NULL DEFAULT true,
        ADD COLUMN subscription_plan_id varchar(80),
        ADD COLUMN subscription_amount_paise integer CHECK (subscription_amount_paise > 0),
        ADD COLUMN subscription_legacy_eligible boolean NOT NULL DEFAULT false;

UPDATE merchants SET subscription_legacy_eligible = true
        WHERE razorpay_subscription_id IS NOT NULL;

DROP INDEX uq_batch_schedule_identity;

CREATE UNIQUE INDEX uq_batch_schedule_identity ON batch_schedules
        (service_id, day_of_week, start_time) WHERE one_off_date IS NULL AND is_active;

UPDATE alembic_version SET version_num='10ac00000006' WHERE alembic_version.version_num = '10ac00000005';

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000006') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
