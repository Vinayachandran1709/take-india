BEGIN;

-- typein Release 3, PRODUCTION database only.

-- Give up after 10 seconds instead of making the app wait.
SET LOCAL lock_timeout = '10s';

DO $$ BEGIN
    IF EXISTS (SELECT FROM merchants WHERE slug = 'stage-one-test') THEN
        RAISE EXCEPTION 'Wrong database: this file is for production. Nothing was changed.';
    END IF;
END $$;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000008') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


-- Running upgrade 10ac00000008 -> 10ac00000009

ALTER TABLE merchants
        ADD COLUMN is_demo_store boolean NOT NULL DEFAULT false,
        ADD COLUMN manual_access_until date,
        ADD COLUMN referral_code varchar(64),
        ADD COLUMN referral_captured_at timestamptz,
        ADD COLUMN referral_note varchar(40),
        ADD CONSTRAINT ck_merchants_referral CHECK (
            (referral_code IS NULL) = (referral_captured_at IS NULL)),
        ADD CONSTRAINT ck_merchants_demo_store CHECK (NOT is_demo_store OR (
            slug LIKE 'demo-%' AND upi_id IS NULL AND razorpay_subscription_id IS NULL
            AND owner_alert_phone IS NULL AND referral_code IS NULL));

ALTER TABLE bookings
        ADD COLUMN customer_request_id uuid,
        ADD CONSTRAINT uq_bookings_customer_request UNIQUE (merchant_id, customer_request_id);

ALTER TABLE trial_reminder_deliveries ADD COLUMN first_attempt_at timestamptz;

CREATE TABLE manual_access_records (
        id uuid CONSTRAINT pk_manual_access_records PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_manual_access_records_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        until_date date NOT NULL,
        reason varchar(300) NOT NULL,
        granted_by varchar(120) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now());

CREATE INDEX ix_manual_access_records_merchant_id
        ON manual_access_records (merchant_id);

CREATE TABLE login_attempts (
        key_hash varchar(64) CONSTRAINT pk_login_attempts PRIMARY KEY,
        failures integer NOT NULL CONSTRAINT ck_login_attempts_failures CHECK (failures >= 0),
        blocked_until timestamptz,
        updated_at timestamptz NOT NULL);

CREATE TABLE affiliate_deliveries (
        id uuid CONSTRAINT pk_affiliate_deliveries PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_affiliate_deliveries_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        kind varchar(8) NOT NULL
            CONSTRAINT ck_affiliate_deliveries_kind CHECK (kind IN ('signup','sale')),
        unique_key varchar(120) NOT NULL CONSTRAINT uq_affiliate_deliveries_unique_key UNIQUE,
        amount_paise integer,
        payment_id varchar(80),
        status varchar(12) NOT NULL DEFAULT 'queued' CONSTRAINT ck_affiliate_deliveries_status
            CHECK (status IN ('queued','sent','failed','cancelled')),
        attempts integer NOT NULL DEFAULT 0,
        next_attempt_at timestamptz NOT NULL,
        error_code varchar(40),
        sent_at timestamptz,
        refund_checked_at timestamptz,
        refund_noticed_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT ck_affiliate_deliveries_sale CHECK (kind <> 'sale' OR (
            amount_paise > 0 AND payment_id IS NOT NULL)));

CREATE INDEX ix_affiliate_deliveries_merchant_id
        ON affiliate_deliveries (merchant_id);

UPDATE alembic_version SET version_num='10ac00000009' WHERE alembic_version.version_num = '10ac00000008';

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000009') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
