BEGIN;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000007') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


-- Running downgrade 10ac00000007 -> 10ac00000006

DO $$ BEGIN
        IF EXISTS (SELECT FROM customer_message_tasks)
        OR EXISTS (SELECT FROM media_assets)
        OR EXISTS (SELECT FROM merchant_faqs)
        OR EXISTS (SELECT FROM merchant_slug_aliases)
        OR EXISTS (SELECT FROM contact_checks)
        OR EXISTS (SELECT FROM message_log WHERE attempts > 3)
        OR EXISTS (SELECT FROM merchants WHERE upi_button_enabled
            OR (advance_rule IS NOT NULL
                AND advance_rule <> CASE WHEN retain_advance THEN 'KEEP' ELSE 'REFUND_UNTIL' END)
            OR advance_refund_hours <> 0 OR slot_interval_minutes <> 30
            OR min_notice_minutes <> 60 OR buffer_minutes <> 0 OR booking_window_days <> 90
            OR email_verified_at IS NOT NULL OR alert_phone_verified IS NOT NULL)
        OR EXISTS (SELECT FROM customers WHERE offers_opt_in_at IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve Stage 1 data and settings; use a forward fix.';
        END IF;
    END $$;

DROP TABLE contact_checks;

DROP TABLE merchant_slug_aliases;

DROP TABLE merchant_faqs;

DROP TABLE media_assets;

DROP TABLE customer_message_tasks;

DROP INDEX ix_message_log_due;

ALTER TABLE message_log
        DROP CONSTRAINT ck_message_log_attempts,
        ADD CONSTRAINT ck_message_log_ck_message_log_message_log_attempts
            CHECK (attempts BETWEEN 0 AND 3);

ALTER TABLE message_log DROP COLUMN email_sent_at;

ALTER TABLE message_log DROP COLUMN locked_until;

ALTER TABLE message_log DROP COLUMN next_attempt_at;

ALTER TABLE message_log DROP COLUMN payload;

ALTER TABLE message_log DROP COLUMN dedupe_key;

ALTER TABLE message_log DROP COLUMN kind;

ALTER TABLE customers DROP COLUMN offers_opt_out_at;

ALTER TABLE customers DROP COLUMN offers_opt_in_version;

ALTER TABLE customers DROP COLUMN offers_opt_in_at;

ALTER TABLE bookings DROP COLUMN consent_text_version;

ALTER TABLE bookings DROP COLUMN cancelled_at;

ALTER TABLE bookings DROP COLUMN advance_refund_hours;

ALTER TABLE bookings DROP COLUMN advance_rule;

ALTER TABLE bookings DROP COLUMN buffer_minutes;

ALTER TABLE services DROP COLUMN payment_mode;

ALTER TABLE merchants DROP COLUMN alert_phone_verified;

ALTER TABLE merchants DROP COLUMN email_verified_at;

ALTER TABLE merchants DROP COLUMN booking_window_days;

ALTER TABLE merchants DROP COLUMN buffer_minutes;

ALTER TABLE merchants DROP COLUMN min_notice_minutes;

ALTER TABLE merchants DROP COLUMN slot_interval_minutes;

ALTER TABLE merchants DROP COLUMN advance_refund_hours;

ALTER TABLE merchants DROP COLUMN advance_rule;

ALTER TABLE merchants DROP COLUMN upi_button_enabled;

UPDATE alembic_version SET version_num='10ac00000006' WHERE alembic_version.version_num = '10ac00000007';

-- Running downgrade 10ac00000006 -> 10ac00000005

DO $$ BEGIN
        IF EXISTS (SELECT FROM batch_schedules WHERE one_off_date IS NULL
            GROUP BY service_id, day_of_week, start_time HAVING count(*) > 1)
        OR EXISTS (SELECT FROM merchants WHERE NOT customer_cancellations_allowed
            OR NOT show_staff_to_customers OR subscription_plan_id IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve policy and schedule history; use a forward fix.';
        END IF;
    END $$;

DROP INDEX uq_batch_schedule_identity;

CREATE UNIQUE INDEX uq_batch_schedule_identity ON batch_schedules
        (service_id, day_of_week, start_time) WHERE one_off_date IS NULL;

ALTER TABLE merchants DROP COLUMN subscription_legacy_eligible;

ALTER TABLE merchants DROP COLUMN subscription_amount_paise;

ALTER TABLE merchants DROP COLUMN subscription_plan_id;

ALTER TABLE merchants DROP COLUMN show_staff_to_customers;

ALTER TABLE merchants DROP COLUMN customer_cancellations_allowed;

UPDATE alembic_version SET version_num='10ac00000005' WHERE alembic_version.version_num = '10ac00000006';

-- Running downgrade 10ac00000005 -> 10ac00000004

DO $$ BEGIN
        IF EXISTS (SELECT FROM services WHERE demo_seats_per_session IS NOT NULL) THEN
            RAISE EXCEPTION 'Preserve shared trial seat settings. Use a forward fix.';
        END IF;
    END $$;

ALTER TABLE services DROP COLUMN demo_seats_per_session;

UPDATE alembic_version SET version_num='10ac00000004' WHERE alembic_version.version_num = '10ac00000005';

-- Running downgrade 10ac00000004 -> 10ac00000003

DO $$ BEGIN
        IF EXISTS (SELECT FROM services WHERE appointment_options IS NOT NULL)
        OR EXISTS (SELECT FROM bookings WHERE appointment_items IS NOT NULL) THEN
            RAISE EXCEPTION 'Preserve appointment selections. Use a forward fix.';
        END IF;
    END $$;

ALTER TABLE bookings DROP COLUMN appointment_items;

ALTER TABLE services DROP COLUMN appointment_options;

UPDATE alembic_version SET version_num='10ac00000003' WHERE alembic_version.version_num = '10ac00000004';

-- Running downgrade 10ac00000003 -> 10ac00000002

DO $$ BEGIN
        IF EXISTS (SELECT FROM operating_hours WHERE additional_windows IS NOT NULL)
        OR EXISTS (SELECT FROM staff_members WHERE weekly_hours IS NOT NULL) THEN
            RAISE EXCEPTION 'Preserve customized hours. Use a forward fix.';
        END IF;
    END $$;

ALTER TABLE staff_members DROP COLUMN weekly_hours;

ALTER TABLE operating_hours DROP COLUMN additional_windows;

UPDATE alembic_version SET version_num='10ac00000002' WHERE alembic_version.version_num = '10ac00000003';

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

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '9e72b1a430c6') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
