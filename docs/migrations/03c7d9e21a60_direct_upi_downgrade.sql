BEGIN;

-- Running downgrade 03c7d9e21a60 -> f02a8b6d4c11

DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM bookings WHERE payment_claimed_at IS NOT NULL
                   OR payment_received_at IS NOT NULL OR payment_upi_id IS NOT NULL
                   OR refund_resolution IS NOT NULL) THEN
          RAISE EXCEPTION 'Downgrade refused: UPI instructions or payment review history exist';
        END IF;
      END $$;;

ALTER TABLE bookings DROP COLUMN refund_resolution;

ALTER TABLE bookings DROP COLUMN payment_payee_name;

ALTER TABLE bookings DROP COLUMN payment_upi_id;

ALTER TABLE bookings DROP COLUMN payment_txn_ref;

ALTER TABLE bookings DROP COLUMN payment_received_at;

ALTER TABLE bookings DROP COLUMN payment_claimed_at;

ALTER TABLE merchants DROP COLUMN upi_payee_name;

ALTER TABLE merchants DROP COLUMN upi_id;

UPDATE alembic_version SET version_num='f02a8b6d4c11' WHERE alembic_version.version_num = '03c7d9e21a60';

COMMIT;
