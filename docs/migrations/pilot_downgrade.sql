BEGIN;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000010') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


-- Running downgrade 10ac00000010 -> 10ac00000009

DO $$ BEGIN
        IF EXISTS (SELECT FROM customer_messages) OR EXISTS (SELECT FROM whatsapp_connections) OR EXISTS (SELECT FROM instagram_comments) OR EXISTS (SELECT FROM instagram_auto_dms) OR EXISTS (SELECT FROM instagram_logins) OR EXISTS (SELECT FROM instagram_connections)
        OR EXISTS (SELECT FROM customer_message_tasks WHERE status = 'SENT')
        THEN RAISE EXCEPTION 'Preserve Release 4 data; use a forward fix.';
        END IF;
    END $$;

ALTER TABLE customer_message_tasks
        DROP CONSTRAINT ck_customer_message_tasks_status,
        ADD CONSTRAINT ck_customer_message_tasks_status CHECK (
            status IN ('PENDING','OPENED','DISMISSED','SUPERSEDED'));

DROP TABLE customer_messages;

DROP TABLE whatsapp_connections;

DROP TABLE instagram_comments;

DROP TABLE instagram_auto_dms;

DROP TABLE instagram_logins;

DROP TABLE instagram_connections;

UPDATE alembic_version SET version_num='10ac00000009' WHERE alembic_version.version_num = '10ac00000010';

-- Running downgrade 10ac00000009 -> 10ac00000008

DO $$ BEGIN
        IF EXISTS (SELECT FROM merchants WHERE is_demo_store
            OR manual_access_until IS NOT NULL OR referral_code IS NOT NULL)
        OR EXISTS (SELECT FROM affiliate_deliveries)
        OR EXISTS (SELECT FROM manual_access_records)
        OR EXISTS (SELECT FROM bookings WHERE customer_request_id IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve Release 3 data; use a forward fix.';
        END IF;
    END $$;

ALTER TABLE trial_reminder_deliveries DROP COLUMN first_attempt_at;

DROP TABLE affiliate_deliveries;

DROP TABLE login_attempts;

DROP TABLE manual_access_records;

ALTER TABLE bookings DROP CONSTRAINT uq_bookings_customer_request,
        DROP COLUMN customer_request_id;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_demo_store,
        DROP CONSTRAINT ck_merchants_referral, DROP COLUMN referral_note,
        DROP COLUMN referral_captured_at, DROP COLUMN referral_code,
        DROP COLUMN manual_access_until, DROP COLUMN is_demo_store;

UPDATE alembic_version SET version_num='10ac00000008' WHERE alembic_version.version_num = '10ac00000009';

-- Running downgrade 10ac00000008 -> 10ac00000007

DO $$ BEGIN
        IF EXISTS (SELECT FROM import_runs) OR EXISTS (SELECT FROM client_messages) OR EXISTS (SELECT FROM next_visits) OR EXISTS (SELECT FROM money_entries) OR EXISTS (SELECT FROM plan_links) OR EXISTS (SELECT FROM plan_uses) OR EXISTS (SELECT FROM class_marks) OR EXISTS (SELECT FROM booking_guests) OR EXISTS (SELECT FROM plan_dues) OR EXISTS (SELECT FROM plan_batches) OR EXISTS (SELECT FROM client_plan_services) OR EXISTS (SELECT FROM client_plans) OR EXISTS (SELECT FROM plan_offer_services) OR EXISTS (SELECT FROM plan_offers) OR EXISTS (SELECT FROM people)
        OR EXISTS (SELECT FROM merchants WHERE business_vertical IS NOT NULL
            AND business_vertical NOT IN ('SALON','BRIDAL_STUDIO','NAIL_STUDIO','YOGA_DANCE','BEAUTY_CLINIC','HEALTH_WELLNESS'))
        OR EXISTS (SELECT FROM merchants WHERE settings_pin_hash IS NOT NULL OR settings_pin_failures <> 0
            OR settings_pin_locked_until IS NOT NULL OR station_limit IS NOT NULL OR public_booking_limit <> 5
            OR morning_message_hour IS DISTINCT FROM 8 OR NOT monthly_report_email OR review_url IS NOT NULL
            OR setup_marks <> '{}'::jsonb OR setup_hidden_at IS NOT NULL)
        OR EXISTS (SELECT FROM auth_sessions WHERE settings_unlocked_until IS NOT NULL)
        OR EXISTS (SELECT FROM services WHERE repeat_after_days IS NOT NULL OR before_visit_note IS NOT NULL)
        OR EXISTS (SELECT FROM bookings WHERE person_id IS NOT NULL OR seats <> 1 OR source <> 'STORE'
            OR request_id IS NOT NULL OR series_id IS NOT NULL
            OR client_plan_id IS NOT NULL OR original_total IS NOT NULL)
        OR EXISTS (SELECT FROM customers WHERE messages_ok_at IS NOT NULL
            OR messages_ok_version IS NOT NULL OR messages_stopped_at IS NOT NULL)
        OR EXISTS (SELECT FROM schedule_exceptions WHERE kind = 'BLOCK_HOURS')
        THEN RAISE EXCEPTION 'Preserve Stage 2 data and settings; use a forward fix.';
        END IF;
    END $$;

DROP INDEX uq_booking_demo_customer;

CREATE UNIQUE INDEX uq_booking_demo_customer ON bookings (merchant_id, customer_id)
        WHERE is_demo AND booking_status <> 'CANCELLED';

DROP INDEX ix_bookings_series_id;

ALTER TABLE bookings DROP CONSTRAINT fk_bookings_person_tenant,
        DROP CONSTRAINT fk_bookings_plan_tenant, DROP CONSTRAINT uq_bookings_request;

DROP TABLE import_runs;

DROP TABLE client_messages;

DROP TABLE next_visits;

DROP TABLE money_entries;

DROP TABLE plan_links;

DROP TABLE plan_uses;

DROP TABLE class_marks;

DROP TABLE booking_guests;

DROP TABLE plan_dues;

DROP TABLE plan_batches;

DROP TABLE client_plan_services;

DROP TABLE client_plans;

DROP TABLE plan_offer_services;

DROP TABLE plan_offers;

DROP TABLE people;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_business_vertical,
        ADD CONSTRAINT ck_merchants_merchant_business_vertical
            CHECK (business_vertical IS NULL OR business_vertical IN ('SALON','BRIDAL_STUDIO','NAIL_STUDIO','YOGA_DANCE','BEAUTY_CLINIC','HEALTH_WELLNESS'));

ALTER TABLE schedule_exceptions DROP CONSTRAINT ck_schedule_exceptions_exception_kind,
        ADD CONSTRAINT ck_schedule_exceptions_exception_kind CHECK (kind IN ('CANCEL_SESSION','CHANGE_SESSION','EXTRA_SESSION','BLOCK_DAY','STAFF_OFF'));

ALTER TABLE bookings DROP COLUMN person_id;

ALTER TABLE bookings DROP COLUMN seats;

ALTER TABLE bookings DROP COLUMN source;

ALTER TABLE bookings DROP COLUMN request_id;

ALTER TABLE bookings DROP COLUMN series_id;

ALTER TABLE bookings DROP COLUMN client_plan_id;

ALTER TABLE bookings DROP COLUMN original_total;

ALTER TABLE customers DROP COLUMN messages_ok_at;

ALTER TABLE customers DROP COLUMN messages_ok_version;

ALTER TABLE customers DROP COLUMN messages_stopped_at;

ALTER TABLE services DROP COLUMN repeat_after_days;

ALTER TABLE services DROP COLUMN before_visit_note;

ALTER TABLE auth_sessions DROP COLUMN settings_unlocked_until;

ALTER TABLE merchants DROP COLUMN settings_pin_hash;

ALTER TABLE merchants DROP COLUMN settings_pin_failures;

ALTER TABLE merchants DROP COLUMN settings_pin_locked_until;

ALTER TABLE merchants DROP COLUMN station_limit;

ALTER TABLE merchants DROP COLUMN public_booking_limit;

ALTER TABLE merchants DROP COLUMN morning_message_hour;

ALTER TABLE merchants DROP COLUMN monthly_report_email;

ALTER TABLE merchants DROP COLUMN review_url;

ALTER TABLE merchants DROP COLUMN setup_marks;

ALTER TABLE merchants DROP COLUMN setup_hidden_at;

UPDATE alembic_version SET version_num='10ac00000007' WHERE alembic_version.version_num = '10ac00000008';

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
