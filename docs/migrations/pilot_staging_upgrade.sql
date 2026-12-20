BEGIN;

-- Running upgrade 10ac00000002 -> 10ac00000003

ALTER TABLE operating_hours ADD COLUMN additional_windows jsonb;

ALTER TABLE staff_members ADD COLUMN weekly_hours jsonb;

UPDATE alembic_version SET version_num='10ac00000003' WHERE alembic_version.version_num = '10ac00000002';

-- Running upgrade 10ac00000003 -> 10ac00000004

ALTER TABLE services ADD COLUMN appointment_options jsonb;

ALTER TABLE bookings ADD COLUMN appointment_items jsonb;

UPDATE alembic_version SET version_num='10ac00000004' WHERE alembic_version.version_num = '10ac00000003';

-- Running upgrade 10ac00000004 -> 10ac00000005

ALTER TABLE services ADD COLUMN demo_seats_per_session integer
        CHECK (demo_seats_per_session BETWEEN 1 AND 20);

UPDATE alembic_version SET version_num='10ac00000005' WHERE alembic_version.version_num = '10ac00000004';

COMMIT;
