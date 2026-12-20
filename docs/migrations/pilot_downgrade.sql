BEGIN;

-- Running downgrade 10ac00000002 -> 10ac00000001

DO $$ BEGIN
        IF EXISTS (SELECT FROM whatsapp_redirect_windows)
        OR EXISTS (SELECT FROM merchants WHERE area IS NOT NULL OR owner_alert_phone IS NOT NULL
                    OR maps_url IS NOT NULL OR owner_staff_id IS NOT NULL)
        OR EXISTS (SELECT FROM bookings b JOIN customers c ON c.id=b.customer_id
                   AND c.merchant_id=b.merchant_id WHERE b.customer_note IS NOT NULL
                   OR b.attendance_marked_at IS NOT NULL OR b.staff_requested IS NOT NULL
                   OR b.customer_display_name IS DISTINCT FROM c.full_name)
        THEN RAISE EXCEPTION 'Preserve pilot operations. Use a forward fix.'; END IF;
        END $$;

DROP TABLE whatsapp_redirect_windows;

ALTER TABLE bookings DROP COLUMN customer_display_name,
        DROP COLUMN customer_note, DROP COLUMN staff_requested, DROP COLUMN attendance_marked_at;

ALTER TABLE merchants DROP COLUMN area, DROP COLUMN owner_alert_phone,
        DROP COLUMN maps_url, DROP COLUMN owner_staff_id;

UPDATE alembic_version SET version_num='10ac00000001' WHERE alembic_version.version_num = '10ac00000002';

-- Running downgrade 10ac00000001 -> 9e72b1a430c6

DO $$ BEGIN
        IF EXISTS (SELECT FROM merchants WHERE trial_ends_at IS NULL OR trial_started_at IS NOT NULL
                    OR retain_advance)
        OR EXISTS (SELECT FROM bookings b JOIN services s ON s.id=b.service_id AND s.merchant_id=b.merchant_id
            WHERE b.booking_status::text='PAYMENT_UNDER_REVIEW' OR b.balance_received_at IS NOT NULL
            OR b.refund_note IS NOT NULL OR b.refund_resolution='retained'
            OR b.cancelled_by_customer OR b.retention_disclosed
            OR b.service_title IS DISTINCT FROM s.title OR b.service_category IS DISTINCT FROM s.category
            OR b.duration_minutes IS DISTINCT FROM COALESCE(s.duration_minutes,
                EXTRACT(epoch FROM (b.end_time-b.start_time))::int / 60))
        THEN RAISE EXCEPTION 'Preserve pilot records. Use a forward fix.'; END IF;
        END $$;

DROP INDEX uq_booking_demo_customer;

ALTER TABLE bookings DROP CONSTRAINT ck_bookings_pending_requires_expiry;

ALTER TYPE booking_status RENAME TO pilot_booking_status;

CREATE TYPE booking_status AS ENUM
        ('PENDING_PAYMENT','CONFIRMED','COMPLETED','CANCELLED','NO_SHOW','EXPIRED');

ALTER TABLE bookings ALTER COLUMN booking_status TYPE booking_status
        USING booking_status::text::booking_status;

DROP TYPE pilot_booking_status;

ALTER TABLE bookings ADD CONSTRAINT ck_bookings_pending_requires_expiry
        CHECK (booking_status <> 'PENDING_PAYMENT' OR hold_expires_at IS NOT NULL);

CREATE UNIQUE INDEX uq_booking_demo_customer ON bookings (merchant_id,customer_id)
        WHERE is_demo AND booking_status <> 'CANCELLED';

ALTER TABLE merchants ALTER COLUMN trial_ends_at SET NOT NULL,
        DROP COLUMN trial_started_at, DROP COLUMN retain_advance;

ALTER TABLE bookings DROP COLUMN service_title, DROP COLUMN service_category,
        DROP COLUMN duration_minutes, DROP COLUMN balance_received_at, DROP COLUMN cancelled_by_customer,
        DROP COLUMN retention_disclosed, DROP COLUMN refund_note;

UPDATE alembic_version SET version_num='9e72b1a430c6' WHERE alembic_version.version_num = '10ac00000001';

COMMIT;
