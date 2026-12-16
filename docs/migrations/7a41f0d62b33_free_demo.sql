BEGIN;

-- Running upgrade 03c7d9e21a60 -> 7a41f0d62b33

ALTER TABLE services ADD COLUMN is_free_demo BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE bookings ADD COLUMN is_demo BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE services ADD CONSTRAINT ck_services_service_demo_free CHECK (NOT is_free_demo OR (price = 0 AND advance_token_amount = 0));

ALTER TABLE bookings ADD CONSTRAINT ck_bookings_booking_demo_free CHECK (NOT is_demo OR (total_amount = 0 AND amount_to_pay = 0));

CREATE UNIQUE INDEX uq_booking_demo_customer ON bookings (merchant_id, customer_id) WHERE is_demo AND booking_status <> 'CANCELLED';

UPDATE alembic_version SET version_num='7a41f0d62b33' WHERE alembic_version.version_num = '03c7d9e21a60';

COMMIT;
