BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> cbdbf24900c6

CREATE TYPE business_type AS ENUM ('SALON', 'CLINIC', 'BAKERY', 'FITNESS', 'ACADEMY');

CREATE TABLE merchants (
    id UUID NOT NULL, 
    business_name VARCHAR(160) NOT NULL, 
    slug VARCHAR(120) NOT NULL, 
    business_type business_type NOT NULL, 
    owner_name VARCHAR(120) NOT NULL, 
    phone_number VARCHAR(20) NOT NULL, 
    email VARCHAR(320) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    logo_url VARCHAR(500), 
    cover_image_url VARCHAR(500), 
    address TEXT, 
    google_place_id VARCHAR(255), 
    timezone VARCHAR(64) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_merchants PRIMARY KEY (id), 
    CONSTRAINT uq_merchants_email UNIQUE (email), 
    CONSTRAINT uq_merchants_slug UNIQUE (slug)
);

CREATE TABLE customers (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    full_name VARCHAR(160) NOT NULL, 
    phone_number VARCHAR(20) NOT NULL, 
    total_bookings_count INTEGER NOT NULL, 
    last_visit_date DATE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_customers PRIMARY KEY (id), 
    CONSTRAINT fk_customers_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_customers_id_merchant UNIQUE (id, merchant_id), 
    CONSTRAINT uq_customer_merchant_phone UNIQUE (merchant_id, phone_number)
);

CREATE TABLE operating_hours (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    day_of_week INTEGER NOT NULL, 
    open_time TIME WITHOUT TIME ZONE, 
    close_time TIME WITHOUT TIME ZONE, 
    is_closed BOOLEAN NOT NULL, 
    CONSTRAINT pk_operating_hours PRIMARY KEY (id), 
    CONSTRAINT ck_operating_hours_valid_weekday CHECK (day_of_week BETWEEN 0 AND 6), 
    CONSTRAINT ck_operating_hours_valid_open_interval CHECK (is_closed OR (open_time IS NOT NULL AND close_time IS NOT NULL AND open_time < close_time)), 
    CONSTRAINT fk_operating_hours_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE CASCADE, 
    CONSTRAINT uq_operating_hours_day UNIQUE (merchant_id, day_of_week)
);

CREATE TYPE booking_mode AS ENUM ('APPOINTMENT', 'BATCH', 'CUSTOM_ORDER');

CREATE TABLE services (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    title VARCHAR(160) NOT NULL, 
    description TEXT, 
    category VARCHAR(100) NOT NULL, 
    booking_mode booking_mode NOT NULL, 
    price NUMERIC(12, 2) NOT NULL, 
    advance_token_amount NUMERIC(12, 2) NOT NULL, 
    duration_minutes INTEGER, 
    max_capacity INTEGER, 
    prep_lead_time_hours INTEGER, 
    is_active BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_services PRIMARY KEY (id), 
    CONSTRAINT ck_services_appointment_duration CHECK (booking_mode <> 'APPOINTMENT' OR (duration_minutes IS NOT NULL AND duration_minutes > 0)), 
    CONSTRAINT ck_services_batch_capacity CHECK (booking_mode <> 'BATCH' OR (max_capacity IS NOT NULL AND max_capacity > 0)), 
    CONSTRAINT ck_services_custom_lead_time CHECK (booking_mode <> 'CUSTOM_ORDER' OR (prep_lead_time_hours IS NOT NULL AND prep_lead_time_hours >= 0)), 
    CONSTRAINT ck_services_advance_not_above_price CHECK (advance_token_amount <= price), 
    CONSTRAINT ck_services_advance_nonnegative CHECK (advance_token_amount >= 0), 
    CONSTRAINT ck_services_price_nonnegative CHECK (price >= 0), 
    CONSTRAINT fk_services_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_services_id_merchant UNIQUE (id, merchant_id)
);

CREATE INDEX ix_services_merchant_active ON services (merchant_id, is_active);

CREATE TABLE staff_members (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL, 
    CONSTRAINT pk_staff_members PRIMARY KEY (id), 
    CONSTRAINT fk_staff_members_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_staff_id_merchant UNIQUE (id, merchant_id)
);

CREATE TABLE batch_schedules (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    service_id UUID NOT NULL, 
    day_of_week INTEGER NOT NULL, 
    start_time TIME WITHOUT TIME ZONE NOT NULL, 
    end_time TIME WITHOUT TIME ZONE NOT NULL, 
    max_capacity INTEGER NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    CONSTRAINT pk_batch_schedules PRIMARY KEY (id), 
    CONSTRAINT ck_batch_schedules_valid_weekday CHECK (day_of_week BETWEEN 0 AND 6), 
    CONSTRAINT ck_batch_schedules_positive_capacity CHECK (max_capacity > 0), 
    CONSTRAINT ck_batch_schedules_valid_interval CHECK (start_time < end_time), 
    CONSTRAINT fk_batch_schedules_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT uq_batch_schedule_id_merchant UNIQUE (id, merchant_id), 
    CONSTRAINT uq_batch_schedule_identity UNIQUE (service_id, day_of_week, start_time)
);

CREATE INDEX ix_batch_schedules_service_weekday ON batch_schedules (service_id, day_of_week);

CREATE TYPE custom_field_type AS ENUM ('TEXT', 'DROPDOWN', 'BOOLEAN', 'FILE_UPLOAD');

CREATE TABLE service_custom_fields (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    service_id UUID NOT NULL, 
    field_label VARCHAR(160) NOT NULL, 
    field_type custom_field_type NOT NULL, 
    options JSONB, 
    is_required BOOLEAN NOT NULL, 
    display_order INTEGER NOT NULL, 
    CONSTRAINT pk_service_custom_fields PRIMARY KEY (id), 
    CONSTRAINT fk_custom_fields_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE CASCADE, 
    CONSTRAINT uq_custom_field_label UNIQUE (service_id, field_label)
);

CREATE TABLE service_staff (
    merchant_id UUID NOT NULL, 
    service_id UUID NOT NULL, 
    staff_member_id UUID NOT NULL, 
    CONSTRAINT pk_service_staff PRIMARY KEY (service_id, staff_member_id), 
    CONSTRAINT fk_service_staff_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE CASCADE, 
    CONSTRAINT fk_service_staff_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE CASCADE
);

CREATE TYPE payment_status AS ENUM ('PENDING', 'ADVANCE_PAID', 'FULLY_PAID');

CREATE TYPE booking_status AS ENUM ('PENDING_PAYMENT', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'NO_SHOW', 'EXPIRED');

CREATE TABLE bookings (
    id UUID NOT NULL, 
    booking_reference VARCHAR(32) NOT NULL, 
    merchant_id UUID NOT NULL, 
    service_id UUID NOT NULL, 
    customer_id UUID NOT NULL, 
    staff_member_id UUID, 
    batch_schedule_id UUID, 
    booking_date DATE NOT NULL, 
    start_time TIME WITHOUT TIME ZONE NOT NULL, 
    end_time TIME WITHOUT TIME ZONE NOT NULL, 
    custom_field_responses JSONB NOT NULL, 
    total_amount NUMERIC(12, 2) NOT NULL, 
    amount_to_pay NUMERIC(12, 2) NOT NULL, 
    payment_status payment_status NOT NULL, 
    booking_status booking_status NOT NULL, 
    hold_expires_at TIMESTAMP WITH TIME ZONE, 
    razorpay_order_id VARCHAR(255), 
    razorpay_payment_id VARCHAR(255), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_bookings PRIMARY KEY (id), 
    CONSTRAINT ck_bookings_pending_requires_expiry CHECK (booking_status <> 'PENDING_PAYMENT' OR hold_expires_at IS NOT NULL), 
    CONSTRAINT ck_bookings_payable_not_above_total CHECK (amount_to_pay <= total_amount), 
    CONSTRAINT ck_bookings_payable_nonnegative CHECK (amount_to_pay >= 0), 
    CONSTRAINT ck_bookings_valid_interval CHECK (start_time < end_time), 
    CONSTRAINT ck_bookings_total_nonnegative CHECK (total_amount >= 0), 
    CONSTRAINT fk_bookings_batch_tenant FOREIGN KEY(batch_schedule_id, merchant_id) REFERENCES batch_schedules (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_bookings_customer_tenant FOREIGN KEY(customer_id, merchant_id) REFERENCES customers (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_bookings_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_bookings_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_bookings_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT uq_bookings_reference UNIQUE (booking_reference)
);

CREATE INDEX ix_bookings_merchant_date ON bookings (merchant_id, booking_date);

CREATE INDEX ix_bookings_service_date ON bookings (service_id, booking_date);

CREATE INDEX ix_bookings_staff_date ON bookings (staff_member_id, booking_date);

INSERT INTO alembic_version (version_num) VALUES ('cbdbf24900c6') RETURNING alembic_version.version_num;

-- Running upgrade cbdbf24900c6 -> d71e2a9014bc

ALTER TABLE bookings ADD COLUMN public_token_hash VARCHAR(64);

ALTER TABLE bookings ADD COLUMN amount_paid NUMERIC(12, 2) DEFAULT '0' NOT NULL;

ALTER TABLE bookings ADD COLUMN payment_review_required BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE bookings ADD CONSTRAINT uq_booking_id_merchant UNIQUE (id, merchant_id);

CREATE TABLE merchant_payment_configs (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    provider VARCHAR(20) NOT NULL, 
    mode VARCHAR(8) NOT NULL, 
    key_id VARCHAR(100) NOT NULL, 
    key_secret_encrypted TEXT NOT NULL, 
    webhook_secret_encrypted TEXT NOT NULL, 
    webhook_id UUID NOT NULL, 
    is_current BOOLEAN NOT NULL, 
    is_enabled BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_merchant_payment_configs PRIMARY KEY (id), 
    CONSTRAINT fk_merchant_payment_configs_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_payment_config_id_merchant UNIQUE (id, merchant_id), 
    CONSTRAINT ck_merchant_payment_configs_provider_razorpay CHECK (provider = 'RAZORPAY'), 
    CONSTRAINT ck_merchant_payment_configs_valid_mode CHECK (mode IN ('TEST', 'LIVE')), 
    CONSTRAINT uq_merchant_payment_configs_webhook_id UNIQUE (webhook_id)
);

CREATE UNIQUE INDEX uq_current_payment_config ON merchant_payment_configs (merchant_id) WHERE is_current;

CREATE TABLE payment_transactions (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    booking_id UUID NOT NULL, 
    config_id UUID NOT NULL, 
    provider VARCHAR(20) NOT NULL, 
    receipt VARCHAR(40) NOT NULL, 
    provider_order_id VARCHAR(100), 
    provider_payment_id VARCHAR(100), 
    amount NUMERIC(12, 2) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    failure_code VARCHAR(80), 
    failure_reason VARCHAR(80), 
    reconciliation_state VARCHAR(40), 
    captured_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_payment_transactions PRIMARY KEY (id), 
    CONSTRAINT fk_payment_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_payment_config_tenant FOREIGN KEY(config_id, merchant_id) REFERENCES merchant_payment_configs (id, merchant_id) ON DELETE RESTRICT, 
    CONSTRAINT ck_payment_transactions_positive_amount CHECK (amount > 0), 
    CONSTRAINT ck_payment_transactions_inr_currency CHECK (currency = 'INR'), 
    CONSTRAINT ck_payment_transactions_valid_payment_status CHECK (status IN ('CREATING','CREATED','UNKNOWN','AUTHORIZED','CAPTURED','FAILED')), 
    CONSTRAINT uq_payment_transactions_receipt UNIQUE (receipt), 
    CONSTRAINT uq_payment_transactions_provider_order_id UNIQUE (provider_order_id), 
    CONSTRAINT uq_payment_transactions_provider_payment_id UNIQUE (provider_payment_id)
);

CREATE INDEX ix_payment_booking ON payment_transactions (booking_id);

CREATE TABLE payment_webhook_events (
    id UUID NOT NULL, 
    config_id UUID NOT NULL, 
    provider VARCHAR(20) NOT NULL, 
    provider_event_id VARCHAR(200), 
    event_type VARCHAR(100) NOT NULL, 
    dedupe_key VARCHAR(64) NOT NULL, 
    payload_hash VARCHAR(64) NOT NULL, 
    provider_order_id VARCHAR(100), 
    provider_payment_id VARCHAR(100), 
    processing_status VARCHAR(20) NOT NULL, 
    error_code VARCHAR(80), 
    processed_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_payment_webhook_events PRIMARY KEY (id), 
    CONSTRAINT fk_payment_webhook_events_config_id_merchant_payment_configs FOREIGN KEY(config_id) REFERENCES merchant_payment_configs (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_payment_webhook_events_dedupe_key UNIQUE (dedupe_key)
);

UPDATE alembic_version SET version_num='d71e2a9014bc' WHERE alembic_version.version_num = 'cbdbf24900c6';

-- Running upgrade d71e2a9014bc -> e82f3b0125cd

ALTER TABLE payment_webhook_events ADD CONSTRAINT uq_webhook_config_event UNIQUE (config_id, provider_event_id);

CREATE TABLE payment_capture_anomalies (
    id UUID NOT NULL, 
    transaction_id UUID NOT NULL, 
    provider_payment_id VARCHAR(100) NOT NULL, 
    amount NUMERIC(12, 2) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    reason VARCHAR(40) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_payment_capture_anomalies PRIMARY KEY (id), 
    CONSTRAINT fk_payment_capture_anomalies_transaction_id_payment_tra_9c22 FOREIGN KEY(transaction_id) REFERENCES payment_transactions (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_capture_anomaly_payment UNIQUE (transaction_id, provider_payment_id)
);

UPDATE alembic_version SET version_num='e82f3b0125cd' WHERE alembic_version.version_num = 'd71e2a9014bc';

-- Running upgrade e82f3b0125cd -> f93a4c1236de

CREATE TABLE waitlist_entries (
    id UUID NOT NULL, 
    whatsapp VARCHAR(16) NOT NULL, 
    business_type VARCHAR(64) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    consented_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_waitlist_entries PRIMARY KEY (id), 
    CONSTRAINT uq_waitlist_entries_whatsapp UNIQUE (whatsapp)
);

UPDATE alembic_version SET version_num='f93a4c1236de' WHERE alembic_version.version_num = 'e82f3b0125cd';

-- Running upgrade f93a4c1236de -> a7d8c9012f34

ALTER TABLE waitlist_entries ADD COLUMN name VARCHAR(120);

UPDATE alembic_version SET version_num='a7d8c9012f34' WHERE alembic_version.version_num = 'f93a4c1236de';

-- Running upgrade a7d8c9012f34 -> c6b2e4d9108a

ALTER TABLE services ADD COLUMN reschedule_cutoff_hours INTEGER;

ALTER TABLE services ADD COLUMN allow_cancellations BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE services ADD COLUMN cancel_cutoff_hours INTEGER DEFAULT 0 NOT NULL;

ALTER TABLE services ADD CONSTRAINT ck_services_ck_services_reschedule_cutoff_nonnegative CHECK (reschedule_cutoff_hours IS NULL OR reschedule_cutoff_hours >= 0);

ALTER TABLE services ADD CONSTRAINT ck_services_ck_services_cancel_cutoff_nonnegative CHECK (cancel_cutoff_hours >= 0);

ALTER TABLE bookings ADD COLUMN management_token_hash VARCHAR(64);

ALTER TABLE bookings ADD CONSTRAINT uq_bookings_management_token_hash UNIQUE (management_token_hash);

UPDATE alembic_version SET version_num='c6b2e4d9108a' WHERE alembic_version.version_num = 'a7d8c9012f34';

-- Running upgrade c6b2e4d9108a -> b7e3f29c41aa

ALTER TABLE merchants ADD COLUMN trial_ends_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE merchants ADD COLUMN subscription_status VARCHAR(20) DEFAULT 'trialing' NOT NULL;

ALTER TABLE merchants ADD COLUMN razorpay_subscription_id VARCHAR(80);

ALTER TABLE merchants ADD COLUMN current_period_end TIMESTAMP WITH TIME ZONE;

ALTER TABLE merchants ADD COLUMN cancel_at_period_end BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE merchants ADD COLUMN checkout_confirmed_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE merchants ADD COLUMN subscription_authenticated_at TIMESTAMP WITH TIME ZONE;

UPDATE merchants SET trial_ends_at = CURRENT_TIMESTAMP + INTERVAL '30 days';

ALTER TABLE merchants ALTER COLUMN trial_ends_at SET NOT NULL;

ALTER TABLE merchants ADD CONSTRAINT uq_merchants_razorpay_subscription_id UNIQUE (razorpay_subscription_id);

ALTER TABLE merchants ADD CONSTRAINT ck_merchants_ck_merchants_merchant_subscription_status CHECK (subscription_status IN ('trialing', 'active', 'past_due', 'expired', 'cancelled'));

CREATE TABLE billing_payments (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    razorpay_payment_id VARCHAR(80) NOT NULL, 
    razorpay_subscription_id VARCHAR(80) NOT NULL, 
    amount_paise INTEGER NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    status VARCHAR(30) NOT NULL, 
    paid_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL, 
    CONSTRAINT pk_billing_payments PRIMARY KEY (id), 
    CONSTRAINT fk_billing_payments_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_billing_payments_razorpay_payment_id UNIQUE (razorpay_payment_id), 
    CONSTRAINT ck_billing_payments_ck_billing_payments_amount_nonnegative CHECK (amount_paise >= 0)
);

CREATE INDEX ix_billing_payments_merchant_created ON billing_payments (merchant_id, created_at);

CREATE TABLE billing_webhook_events (
    event_id VARCHAR(120) NOT NULL, 
    event_type VARCHAR(80) NOT NULL, 
    subscription_id VARCHAR(80), 
    payload_hash VARCHAR(64) NOT NULL, 
    processing_status VARCHAR(20) NOT NULL, 
    error_code VARCHAR(60), 
    event_created_at TIMESTAMP WITH TIME ZONE, 
    received_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL, 
    processed_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_billing_webhook_events PRIMARY KEY (event_id)
);

CREATE INDEX ix_billing_webhook_events_subscription_created ON billing_webhook_events (subscription_id, event_created_at);

UPDATE alembic_version SET version_num='b7e3f29c41aa' WHERE alembic_version.version_num = 'c6b2e4d9108a';

-- Running upgrade b7e3f29c41aa -> d4c2e6a91b70

ALTER TABLE merchants ADD COLUMN billing_delinquent_at TIMESTAMP WITH TIME ZONE;

UPDATE alembic_version SET version_num='d4c2e6a91b70' WHERE alembic_version.version_num = 'b7e3f29c41aa';

-- Running upgrade d4c2e6a91b70 -> e913f6b2a004

CREATE TABLE meta_webhook_events (
    body_sha256 VARCHAR(64) NOT NULL, 
    object_type VARCHAR(80) NOT NULL, 
    processing_status VARCHAR(20) NOT NULL, 
    received_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL, 
    CONSTRAINT pk_meta_webhook_events PRIMARY KEY (body_sha256), 
    CONSTRAINT ck_meta_webhook_events_meta_webhook_processing_status CHECK (processing_status IN ('received', 'ignored', 'processed'))
);

CREATE INDEX ix_meta_webhook_events_received_at ON meta_webhook_events (received_at);

UPDATE alembic_version SET version_num='e913f6b2a004' WHERE alembic_version.version_num = 'd4c2e6a91b70';

-- Running upgrade e913f6b2a004 -> f6a2c1e9d803

CREATE INDEX ix_bookings_merchant_customer_created ON bookings (merchant_id, customer_id, created_at);

UPDATE alembic_version SET version_num='f6a2c1e9d803' WHERE alembic_version.version_num = 'e913f6b2a004';

-- Running upgrade f6a2c1e9d803 -> a81d7e4c902b

CREATE TABLE trial_reminder_deliveries (
    merchant_id UUID NOT NULL, 
    kind VARCHAR(16) NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    attempt_count INTEGER DEFAULT '0' NOT NULL, 
    last_attempt_at TIMESTAMP WITH TIME ZONE, 
    sent_at TIMESTAMP WITH TIME ZONE, 
    provider_message_id VARCHAR(120), 
    CONSTRAINT pk_trial_reminder_deliveries PRIMARY KEY (merchant_id, kind), 
    CONSTRAINT fk_trial_reminder_deliveries_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE CASCADE, 
    CONSTRAINT ck_trial_reminder_deliveries_trial_reminder_kind CHECK (kind IN ('three_days', 'one_day', 'ended')), 
    CONSTRAINT ck_trial_reminder_deliveries_trial_reminder_status CHECK (status IN ('pending', 'sent', 'failed')), 
    CONSTRAINT ck_trial_reminder_deliveries_trial_reminder_attempts_no_b6a3 CHECK (attempt_count >= 0)
);

UPDATE alembic_version SET version_num='a81d7e4c902b' WHERE alembic_version.version_num = 'f6a2c1e9d803';

-- Running upgrade a81d7e4c902b -> c82a6d91e5f0

ALTER TABLE bookings ADD COLUMN whatsapp_consent_at TIMESTAMP WITH TIME ZONE;

CREATE TABLE message_log (
    id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    booking_id UUID, 
    recipient VARCHAR(20) NOT NULL, 
    template_name VARCHAR(100) NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    attempts INTEGER DEFAULT '0' NOT NULL, 
    provider_message_id VARCHAR(255), 
    error_code VARCHAR(32), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_message_log PRIMARY KEY (id), 
    CONSTRAINT fk_message_log_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE CASCADE, 
    CONSTRAINT ck_message_log_ck_message_log_message_log_status CHECK (status IN ('queued', 'sent', 'failed', 'delivered', 'read')), 
    CONSTRAINT ck_message_log_ck_message_log_message_log_attempts CHECK (attempts BETWEEN 0 AND 3), 
    CONSTRAINT uq_message_log_provider_message_id UNIQUE (provider_message_id), 
    CONSTRAINT fk_message_log_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE CASCADE
);

CREATE INDEX ix_message_log_merchant_id ON message_log (merchant_id);

CREATE TABLE whatsapp_webhook_events (
    id UUID NOT NULL, 
    event_key VARCHAR(64) NOT NULL, 
    received_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_whatsapp_webhook_events PRIMARY KEY (id), 
    CONSTRAINT uq_whatsapp_webhook_events_event_key UNIQUE (event_key)
);

CREATE TABLE meta_inbound_messages (
    id UUID NOT NULL, 
    provider_message_id VARCHAR(255) NOT NULL, 
    message_type VARCHAR(32) NOT NULL, 
    received_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_meta_inbound_messages PRIMARY KEY (id), 
    CONSTRAINT uq_meta_inbound_messages_provider_message_id UNIQUE (provider_message_id)
);

UPDATE alembic_version SET version_num='c82a6d91e5f0' WHERE alembic_version.version_num = 'a81d7e4c902b';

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
