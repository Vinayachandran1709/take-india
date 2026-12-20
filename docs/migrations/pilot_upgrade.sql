BEGIN;

-- Running upgrade 9e72b1a430c6 -> 10ac00000001

ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'PAYMENT_UNDER_REVIEW';

ALTER TABLE merchants ALTER COLUMN trial_ends_at DROP NOT NULL,
        ADD trial_started_at timestamptz, ADD retain_advance boolean NOT NULL DEFAULT false;

ALTER TABLE bookings ADD service_title varchar(160),
        ADD service_category varchar(160), ADD duration_minutes integer,
        ADD balance_received_at timestamptz, ADD cancelled_by_customer boolean DEFAULT false NOT NULL,
        ADD retention_disclosed boolean DEFAULT false NOT NULL, ADD refund_note varchar(300);

UPDATE bookings b SET service_title=s.title, service_category=s.category,
        duration_minutes=COALESCE(s.duration_minutes, EXTRACT(epoch FROM (b.end_time-b.start_time))::int / 60)
        FROM services s WHERE s.id=b.service_id AND s.merchant_id=b.merchant_id;

UPDATE alembic_version SET version_num='10ac00000001' WHERE alembic_version.version_num = '9e72b1a430c6';

-- Running upgrade 10ac00000001 -> 10ac00000002

ALTER TABLE merchants ADD area varchar(120), ADD owner_alert_phone varchar(24),
        ADD maps_url varchar(2048), ADD owner_staff_id uuid;

ALTER TABLE bookings ADD customer_display_name varchar(160),
        ADD customer_note varchar(500), ADD staff_requested boolean,
        ADD attendance_marked_at timestamptz;

UPDATE bookings b SET customer_display_name=c.full_name FROM customers c
        WHERE c.id=b.customer_id AND c.merchant_id=b.merchant_id;

CREATE TABLE whatsapp_redirect_windows
        (sender_hash varchar(64) PRIMARY KEY, reserved_at timestamptz NOT NULL);

UPDATE alembic_version SET version_num='10ac00000002' WHERE alembic_version.version_num = '10ac00000001';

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
