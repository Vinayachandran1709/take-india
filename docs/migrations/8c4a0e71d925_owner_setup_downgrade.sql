BEGIN;

-- Running downgrade 8c4a0e71d925 -> d6f8a2c071bb

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM auth_sessions) OR EXISTS (SELECT 1 FROM password_resets)
         OR EXISTS (SELECT 1 FROM merchants WHERE auth_version <> 0
                    OR onboarding_status <> 'complete' OR onboarding_first_service_id IS NOT NULL
                    OR onboarding_service_hash IS NOT NULL
                    OR business_vertical IS NOT NULL OR city IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: owner session or setup history exists';
      END IF;
    END $$;;

DROP INDEX ix_password_resets_merchant_id;

DROP TABLE password_resets;

DROP INDEX ix_auth_sessions_previous_refresh_hash;

DROP INDEX ix_auth_sessions_merchant_id;

DROP TABLE auth_sessions;

ALTER TABLE merchants DROP CONSTRAINT fk_merchant_onboarding_service_tenant;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_business_vertical;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_onboarding_status;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_auth_version;

ALTER TABLE merchants DROP COLUMN city;

ALTER TABLE merchants DROP COLUMN business_vertical;

ALTER TABLE merchants DROP COLUMN onboarding_service_hash;

ALTER TABLE merchants DROP COLUMN onboarding_first_service_id;

ALTER TABLE merchants DROP COLUMN onboarding_status;

ALTER TABLE merchants DROP COLUMN auth_version;

UPDATE alembic_version SET version_num='d6f8a2c071bb' WHERE alembic_version.version_num = '8c4a0e71d925';

COMMIT;

