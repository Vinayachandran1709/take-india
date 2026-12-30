"""Release 3: demo stores, manual access, sign-in limits, plan retries and partner links."""

from alembic import op

revision = "10ac00000009"
down_revision = "10ac00000008"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE merchants
        ADD COLUMN is_demo_store boolean NOT NULL DEFAULT false,
        ADD COLUMN manual_access_until date,
        ADD COLUMN referral_code varchar(64),
        ADD COLUMN referral_captured_at timestamptz,
        ADD COLUMN referral_note varchar(40),
        ADD CONSTRAINT ck_merchants_referral CHECK (
            (referral_code IS NULL) = (referral_captured_at IS NULL)),
        ADD CONSTRAINT ck_merchants_demo_store CHECK (NOT is_demo_store OR (
            slug LIKE 'demo-%' AND upi_id IS NULL AND razorpay_subscription_id IS NULL
            AND owner_alert_phone IS NULL AND referral_code IS NULL))""")
    op.execute("""ALTER TABLE bookings
        ADD COLUMN customer_request_id uuid,
        ADD CONSTRAINT uq_bookings_customer_request UNIQUE (merchant_id, customer_request_id)""")
    op.execute("ALTER TABLE trial_reminder_deliveries ADD COLUMN first_attempt_at timestamptz")
    op.execute("""CREATE TABLE manual_access_records (
        id uuid CONSTRAINT pk_manual_access_records PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_manual_access_records_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        until_date date NOT NULL,
        reason varchar(300) NOT NULL,
        granted_by varchar(120) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("""CREATE INDEX ix_manual_access_records_merchant_id
        ON manual_access_records (merchant_id)""")
    op.execute("""CREATE TABLE login_attempts (
        key_hash varchar(64) CONSTRAINT pk_login_attempts PRIMARY KEY,
        failures integer NOT NULL CONSTRAINT ck_login_attempts_failures CHECK (failures >= 0),
        blocked_until timestamptz,
        updated_at timestamptz NOT NULL)""")
    op.execute("""CREATE TABLE affiliate_deliveries (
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
            amount_paise > 0 AND payment_id IS NOT NULL)))""")
    op.execute("""CREATE INDEX ix_affiliate_deliveries_merchant_id
        ON affiliate_deliveries (merchant_id)""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM merchants WHERE is_demo_store
            OR manual_access_until IS NOT NULL OR referral_code IS NOT NULL)
        OR EXISTS (SELECT FROM affiliate_deliveries)
        OR EXISTS (SELECT FROM manual_access_records)
        OR EXISTS (SELECT FROM bookings WHERE customer_request_id IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve Release 3 data; use a forward fix.';
        END IF;
    END $$""")
    op.drop_column("trial_reminder_deliveries", "first_attempt_at")
    op.drop_table("affiliate_deliveries")
    op.drop_table("login_attempts")
    op.drop_table("manual_access_records")
    op.execute("""ALTER TABLE bookings DROP CONSTRAINT uq_bookings_customer_request,
        DROP COLUMN customer_request_id""")
    op.execute("""ALTER TABLE merchants DROP CONSTRAINT ck_merchants_demo_store,
        DROP CONSTRAINT ck_merchants_referral, DROP COLUMN referral_note,
        DROP COLUMN referral_captured_at, DROP COLUMN referral_code,
        DROP COLUMN manual_access_until, DROP COLUMN is_demo_store""")
