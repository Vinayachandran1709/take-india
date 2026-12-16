BEGIN;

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

COMMIT;
