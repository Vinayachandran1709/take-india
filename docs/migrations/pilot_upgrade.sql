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

COMMIT;
