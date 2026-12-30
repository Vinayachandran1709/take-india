"""Release 3: demo stores, manual access, account sign-in limits and plan booking retries."""

from alembic import op

revision = "10ac00000009"
down_revision = "10ac00000008"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE merchants
        ADD COLUMN is_demo_store boolean NOT NULL DEFAULT false,
        ADD COLUMN manual_access_until date,
        ADD CONSTRAINT ck_merchants_demo_store CHECK (NOT is_demo_store OR (
            slug LIKE 'demo-%' AND upi_id IS NULL AND razorpay_subscription_id IS NULL
            AND owner_alert_phone IS NULL))""")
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


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM merchants WHERE is_demo_store OR manual_access_until IS NOT NULL)
        OR EXISTS (SELECT FROM manual_access_records)
        OR EXISTS (SELECT FROM bookings WHERE customer_request_id IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve Release 3 data; use a forward fix.';
        END IF;
    END $$""")
    op.drop_column("trial_reminder_deliveries", "first_attempt_at")
    op.drop_table("login_attempts")
    op.drop_table("manual_access_records")
    op.execute("""ALTER TABLE bookings DROP CONSTRAINT uq_bookings_customer_request,
        DROP COLUMN customer_request_id""")
    op.execute("""ALTER TABLE merchants DROP CONSTRAINT ck_merchants_demo_store,
        DROP COLUMN manual_access_until, DROP COLUMN is_demo_store""")
