BEGIN;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '9e72b1a430c6') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


-- Running upgrade 9e72b1a430c6 -> 10ac00000001

ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'PAYMENT_UNDER_REVIEW';

ALTER TABLE merchants ALTER COLUMN trial_ends_at DROP NOT NULL,
        ADD trial_started_at timestamptz, ADD retain_advance boolean NOT NULL DEFAULT false;

ALTER TABLE bookings ADD service_title varchar(160),
        ADD service_category varchar(160), ADD duration_minutes integer,
        ADD balance_received_at timestamptz, ADD cancelled_by_customer boolean DEFAULT false NOT NULL,
        ADD retention_disclosed boolean DEFAULT false NOT NULL, ADD refund_note varchar(300);

UPDATE bookings b SET service_title=s.title, service_category=s.category,
        duration_minutes=COALESCE(s.duration_minutes, EXTRACT(epoch FROM (b.end_time-b.start_time))::int / 60)
        FROM services s WHERE s.id=b.service_id AND s.merchant_id=b.merchant_id;

UPDATE alembic_version SET version_num='10ac00000001' WHERE alembic_version.version_num = '9e72b1a430c6';

-- Running upgrade 10ac00000001 -> 10ac00000002

ALTER TABLE merchants ADD area varchar(120), ADD owner_alert_phone varchar(24),
        ADD maps_url varchar(2048), ADD owner_staff_id uuid;

ALTER TABLE bookings ADD customer_display_name varchar(160),
        ADD customer_note varchar(500), ADD staff_requested boolean,
        ADD attendance_marked_at timestamptz;

UPDATE bookings b SET customer_display_name=c.full_name FROM customers c
        WHERE c.id=b.customer_id AND c.merchant_id=b.merchant_id;

CREATE TABLE whatsapp_redirect_windows
        (sender_hash varchar(64) PRIMARY KEY, reserved_at timestamptz NOT NULL);

UPDATE alembic_version SET version_num='10ac00000002' WHERE alembic_version.version_num = '10ac00000001';

-- Running upgrade 10ac00000002 -> 10ac00000003

ALTER TABLE operating_hours ADD COLUMN additional_windows jsonb;

ALTER TABLE staff_members ADD COLUMN weekly_hours jsonb;

UPDATE alembic_version SET version_num='10ac00000003' WHERE alembic_version.version_num = '10ac00000002';

-- Running upgrade 10ac00000003 -> 10ac00000004

ALTER TABLE services ADD COLUMN appointment_options jsonb;

ALTER TABLE bookings ADD COLUMN appointment_items jsonb;

UPDATE alembic_version SET version_num='10ac00000004' WHERE alembic_version.version_num = '10ac00000003';

-- Running upgrade 10ac00000004 -> 10ac00000005

ALTER TABLE services ADD COLUMN demo_seats_per_session integer
        CHECK (demo_seats_per_session BETWEEN 1 AND 20);

UPDATE alembic_version SET version_num='10ac00000005' WHERE alembic_version.version_num = '10ac00000004';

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

-- Running upgrade 10ac00000006 -> 10ac00000007

ALTER TABLE merchants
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
        ADD COLUMN alert_phone_verified varchar(24);

UPDATE merchants
        SET advance_rule = CASE WHEN retain_advance THEN 'KEEP' ELSE 'REFUND_UNTIL' END;

ALTER TABLE services ADD COLUMN payment_mode varchar(8)
        CONSTRAINT ck_services_payment_mode CHECK (payment_mode IN ('NONE', 'ADVANCE', 'FULL'));

UPDATE services SET payment_mode = CASE
        WHEN advance_token_amount = 0 THEN 'NONE'
        WHEN advance_token_amount > 0 AND advance_token_amount = price THEN 'FULL'
        ELSE 'ADVANCE' END;

ALTER TABLE bookings
        ADD COLUMN buffer_minutes integer NOT NULL DEFAULT 0
            CONSTRAINT ck_bookings_buffer_minutes CHECK (buffer_minutes BETWEEN 0 AND 120),
        ADD COLUMN advance_rule varchar(16),
        ADD COLUMN advance_refund_hours integer,
        ADD COLUMN cancelled_at timestamptz,
        ADD COLUMN consent_text_version varchar(16);

UPDATE bookings SET advance_rule = 'KEEP' WHERE retention_disclosed;

ALTER TABLE customers
        ADD COLUMN offers_opt_in_at timestamptz,
        ADD COLUMN offers_opt_in_version varchar(16),
        ADD COLUMN offers_opt_out_at timestamptz;

ALTER TABLE message_log
        DROP CONSTRAINT ck_message_log_ck_message_log_message_log_attempts,
        ADD CONSTRAINT ck_message_log_attempts CHECK (attempts BETWEEN 0 AND 5),
        ADD COLUMN kind varchar(32),
        ADD COLUMN dedupe_key varchar(160) CONSTRAINT uq_message_log_dedupe_key UNIQUE,
        ADD COLUMN payload jsonb,
        ADD COLUMN next_attempt_at timestamptz,
        ADD COLUMN locked_until timestamptz,
        ADD COLUMN email_sent_at timestamptz;

CREATE INDEX ix_message_log_due ON message_log (next_attempt_at)
        WHERE status = 'queued' AND kind IS NOT NULL;

CREATE TABLE customer_message_tasks (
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
    );

CREATE UNIQUE INDEX uq_customer_message_tasks_pending ON
        customer_message_tasks (booking_id) WHERE status = 'PENDING';

CREATE INDEX ix_customer_message_tasks_merchant_status_created ON
        customer_message_tasks (merchant_id, status, created_at);

CREATE TABLE media_assets (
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
    );

CREATE TABLE merchant_faqs (
        id uuid CONSTRAINT pk_merchant_faqs PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_merchant_faqs_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        question varchar(120) NOT NULL,
        answer varchar(500) NOT NULL,
        is_active boolean NOT NULL DEFAULT true,
        sort_order integer NOT NULL
    );

CREATE INDEX ix_merchant_faqs_merchant_sort ON merchant_faqs (merchant_id, sort_order);

CREATE TABLE merchant_slug_aliases (
        slug varchar(120) CONSTRAINT pk_merchant_slug_aliases PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_merchant_slug_aliases_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE CASCADE,
        created_at timestamptz NOT NULL DEFAULT now()
    );

CREATE TABLE contact_checks (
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
    );

UPDATE alembic_version SET version_num='10ac00000007' WHERE alembic_version.version_num = '10ac00000006';

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000007') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
