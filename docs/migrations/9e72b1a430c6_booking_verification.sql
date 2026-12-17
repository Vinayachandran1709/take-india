BEGIN;

-- Running upgrade 8c4a0e71d925 -> 9e72b1a430c6

ALTER TABLE bookings ADD COLUMN captcha_token_hash VARCHAR(64);

ALTER TABLE bookings ADD CONSTRAINT uq_bookings_captcha_token_hash UNIQUE (captcha_token_hash);

UPDATE alembic_version SET version_num='9e72b1a430c6' WHERE alembic_version.version_num = '8c4a0e71d925';

COMMIT;
