BEGIN;

-- typein Release 4, PRODUCTION database only.

-- Give up after 10 seconds instead of making the app wait.
SET LOCAL lock_timeout = '10s';

DO $$ BEGIN
    IF EXISTS (SELECT FROM merchants WHERE slug = 'stage-one-test') THEN
        RAISE EXCEPTION 'Wrong database: this file is for production. Nothing was changed.';
    END IF;
END $$;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000009') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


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
