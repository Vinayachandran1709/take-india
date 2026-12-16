BEGIN;

-- Running downgrade f02a8b6d4c11 -> c82a6d91e5f0

DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM booking_management_links)
             OR EXISTS (SELECT 1 FROM bookings WHERE refund_due
                        OR advance_status IN ('AWAITING', 'CLAIMED', 'NOT_RECEIVED')) THEN
            RAISE EXCEPTION 'Downgrade refused: management links or advance review state exist';
          END IF;
        END $$;;

DROP TABLE booking_management_links;

ALTER TABLE bookings DROP CONSTRAINT ck_bookings_booking_advance_status;

ALTER TABLE bookings DROP COLUMN advance_status;

ALTER TABLE bookings DROP COLUMN refund_due;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_change_cutoff_nonnegative;

ALTER TABLE merchants DROP COLUMN change_cutoff_hours;

UPDATE alembic_version SET version_num='c82a6d91e5f0' WHERE alembic_version.version_num = 'f02a8b6d4c11';

COMMIT;

