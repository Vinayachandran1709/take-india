BEGIN;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000007') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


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

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000008') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
