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

-- Running upgrade 10ac00000007 -> 10ac00000008

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_business_vertical,
        ADD CONSTRAINT ck_merchants_merchant_business_vertical
            CHECK (business_vertical IS NULL OR business_vertical IN ('SALON','BRIDAL_STUDIO','NAIL_STUDIO','YOGA_DANCE','BEAUTY_CLINIC','HEALTH_WELLNESS','EDUCATION','GYM_FITNESS','PET_GROOMING','REPAIRS','PROFESSIONAL'));

ALTER TABLE schedule_exceptions DROP CONSTRAINT ck_schedule_exceptions_exception_kind,
        ADD CONSTRAINT ck_schedule_exceptions_exception_kind CHECK (kind IN ('CANCEL_SESSION','CHANGE_SESSION','EXTRA_SESSION','BLOCK_DAY','STAFF_OFF','BLOCK_HOURS'));

ALTER TABLE merchants
        ADD COLUMN settings_pin_hash varchar(255),
        ADD COLUMN settings_pin_failures integer NOT NULL DEFAULT 0,
        ADD COLUMN settings_pin_locked_until timestamptz,
        ADD COLUMN station_limit integer CONSTRAINT ck_merchants_station_limit
            CHECK (station_limit BETWEEN 1 AND 50),
        ADD COLUMN public_booking_limit integer NOT NULL DEFAULT 5 CONSTRAINT ck_merchants_public_booking_limit
            CHECK (public_booking_limit IN (3,5,10)),
        ADD COLUMN morning_message_hour integer DEFAULT 8 CONSTRAINT ck_merchants_morning_message_hour
            CHECK (morning_message_hour BETWEEN 6 AND 11),
        ADD COLUMN monthly_report_email boolean NOT NULL DEFAULT true,
        ADD COLUMN review_url varchar(2048),
        ADD COLUMN setup_marks jsonb NOT NULL DEFAULT '{}'::jsonb,
        ADD COLUMN setup_hidden_at timestamptz;

ALTER TABLE auth_sessions ADD COLUMN settings_unlocked_until timestamptz;

ALTER TABLE services
        ADD COLUMN repeat_after_days integer CONSTRAINT ck_services_repeat_after_days
            CHECK (repeat_after_days BETWEEN 1 AND 730),
        ADD COLUMN before_visit_note varchar(300);

ALTER TABLE customers
        ADD COLUMN messages_ok_at timestamptz,
        ADD COLUMN messages_ok_version varchar(16),
        ADD COLUMN messages_stopped_at timestamptz;

ALTER TABLE bookings
        ADD COLUMN person_id uuid,
        ADD COLUMN seats integer NOT NULL DEFAULT 1 CONSTRAINT ck_bookings_seats
            CHECK (seats BETWEEN 1 AND 6),
        ADD COLUMN source varchar(8) NOT NULL DEFAULT 'STORE' CONSTRAINT ck_bookings_source
            CHECK (source IN ('STORE','OWNER','PLAN')),
        ADD COLUMN request_id uuid,
        ADD COLUMN series_id uuid,
        ADD COLUMN client_plan_id uuid,
        ADD COLUMN original_total numeric(12,2),
        ADD CONSTRAINT uq_bookings_request UNIQUE (merchant_id, request_id);

CREATE INDEX ix_bookings_series_id ON bookings (series_id);

CREATE TABLE people (
        customer_id UUID NOT NULL,
        name VARCHAR(160) NOT NULL,
        notes VARCHAR(500),
        is_active BOOLEAN DEFAULT true NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_people PRIMARY KEY (id),
        CONSTRAINT fk_people_customer_tenant FOREIGN KEY(customer_id, merchant_id) REFERENCES customers (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT uq_people_id_merchant UNIQUE (id, merchant_id),
        CONSTRAINT fk_people_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE UNIQUE INDEX uq_people_active_name ON people (customer_id, lower(name)) WHERE is_active;

CREATE TABLE plan_offers (
        show_on_store BOOLEAN DEFAULT true NOT NULL,
        is_active BOOLEAN DEFAULT true NOT NULL,
        sort_order INTEGER NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        name VARCHAR(120) NOT NULL,
        kind VARCHAR(8) NOT NULL,
        price NUMERIC(12, 2) NOT NULL,
        months INTEGER,
        sessions INTEGER,
        valid_days INTEGER,
        no_show_counts BOOLEAN DEFAULT false NOT NULL,
        CONSTRAINT pk_plan_offers PRIMARY KEY (id),
        CONSTRAINT uq_plan_offers_id_merchant UNIQUE (id, merchant_id),
        CONSTRAINT ck_plan_offers_price CHECK (price > 0),
        CONSTRAINT ck_plan_offers_months CHECK (months IN (1,3,6,12)),
        CONSTRAINT ck_plan_offers_sessions CHECK (sessions BETWEEN 1 AND 200),
        CONSTRAINT ck_plan_offers_valid_days CHECK (valid_days BETWEEN 1 AND 730),
        CONSTRAINT ck_plan_offers_terms CHECK ((kind = 'MONTHLY' AND months IS NOT NULL) OR (kind = 'SESSIONS' AND sessions IS NOT NULL AND valid_days IS NOT NULL)),
        CONSTRAINT fk_plan_offers_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_plan_offers_merchant_order ON plan_offers (merchant_id, sort_order);

CREATE TABLE plan_offer_services (
        plan_offer_id UUID NOT NULL,
        service_id UUID NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_plan_offer_services PRIMARY KEY (id),
        CONSTRAINT fk_plan_offer_services_offer_tenant FOREIGN KEY(plan_offer_id, merchant_id) REFERENCES plan_offers (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_plan_offer_services_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT uq_plan_offer_services_pair UNIQUE (plan_offer_id, service_id),
        CONSTRAINT fk_plan_offer_services_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE TABLE client_plans (
        customer_id UUID NOT NULL,
        person_id UUID NOT NULL,
        plan_offer_id UUID,
        sessions_total INTEGER DEFAULT 0 NOT NULL,
        status VARCHAR(12) NOT NULL,
        starts_on DATE NOT NULL,
        paid_till DATE,
        ends_on DATE,
        source VARCHAR(8) NOT NULL,
        ended_at TIMESTAMP WITH TIME ZONE,
        request_id UUID,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        name VARCHAR(120) NOT NULL,
        kind VARCHAR(8) NOT NULL,
        price NUMERIC(12, 2) NOT NULL,
        months INTEGER,
        sessions INTEGER,
        valid_days INTEGER,
        no_show_counts BOOLEAN DEFAULT false NOT NULL,
        CONSTRAINT pk_client_plans PRIMARY KEY (id),
        CONSTRAINT fk_client_plans_customer_tenant FOREIGN KEY(customer_id, merchant_id) REFERENCES customers (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_client_plans_person_tenant FOREIGN KEY(person_id, merchant_id) REFERENCES people (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_client_plans_offer_tenant FOREIGN KEY(plan_offer_id, merchant_id) REFERENCES plan_offers (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT uq_client_plans_id_merchant UNIQUE (id, merchant_id),
        CONSTRAINT uq_client_plans_request UNIQUE (merchant_id, request_id),
        CONSTRAINT ck_client_plans_status CHECK (status IN ('REQUESTED','ACTIVE','ENDED','DECLINED')),
        CONSTRAINT ck_client_plans_source CHECK (source IN ('STORE','OWNER','IMPORT')),
        CONSTRAINT ck_client_plans_price CHECK (price > 0),
        CONSTRAINT ck_client_plans_months CHECK (months IN (1,3,6,12)),
        CONSTRAINT ck_client_plans_sessions CHECK (sessions BETWEEN 1 AND 200),
        CONSTRAINT ck_client_plans_valid_days CHECK (valid_days BETWEEN 1 AND 730),
        CONSTRAINT ck_client_plans_terms CHECK ((kind = 'MONTHLY' AND months IS NOT NULL) OR (kind = 'SESSIONS' AND sessions IS NOT NULL AND valid_days IS NOT NULL)),
        CONSTRAINT fk_client_plans_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_client_plans_merchant_customer ON client_plans (merchant_id, customer_id);

CREATE TABLE client_plan_services (
        client_plan_id UUID NOT NULL,
        service_id UUID NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_client_plan_services PRIMARY KEY (id),
        CONSTRAINT fk_client_plan_services_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_client_plan_services_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT uq_client_plan_services_pair UNIQUE (client_plan_id, service_id),
        CONSTRAINT fk_client_plan_services_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE TABLE plan_batches (
        client_plan_id UUID NOT NULL,
        batch_schedule_id UUID NOT NULL,
        from_date DATE NOT NULL,
        to_date DATE,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_plan_batches PRIMARY KEY (id),
        CONSTRAINT fk_plan_batches_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_plan_batches_batch_tenant FOREIGN KEY(batch_schedule_id, merchant_id) REFERENCES batch_schedules (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT ck_plan_batches_dates CHECK (to_date >= from_date),
        CONSTRAINT fk_plan_batches_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_plan_batches_merchant_schedule_date ON plan_batches (merchant_id, batch_schedule_id, from_date);

CREATE TABLE plan_dues (
        client_plan_id UUID NOT NULL,
        amount NUMERIC(12, 2) NOT NULL,
        status VARCHAR(16) NOT NULL,
        reference VARCHAR(32) NOT NULL,
        expires_at TIMESTAMP WITH TIME ZONE,
        claimed_at TIMESTAMP WITH TIME ZONE,
        closed_at TIMESTAMP WITH TIME ZONE,
        txn_ref VARCHAR(120),
        upi_id VARCHAR(255),
        payee_name VARCHAR(120),
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_plan_dues PRIMARY KEY (id),
        CONSTRAINT fk_plan_dues_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT uq_plan_dues_reference UNIQUE (reference),
        CONSTRAINT ck_plan_dues_status CHECK (status IN ('AWAITING','CLAIMED','RECEIVED','NOT_RECEIVED','EXPIRED')),
        CONSTRAINT fk_plan_dues_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_plan_dues_merchant_plan_status ON plan_dues (merchant_id, client_plan_id, status);

CREATE TABLE booking_guests (
        booking_id UUID NOT NULL,
        person_id UUID,
        name VARCHAR(160) NOT NULL,
        sort_order INTEGER NOT NULL,
        attendance VARCHAR(8),
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_booking_guests PRIMARY KEY (id),
        CONSTRAINT fk_booking_guests_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_booking_guests_person_tenant FOREIGN KEY(person_id, merchant_id) REFERENCES people (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT ck_booking_guests_attendance CHECK (attendance IN ('PRESENT','ABSENT')),
        CONSTRAINT fk_booking_guests_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_booking_guests_booking_order ON booking_guests (booking_id, sort_order);

CREATE TABLE class_marks (
        client_plan_id UUID NOT NULL,
        batch_schedule_id UUID NOT NULL,
        class_date DATE NOT NULL,
        status VARCHAR(8) NOT NULL,
        marked_at TIMESTAMP WITH TIME ZONE NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_class_marks PRIMARY KEY (id),
        CONSTRAINT fk_class_marks_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_class_marks_batch_tenant FOREIGN KEY(batch_schedule_id, merchant_id) REFERENCES batch_schedules (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT uq_class_marks_id_merchant UNIQUE (id, merchant_id),
        CONSTRAINT uq_class_marks_plan_batch_date UNIQUE (client_plan_id, batch_schedule_id, class_date),
        CONSTRAINT ck_class_marks_status CHECK (status IN ('PRESENT','ABSENT')),
        CONSTRAINT fk_class_marks_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_class_marks_merchant_date ON class_marks (merchant_id, class_date);

CREATE TABLE plan_uses (
        client_plan_id UUID NOT NULL,
        booking_id UUID,
        class_mark_id UUID,
        sessions INTEGER NOT NULL,
        used_on DATE NOT NULL,
        note VARCHAR(120),
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_plan_uses PRIMARY KEY (id),
        CONSTRAINT fk_plan_uses_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_plan_uses_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_plan_uses_mark_tenant FOREIGN KEY(class_mark_id, merchant_id) REFERENCES class_marks (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT uq_plan_uses_booking UNIQUE (booking_id),
        CONSTRAINT uq_plan_uses_mark UNIQUE (class_mark_id),
        CONSTRAINT ck_plan_uses_sessions CHECK (sessions <> 0),
        CONSTRAINT fk_plan_uses_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_plan_uses_tenant_plan ON plan_uses (merchant_id, client_plan_id);

CREATE TABLE plan_links (
        token_hash VARCHAR(64) NOT NULL,
        client_plan_id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_plan_links PRIMARY KEY (token_hash),
        CONSTRAINT fk_plan_links_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_plan_links_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_plan_links_merchant_plan ON plan_links (merchant_id, client_plan_id);

CREATE TABLE money_entries (
        booking_id UUID,
        client_plan_id UUID,
        amount NUMERIC(12, 2) NOT NULL,
        method VARCHAR(8) NOT NULL,
        kind VARCHAR(8) NOT NULL,
        received_on DATE NOT NULL,
        note VARCHAR(200),
        before JSONB,
        voided_at TIMESTAMP WITH TIME ZONE,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_money_entries PRIMARY KEY (id),
        CONSTRAINT fk_money_entries_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_money_entries_plan_tenant FOREIGN KEY(client_plan_id, merchant_id) REFERENCES client_plans (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT ck_money_entries_one_parent CHECK ((booking_id IS NULL) <> (client_plan_id IS NULL)),
        CONSTRAINT ck_money_entries_amount CHECK (amount <> 0),
        CONSTRAINT ck_money_entries_method CHECK (method IN ('UPI','CASH','CARD','OTHER')),
        CONSTRAINT ck_money_entries_kind CHECK (kind IN ('ADVANCE','VISIT','PLAN','REFUND')),
        CONSTRAINT fk_money_entries_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_money_entries_booking ON money_entries (booking_id);

CREATE INDEX ix_money_entries_merchant_date ON money_entries (merchant_id, received_on);

CREATE INDEX ix_money_entries_plan ON money_entries (client_plan_id);

CREATE TABLE next_visits (
        customer_id UUID NOT NULL,
        person_id UUID NOT NULL,
        service_id UUID NOT NULL,
        staff_member_id UUID,
        due_on DATE NOT NULL,
        status VARCHAR(8) NOT NULL,
        from_booking_id UUID,
        booked_booking_id UUID,
        closed_at TIMESTAMP WITH TIME ZONE,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_next_visits PRIMARY KEY (id),
        CONSTRAINT fk_next_visits_customer_tenant FOREIGN KEY(customer_id, merchant_id) REFERENCES customers (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_next_visits_person_tenant FOREIGN KEY(person_id, merchant_id) REFERENCES people (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_next_visits_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_next_visits_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_next_visits_from_booking_tenant FOREIGN KEY(from_booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_next_visits_booked_booking_tenant FOREIGN KEY(booked_booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT ck_next_visits_status CHECK (status IN ('WAITING','BOOKED','CLOSED')),
        CONSTRAINT fk_next_visits_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_next_visits_merchant_state_date ON next_visits (merchant_id, status, due_on);

CREATE UNIQUE INDEX uq_next_visits_waiting ON next_visits (person_id, service_id) WHERE status = 'WAITING';

CREATE TABLE client_messages (
        customer_id UUID NOT NULL,
        kind VARCHAR(24) NOT NULL,
        ref_id UUID NOT NULL,
        opened_at TIMESTAMP WITH TIME ZONE NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_client_messages PRIMARY KEY (id),
        CONSTRAINT fk_client_messages_customer_tenant FOREIGN KEY(customer_id, merchant_id) REFERENCES customers (id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT fk_client_messages_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

CREATE INDEX ix_client_messages_merchant_kind_ref_opened ON client_messages (merchant_id, kind, ref_id, opened_at);

CREATE TABLE import_runs (
        request_id UUID NOT NULL,
        kind VARCHAR(24) NOT NULL,
        rows_created INTEGER NOT NULL,
        rows_updated INTEGER NOT NULL,
        id UUID NOT NULL,
        merchant_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_import_runs PRIMARY KEY (id),
        CONSTRAINT uq_import_runs_request UNIQUE (merchant_id, request_id),
        CONSTRAINT fk_import_runs_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT
    );

ALTER TABLE bookings
        ADD CONSTRAINT fk_bookings_person_tenant FOREIGN KEY (person_id, merchant_id)
            REFERENCES people(id, merchant_id) ON DELETE RESTRICT,
        ADD CONSTRAINT fk_bookings_plan_tenant FOREIGN KEY (client_plan_id, merchant_id)
            REFERENCES client_plans(id, merchant_id) ON DELETE RESTRICT;

INSERT INTO people (id, merchant_id, customer_id, name)
        SELECT gen_random_uuid(), merchant_id, id, btrim(full_name)
        FROM customers;

INSERT INTO people (id, merchant_id, customer_id, name)
        SELECT gen_random_uuid(), candidates.merchant_id, candidates.customer_id, candidates.name
        FROM (
            SELECT DISTINCT ON (b.merchant_id, b.customer_id, lower(btrim(b.customer_display_name)))
                b.merchant_id, b.customer_id, btrim(b.customer_display_name) AS name
            FROM bookings AS b
            JOIN customers AS c ON c.id = b.customer_id AND c.merchant_id = b.merchant_id
            WHERE NULLIF(btrim(b.customer_display_name), '') IS NOT NULL
                AND lower(btrim(b.customer_display_name)) <> lower(btrim(c.full_name))
            ORDER BY b.merchant_id, b.customer_id, lower(btrim(b.customer_display_name)),
                b.created_at, b.id
        ) AS candidates;

UPDATE bookings AS b
        SET person_id = p.id,
            source = CASE WHEN b.captcha_token_hash IS NOT NULL THEN 'STORE' ELSE 'OWNER' END
        FROM customers AS c, people AS p
        WHERE c.id = b.customer_id AND c.merchant_id = b.merchant_id
            AND p.merchant_id = b.merchant_id AND p.customer_id = b.customer_id
            AND lower(p.name) = lower(coalesce(nullif(btrim(b.customer_display_name), ''), btrim(c.full_name)));

UPDATE customers AS c
        SET messages_ok_at = accepted.latest, messages_ok_version = 'stage-1-a'
        FROM (
            SELECT merchant_id, customer_id, max(whatsapp_consent_at) AS latest
            FROM bookings WHERE whatsapp_consent_at IS NOT NULL GROUP BY merchant_id, customer_id
        ) AS accepted
        WHERE c.merchant_id = accepted.merchant_id AND c.id = accepted.customer_id;

INSERT INTO money_entries (id, merchant_id, booking_id, amount, method, kind, received_on)
        SELECT gen_random_uuid(), b.merchant_id, b.id, b.amount_paid,
            CASE WHEN b.amount_to_pay > 0 THEN 'UPI' ELSE 'OTHER' END,
            CASE WHEN b.amount_to_pay > 0 THEN 'ADVANCE' ELSE 'VISIT' END,
            coalesce((b.payment_received_at AT TIME ZONE m.timezone)::date, b.booking_date)
        FROM bookings AS b JOIN merchants AS m ON m.id = b.merchant_id
        WHERE b.amount_paid > 0;

DROP INDEX uq_booking_demo_customer;

CREATE UNIQUE INDEX uq_booking_demo_customer ON bookings
        (merchant_id, customer_id, coalesce(person_id, '00000000-0000-0000-0000-000000000000'::uuid))
        WHERE is_demo AND booking_status <> 'CANCELLED';

UPDATE alembic_version SET version_num='10ac00000008' WHERE alembic_version.version_num = '10ac00000007';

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

-- Running upgrade 10ac00000009 -> 10ac00000010

CREATE TABLE instagram_connections (
        id uuid CONSTRAINT pk_instagram_connections PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_instagram_connections_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        account_id varchar(40) NOT NULL,
        app_user_id varchar(40),
        username varchar(60),
        token_encrypted text,
        token_expires_at timestamptz,
        token_refreshed_at timestamptz,
        status varchar(12) NOT NULL DEFAULT 'CONNECTED'
            CONSTRAINT ck_instagram_connections_status
            CHECK (status IN ('CONNECTED','RECONNECT')),
        checked_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_instagram_connections_merchant_id UNIQUE (merchant_id),
        CONSTRAINT uq_instagram_connections_account_id UNIQUE (account_id),
        CONSTRAINT ck_instagram_connections_token CHECK (
            (status = 'CONNECTED') = (token_encrypted IS NOT NULL)));

CREATE TABLE instagram_logins (
        state_hash varchar(64) CONSTRAINT pk_instagram_logins PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_instagram_logins_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        expires_at timestamptz NOT NULL);

CREATE TABLE instagram_auto_dms (
        id uuid CONSTRAINT pk_instagram_auto_dms PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_instagram_auto_dms_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        media_id varchar(40),
        media_url varchar(300),
        words jsonb NOT NULL,
        any_comment boolean NOT NULL DEFAULT false,
        service_id uuid,
        dm_text varchar(900) NOT NULL,
        reply_text varchar(300),
        is_active boolean NOT NULL DEFAULT true,
        active_since timestamptz NOT NULL,
        sent_count integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_instagram_auto_dms_service_tenant FOREIGN KEY (service_id, merchant_id)
            REFERENCES services(id, merchant_id) ON DELETE RESTRICT,
        CONSTRAINT ck_instagram_auto_dms_words CHECK (
            jsonb_typeof(words) = 'array' AND jsonb_array_length(words) <= 5
            AND any_comment = (jsonb_array_length(words) = 0)));

CREATE INDEX ix_instagram_auto_dms_merchant_id
        ON instagram_auto_dms (merchant_id);

CREATE TABLE instagram_comments (
        id uuid CONSTRAINT pk_instagram_comments PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_instagram_comments_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        comment_id varchar(80) NOT NULL CONSTRAINT uq_instagram_comments_comment_id UNIQUE,
        auto_dm_id uuid CONSTRAINT fk_instagram_comments_auto_dm_id_instagram_auto_dms
            REFERENCES instagram_auto_dms(id) ON DELETE SET NULL,
        person_hash varchar(64) NOT NULL,
        status varchar(8) NOT NULL CONSTRAINT ck_instagram_comments_status
            CHECK (status IN ('QUEUED','SENDING','SENT','UNKNOWN','FAILED','SKIPPED')),
        reply_status varchar(8) CONSTRAINT ck_instagram_comments_reply_status
            CHECK (reply_status IN ('QUEUED','SENDING','SENT','UNKNOWN','FAILED')),
        attempts integer NOT NULL DEFAULT 0,
        next_attempt_at timestamptz,
        locked_until timestamptz,
        error_code varchar(40),
        commented_at timestamptz NOT NULL,
        sent_at timestamptz,
        created_at timestamptz NOT NULL,
        CONSTRAINT ck_instagram_comments_reply CHECK (reply_status IS NULL OR status = 'SENT'));

CREATE INDEX ix_instagram_comments_merchant_created
        ON instagram_comments (merchant_id, created_at);

CREATE INDEX ix_instagram_comments_due ON instagram_comments (next_attempt_at)
        WHERE next_attempt_at IS NOT NULL;

CREATE TABLE whatsapp_connections (
        id uuid CONSTRAINT pk_whatsapp_connections PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_whatsapp_connections_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        account_id varchar(40) NOT NULL,
        phone_number_id varchar(40) NOT NULL,
        display_phone varchar(32),
        token_encrypted text,
        token_expires_at timestamptz,
        status varchar(12) NOT NULL DEFAULT 'SETUP' CONSTRAINT ck_whatsapp_connections_status
            CHECK (status IN ('SETUP','READY','RECONNECT')),
        subscribed_at timestamptz,
        contacts_asked_at timestamptz,
        history_asked_at timestamptz,
        templates jsonb NOT NULL DEFAULT '{}'::jsonb,
        test_status varchar(8) CONSTRAINT ck_whatsapp_connections_test_status
            CHECK (test_status IN ('SENDING','SENT','FAILED')),
        test_message_id varchar(255),
        needs_payment boolean NOT NULL DEFAULT false,
        problem varchar(40),
        checked_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_whatsapp_connections_merchant_id UNIQUE (merchant_id),
        CONSTRAINT uq_whatsapp_connections_phone_number_id UNIQUE (phone_number_id),
        CONSTRAINT ck_whatsapp_connections_token CHECK (
            (status = 'RECONNECT') = (token_encrypted IS NULL)));

CREATE INDEX ix_whatsapp_connections_account_id
        ON whatsapp_connections (account_id);

CREATE TABLE customer_messages (
        id uuid CONSTRAINT pk_customer_messages PRIMARY KEY,
        merchant_id uuid NOT NULL CONSTRAINT fk_customer_messages_merchant_id_merchants
            REFERENCES merchants(id) ON DELETE RESTRICT,
        customer_id uuid NOT NULL,
        booking_id uuid,
        client_plan_id uuid,
        unique_key varchar(160) NOT NULL CONSTRAINT uq_customer_messages_unique_key UNIQUE,
        kind varchar(16) NOT NULL CONSTRAINT ck_customer_messages_kind CHECK (
            kind IN ('CONFIRMED','RECEIVED','NOT_CONFIRMED','MOVED','CANCELLED')),
        visits integer NOT NULL DEFAULT 1,
        status varchar(10) NOT NULL DEFAULT 'QUEUED' CONSTRAINT ck_customer_messages_status CHECK (
            status IN ('QUEUED','SENDING','SENT','DELIVERED','READ','FAILED','UNKNOWN','SKIPPED')),
        attempts integer NOT NULL DEFAULT 0,
        next_attempt_at timestamptz,
        locked_until timestamptz,
        provider_message_id varchar(255)
            CONSTRAINT uq_customer_messages_provider_message_id UNIQUE,
        error_code varchar(40),
        sent_at timestamptz,
        created_at timestamptz NOT NULL,
        CONSTRAINT ck_customer_messages_subject CHECK (
            (booking_id IS NULL) <> (client_plan_id IS NULL)),
        CONSTRAINT fk_customer_messages_customer_tenant FOREIGN KEY (customer_id, merchant_id)
            REFERENCES customers(id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_customer_messages_booking_tenant FOREIGN KEY (booking_id, merchant_id)
            REFERENCES bookings(id, merchant_id) ON DELETE CASCADE,
        CONSTRAINT fk_customer_messages_plan_tenant FOREIGN KEY (client_plan_id, merchant_id)
            REFERENCES client_plans(id, merchant_id) ON DELETE CASCADE);

CREATE INDEX ix_customer_messages_booking
        ON customer_messages (booking_id, created_at) WHERE booking_id IS NOT NULL;

CREATE INDEX ix_customer_messages_plan
        ON customer_messages (client_plan_id, created_at) WHERE client_plan_id IS NOT NULL;

CREATE INDEX ix_customer_messages_due ON customer_messages (next_attempt_at)
        WHERE next_attempt_at IS NOT NULL;

CREATE INDEX ix_customer_messages_merchant_id ON customer_messages (merchant_id);

ALTER TABLE customer_message_tasks
        DROP CONSTRAINT ck_customer_message_tasks_status,
        ADD CONSTRAINT ck_customer_message_tasks_status CHECK (
            status IN ('PENDING','OPENED','DISMISSED','SUPERSEDED','SENT'));

UPDATE alembic_version SET version_num='10ac00000010' WHERE alembic_version.version_num = '10ac00000009';

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000010') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
