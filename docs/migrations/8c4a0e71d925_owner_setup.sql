BEGIN;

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

COMMIT;

