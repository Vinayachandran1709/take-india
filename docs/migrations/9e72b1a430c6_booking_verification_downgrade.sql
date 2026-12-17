BEGIN;

-- Running downgrade 9e72b1a430c6 -> 8c4a0e71d925

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM bookings WHERE captcha_token_hash IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: booking verification history exists';
      END IF;
    END $$;;

ALTER TABLE bookings DROP CONSTRAINT uq_bookings_captcha_token_hash;

ALTER TABLE bookings DROP COLUMN captcha_token_hash;

UPDATE alembic_version SET version_num='8c4a0e71d925' WHERE alembic_version.version_num = '9e72b1a430c6';

COMMIT;
