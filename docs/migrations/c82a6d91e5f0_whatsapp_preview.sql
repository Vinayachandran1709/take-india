BEGIN;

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

COMMIT;
