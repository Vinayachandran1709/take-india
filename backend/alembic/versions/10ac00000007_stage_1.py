"""Stage 1 settings, booking fields and owner workflow records."""

from alembic import op

revision = "10ac00000007"
down_revision = "10ac00000006"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE merchants
        ADD COLUMN upi_button_enabled boolean NOT NULL DEFAULT false,
        ADD COLUMN advance_rule varchar(16) CONSTRAINT ck_merchants_advance_rule
            CHECK (advance_rule IN ('REFUND_UNTIL', 'KEEP')),
        ADD COLUMN advance_refund_hours integer NOT NULL DEFAULT 0
            CONSTRAINT ck_merchants_advance_refund_hours CHECK (advance_refund_hours BETWEEN 0 AND 720),
        ADD COLUMN slot_interval_minutes integer NOT NULL DEFAULT 30
            CONSTRAINT ck_merchants_slot_interval_minutes CHECK (slot_interval_minutes IN (15, 30, 60)),
        ADD COLUMN min_notice_minutes integer NOT NULL DEFAULT 60
            CONSTRAINT ck_merchants_min_notice_minutes CHECK (min_notice_minutes BETWEEN 0 AND 10080),
        ADD COLUMN buffer_minutes integer NOT NULL DEFAULT 0
            CONSTRAINT ck_merchants_buffer_minutes CHECK (buffer_minutes BETWEEN 0 AND 120),
        ADD COLUMN booking_window_days integer NOT NULL DEFAULT 90
            CONSTRAINT ck_merchants_booking_window_days CHECK (booking_window_days BETWEEN 1 AND 365),
        ADD COLUMN email_verified_at timestamptz,
        ADD COLUMN alert_phone_verified varchar(24)""")
    op.execute("""UPDATE merchants
        SET advance_rule = CASE WHEN retain_advance THEN 'KEEP' ELSE 'REFUND_UNTIL' END""")
    op.execute("""ALTER TABLE services ADD COLUMN payment_mode varchar(8)
        CONSTRAINT ck_services_payment_mode CHECK (payment_mode IN ('NONE', 'ADVANCE', 'FULL'))""")
    op.execute("""UPDATE services SET payment_mode = CASE
        WHEN advance_token_amount = 0 THEN 'NONE'
        WHEN advance_token_amount > 0 AND advance_token_amount = price THEN 'FULL'
        ELSE 'ADVANCE' END""")
    op.execute("""ALTER TABLE bookings
        ADD COLUMN buffer_minutes integer NOT NULL DEFAULT 0
            CONSTRAINT ck_bookings_buffer_minutes CHECK (buffer_minutes BETWEEN 0 AND 120),
        ADD COLUMN advance_rule varchar(16),
        ADD COLUMN advance_refund_hours integer,
        ADD COLUMN cancelled_at timestamptz,
        ADD COLUMN consent_text_version varchar(16)""")
    op.execute("UPDATE bookings SET advance_rule = 'KEEP' WHERE retention_disclosed")
    op.execute("""ALTER TABLE customers
        ADD COLUMN offers_opt_in_at timestamptz,
        ADD COLUMN offers_opt_in_version varchar(16),
        ADD COLUMN offers_opt_out_at timestamptz""")
    op.execute("""ALTER TABLE message_log
        DROP CONSTRAINT ck_message_log_ck_message_log_message_log_attempts,
        ADD CONSTRAINT ck_message_log_attempts CHECK (attempts BETWEEN 0 AND 5),
        ADD COLUMN kind varchar(32),
        ADD COLUMN dedupe_key varchar(160) CONSTRAINT uq_message_log_dedupe_key UNIQUE,
        ADD COLUMN payload jsonb,
        ADD COLUMN next_attempt_at timestamptz,
        ADD COLUMN locked_until timestamptz,
        ADD COLUMN email_sent_at timestamptz""")
    op.execute("""CREATE INDEX ix_message_log_due ON message_log (next_attempt_at)
        WHERE status = 'queued' AND kind IS NOT NULL""")
    op.execute("""CREATE TABLE customer_message_tasks (
        id uuid CONSTRAINT pk_customer_message_tasks PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_customer_message_tasks_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        booking_id uuid NOT NULL,
        kind varchar(32) NOT NULL,
        status varchar(16) NOT NULL DEFAULT 'PENDING' CONSTRAINT ck_customer_message_tasks_status
            CHECK (status IN ('PENDING', 'OPENED', 'DISMISSED', 'SUPERSEDED')),
        created_at timestamptz NOT NULL DEFAULT now(),
        closed_at timestamptz,
        CONSTRAINT fk_customer_message_tasks_booking_tenant FOREIGN KEY (booking_id, merchant_id)
            REFERENCES bookings(id, merchant_id) ON DELETE CASCADE
    )""")
    op.execute("""CREATE UNIQUE INDEX uq_customer_message_tasks_pending ON
        customer_message_tasks (booking_id) WHERE status = 'PENDING'""")
    op.execute("""CREATE INDEX ix_customer_message_tasks_merchant_status_created ON
        customer_message_tasks (merchant_id, status, created_at)""")
    op.execute("""CREATE TABLE media_assets (
        id uuid CONSTRAINT pk_media_assets PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_media_assets_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        service_id uuid,
        purpose varchar(8) NOT NULL CONSTRAINT ck_media_assets_purpose
            CHECK (purpose IN ('LOGO', 'COVER', 'SERVICE')),
        object_key varchar(200) NOT NULL CONSTRAINT uq_media_assets_object_key UNIQUE,
        thumb_key varchar(200) NOT NULL CONSTRAINT uq_media_assets_thumb_key UNIQUE,
        url varchar(500) NOT NULL,
        thumb_url varchar(500) NOT NULL,
        width integer NOT NULL,
        height integer NOT NULL,
        sort_order integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT ck_media_assets_service_purpose CHECK ((purpose = 'SERVICE') = (service_id IS NOT NULL)),
        CONSTRAINT fk_media_assets_service_tenant FOREIGN KEY (service_id, merchant_id)
            REFERENCES services(id, merchant_id) ON DELETE CASCADE
    )""")
    op.execute("""CREATE TABLE merchant_faqs (
        id uuid CONSTRAINT pk_merchant_faqs PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_merchant_faqs_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        question varchar(120) NOT NULL,
        answer varchar(500) NOT NULL,
        is_active boolean NOT NULL DEFAULT true,
        sort_order integer NOT NULL
    )""")
    op.execute("CREATE INDEX ix_merchant_faqs_merchant_sort ON merchant_faqs (merchant_id, sort_order)")
    op.execute("""CREATE TABLE merchant_slug_aliases (
        slug varchar(120) CONSTRAINT pk_merchant_slug_aliases PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_merchant_slug_aliases_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""CREATE TABLE contact_checks (
        id uuid CONSTRAINT pk_contact_checks PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_contact_checks_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        channel varchar(8) NOT NULL CONSTRAINT ck_contact_checks_channel
            CHECK (channel IN ('EMAIL', 'PHONE')),
        target varchar(320) NOT NULL,
        token_hash varchar(64) NOT NULL CONSTRAINT uq_contact_checks_token_hash UNIQUE,
        expires_at timestamptz NOT NULL,
        used_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now()
    )""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM customer_message_tasks)
        OR EXISTS (SELECT FROM media_assets)
        OR EXISTS (SELECT FROM merchant_faqs)
        OR EXISTS (SELECT FROM merchant_slug_aliases)
        OR EXISTS (SELECT FROM contact_checks)
        OR EXISTS (SELECT FROM message_log WHERE attempts > 3)
        OR EXISTS (SELECT FROM merchants WHERE upi_button_enabled
            OR (advance_rule IS NOT NULL
                AND advance_rule <> CASE WHEN retain_advance THEN 'KEEP' ELSE 'REFUND_UNTIL' END)
            OR advance_refund_hours <> 0 OR slot_interval_minutes <> 30
            OR min_notice_minutes <> 60 OR buffer_minutes <> 0 OR booking_window_days <> 90
            OR email_verified_at IS NOT NULL OR alert_phone_verified IS NOT NULL)
        OR EXISTS (SELECT FROM customers WHERE offers_opt_in_at IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve Stage 1 data and settings; use a forward fix.';
        END IF;
    END $$""")
    for name in (
        "contact_checks", "merchant_slug_aliases", "merchant_faqs",
        "media_assets", "customer_message_tasks",
    ):
        op.drop_table(name)
    op.drop_index("ix_message_log_due", table_name="message_log")
    op.execute("""ALTER TABLE message_log
        DROP CONSTRAINT ck_message_log_attempts,
        ADD CONSTRAINT ck_message_log_ck_message_log_message_log_attempts
            CHECK (attempts BETWEEN 0 AND 3)""")
    for table, columns in (
        ("message_log", ("email_sent_at", "locked_until", "next_attempt_at",
                         "payload", "dedupe_key", "kind")),
        ("customers", ("offers_opt_out_at", "offers_opt_in_version", "offers_opt_in_at")),
        ("bookings", ("consent_text_version", "cancelled_at", "advance_refund_hours",
                      "advance_rule", "buffer_minutes")),
        ("services", ("payment_mode",)),
        ("merchants", ("alert_phone_verified", "email_verified_at", "booking_window_days",
                       "buffer_minutes", "min_notice_minutes", "slot_interval_minutes",
                       "advance_refund_hours", "advance_rule", "upi_button_enabled")),
    ):
        for column in columns:
            op.drop_column(table, column)
