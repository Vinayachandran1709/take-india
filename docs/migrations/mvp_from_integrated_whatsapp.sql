BEGIN;

-- Running upgrade c82a6d91e5f0 -> f02a8b6d4c11

ALTER TABLE merchants ADD COLUMN change_cutoff_hours INTEGER;

ALTER TABLE merchants ADD CONSTRAINT ck_merchants_merchant_change_cutoff_nonnegative CHECK (change_cutoff_hours IS NULL OR change_cutoff_hours >= 0);

UPDATE merchants AS m SET change_cutoff_hours = p.cutoff
        FROM (
          SELECT merchant_id, min(cancel_cutoff_hours) AS cutoff
          FROM services
          GROUP BY merchant_id
          HAVING bool_and(allow_cancellations AND reschedule_cutoff_hours IS NOT NULL
                         AND reschedule_cutoff_hours = cancel_cutoff_hours)
             AND min(cancel_cutoff_hours) = max(cancel_cutoff_hours)
        ) AS p WHERE m.id = p.merchant_id;

UPDATE merchants AS m SET change_cutoff_hours = 24
        WHERE NOT EXISTS (SELECT 1 FROM services s WHERE s.merchant_id = m.id);

ALTER TABLE merchants ALTER COLUMN change_cutoff_hours SET DEFAULT '24';

ALTER TABLE bookings ADD COLUMN refund_due BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE bookings ADD COLUMN advance_status VARCHAR(16) DEFAULT 'PAY_AT_VENUE' NOT NULL;

ALTER TABLE bookings ADD CONSTRAINT ck_bookings_booking_advance_status CHECK (advance_status IN ('PAY_AT_VENUE','AWAITING','CLAIMED','RECEIVED','NOT_RECEIVED'));

UPDATE bookings SET advance_status = 'RECEIVED'
        WHERE amount_to_pay > 0 AND amount_paid > 0
          AND payment_status IN ('ADVANCE_PAID', 'FULLY_PAID');

CREATE TABLE booking_management_links (
    token_hash VARCHAR(64) NOT NULL,
    booking_id UUID NOT NULL,
    merchant_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_booking_management_links PRIMARY KEY (token_hash),
    CONSTRAINT fk_management_link_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE CASCADE
);

UPDATE alembic_version SET version_num='f02a8b6d4c11' WHERE alembic_version.version_num = 'c82a6d91e5f0';

-- Running upgrade f02a8b6d4c11 -> 03c7d9e21a60

ALTER TABLE merchants ADD COLUMN upi_id VARCHAR(255);

ALTER TABLE merchants ADD COLUMN upi_payee_name VARCHAR(120);

ALTER TABLE bookings ADD COLUMN payment_claimed_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE bookings ADD COLUMN payment_received_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE bookings ADD COLUMN payment_txn_ref VARCHAR(120);

ALTER TABLE bookings ADD COLUMN payment_upi_id VARCHAR(255);

ALTER TABLE bookings ADD COLUMN payment_payee_name VARCHAR(120);

ALTER TABLE bookings ADD COLUMN refund_resolution VARCHAR(16);

UPDATE alembic_version SET version_num='03c7d9e21a60' WHERE alembic_version.version_num = 'f02a8b6d4c11';

-- Running upgrade 03c7d9e21a60 -> 7a41f0d62b33

ALTER TABLE services ADD COLUMN is_free_demo BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE bookings ADD COLUMN is_demo BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE services ADD CONSTRAINT ck_services_service_demo_free CHECK (NOT is_free_demo OR (price = 0 AND advance_token_amount = 0));

ALTER TABLE bookings ADD CONSTRAINT ck_bookings_booking_demo_free CHECK (NOT is_demo OR (total_amount = 0 AND amount_to_pay = 0));

CREATE UNIQUE INDEX uq_booking_demo_customer ON bookings (merchant_id, customer_id) WHERE is_demo AND booking_status <> 'CANCELLED';

UPDATE alembic_version SET version_num='7a41f0d62b33' WHERE alembic_version.version_num = '03c7d9e21a60';

-- Running upgrade 7a41f0d62b33 -> d6f8a2c071bb

ALTER TABLE batch_schedules ADD COLUMN one_off_date DATE;

ALTER TABLE batch_schedules ADD COLUMN staff_member_id UUID;

ALTER TABLE batch_schedules ADD CONSTRAINT fk_batch_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT;

ALTER TABLE batch_schedules DROP CONSTRAINT uq_batch_schedule_identity;

CREATE UNIQUE INDEX uq_batch_schedule_identity ON batch_schedules (service_id, day_of_week, start_time) WHERE one_off_date IS NULL;

CREATE UNIQUE INDEX uq_batch_one_off_identity ON batch_schedules (service_id, one_off_date, start_time) WHERE one_off_date IS NOT NULL AND is_active;

CREATE TABLE schedule_exceptions (
    id UUID NOT NULL,
    merchant_id UUID NOT NULL,
    service_id UUID,
    batch_schedule_id UUID,
    staff_member_id UUID,
    new_staff_member_id UUID,
    replace_teacher BOOLEAN NOT NULL,
    kind VARCHAR(24) NOT NULL,
    booking_date DATE NOT NULL,
    start_time TIME WITHOUT TIME ZONE,
    end_time TIME WITHOUT TIME ZONE,
    max_capacity INTEGER,
    reason VARCHAR(300),
    resources JSONB NOT NULL,
    intervals JSONB NOT NULL,
    is_active BOOLEAN NOT NULL,
    request_id UUID NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    last_request_id UUID,
    last_request_hash VARCHAR(64),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_schedule_exceptions PRIMARY KEY (id),
    CONSTRAINT fk_schedule_exceptions_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_batch_tenant FOREIGN KEY(batch_schedule_id, merchant_id) REFERENCES batch_schedules (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_new_staff_tenant FOREIGN KEY(new_staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT uq_exception_request UNIQUE (merchant_id, request_id),
    CONSTRAINT uq_exception_last_request UNIQUE (merchant_id, last_request_id),
    CONSTRAINT ck_schedule_exceptions_exception_kind CHECK (kind IN ('CANCEL_SESSION','CHANGE_SESSION','EXTRA_SESSION','BLOCK_DAY','STAFF_OFF')),
    CONSTRAINT ck_schedule_exceptions_exception_capacity CHECK (max_capacity IS NULL OR max_capacity > 0)
);

CREATE INDEX ix_exception_merchant_date_active ON schedule_exceptions (merchant_id, booking_date, is_active);

UPDATE alembic_version SET version_num='d6f8a2c071bb' WHERE alembic_version.version_num = '7a41f0d62b33';

-- Running upgrade d6f8a2c071bb -> 8c4a0e71d925

ALTER TABLE merchants ADD COLUMN auth_version INTEGER DEFAULT 0 NOT NULL;

ALTER TABLE merchants ADD COLUMN onboarding_status VARCHAR(16) DEFAULT 'complete' NOT NULL;

ALTER TABLE merchants ALTER COLUMN onboarding_status SET DEFAULT 'profile';

ALTER TABLE merchants ADD COLUMN onboarding_first_service_id UUID;

ALTER TABLE merchants ADD COLUMN onboarding_service_hash VARCHAR(64);

ALTER TABLE merchants ADD COLUMN business_vertical VARCHAR(24);

ALTER TABLE merchants ADD COLUMN city VARCHAR(120);

ALTER TABLE merchants ADD CONSTRAINT fk_merchant_onboarding_service_tenant FOREIGN KEY(onboarding_first_service_id, id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT;

ALTER TABLE merchants ADD CONSTRAINT ck_merchants_merchant_auth_version CHECK (auth_version >= 0);

ALTER TABLE merchants ADD CONSTRAINT ck_merchants_merchant_onboarding_status CHECK (onboarding_status IN ('profile','service','policy','complete'));

ALTER TABLE merchants ADD CONSTRAINT ck_merchants_merchant_business_vertical CHECK (business_vertical IS NULL OR business_vertical IN ('SALON','BRIDAL_STUDIO','NAIL_STUDIO','YOGA_DANCE','BEAUTY_CLINIC','HEALTH_WELLNESS'));

CREATE TABLE auth_sessions (
    id UUID NOT NULL,
    merchant_id UUID NOT NULL,
    refresh_hash VARCHAR(64) NOT NULL,
    previous_refresh_hash VARCHAR(64),
    previous_valid_until TIMESTAMP WITH TIME ZONE,
    refresh_expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_auth_sessions PRIMARY KEY (id),
    CONSTRAINT fk_auth_sessions_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE CASCADE,
    CONSTRAINT uq_auth_sessions_refresh_hash UNIQUE (refresh_hash)
);

CREATE INDEX ix_auth_sessions_merchant_id ON auth_sessions (merchant_id);

CREATE INDEX ix_auth_sessions_previous_refresh_hash ON auth_sessions (previous_refresh_hash);

CREATE TABLE password_resets (
    token_hash VARCHAR(64) NOT NULL,
    merchant_id UUID NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    used_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_password_resets PRIMARY KEY (token_hash),
    CONSTRAINT fk_password_resets_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE CASCADE
);

CREATE INDEX ix_password_resets_merchant_id ON password_resets (merchant_id);

UPDATE alembic_version SET version_num='8c4a0e71d925' WHERE alembic_version.version_num = 'd6f8a2c071bb';

-- Running upgrade 8c4a0e71d925 -> 9e72b1a430c6

ALTER TABLE bookings ADD COLUMN captcha_token_hash VARCHAR(64);

ALTER TABLE bookings ADD CONSTRAINT uq_bookings_captcha_token_hash UNIQUE (captcha_token_hash);

UPDATE alembic_version SET version_num='9e72b1a430c6' WHERE alembic_version.version_num = '8c4a0e71d925';

COMMIT;
