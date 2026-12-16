BEGIN;

-- Running downgrade 7a41f0d62b33 -> 03c7d9e21a60

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM bookings WHERE is_demo) THEN
        RAISE EXCEPTION 'Downgrade refused: demo booking eligibility history exists';
      END IF;
    END $$;;

DROP INDEX uq_booking_demo_customer;

ALTER TABLE bookings DROP CONSTRAINT ck_bookings_booking_demo_free;

ALTER TABLE services DROP CONSTRAINT ck_services_service_demo_free;

ALTER TABLE bookings DROP COLUMN is_demo;

ALTER TABLE services DROP COLUMN is_free_demo;

UPDATE alembic_version SET version_num='03c7d9e21a60' WHERE alembic_version.version_num = '7a41f0d62b33';

COMMIT;
