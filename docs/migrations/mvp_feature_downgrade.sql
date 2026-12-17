BEGIN;

-- Running downgrade 9e72b1a430c6 -> 8c4a0e71d925

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM bookings WHERE captcha_token_hash IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: booking verification history exists';
      END IF;
    END $$;;

ALTER TABLE bookings DROP CONSTRAINT uq_bookings_captcha_token_hash;

ALTER TABLE bookings DROP COLUMN captcha_token_hash;

UPDATE alembic_version SET version_num='8c4a0e71d925' WHERE alembic_version.version_num = '9e72b1a430c6';

-- Running downgrade 8c4a0e71d925 -> d6f8a2c071bb

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM auth_sessions) OR EXISTS (SELECT 1 FROM password_resets)
         OR EXISTS (SELECT 1 FROM merchants WHERE auth_version <> 0
                    OR onboarding_status <> 'complete' OR onboarding_first_service_id IS NOT NULL
                    OR onboarding_service_hash IS NOT NULL
                    OR business_vertical IS NOT NULL OR city IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: owner session or setup history exists';
      END IF;
    END $$;;

DROP INDEX ix_password_resets_merchant_id;

DROP TABLE password_resets;

DROP INDEX ix_auth_sessions_previous_refresh_hash;

DROP INDEX ix_auth_sessions_merchant_id;

DROP TABLE auth_sessions;

ALTER TABLE merchants DROP CONSTRAINT fk_merchant_onboarding_service_tenant;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_business_vertical;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_onboarding_status;

ALTER TABLE merchants DROP CONSTRAINT ck_merchants_merchant_auth_version;

ALTER TABLE merchants DROP COLUMN city;

ALTER TABLE merchants DROP COLUMN business_vertical;

ALTER TABLE merchants DROP COLUMN onboarding_service_hash;

ALTER TABLE merchants DROP COLUMN onboarding_first_service_id;

ALTER TABLE merchants DROP COLUMN onboarding_status;

ALTER TABLE merchants DROP COLUMN auth_version;

UPDATE alembic_version SET version_num='d6f8a2c071bb' WHERE alembic_version.version_num = '8c4a0e71d925';

-- Running downgrade d6f8a2c071bb -> 7a41f0d62b33

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM schedule_exceptions)
         OR EXISTS (SELECT 1 FROM batch_schedules WHERE one_off_date IS NOT NULL
                    OR staff_member_id IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: one-off schedule or teacher history exists';
      END IF;
    END $$;;

DROP INDEX ix_exception_merchant_date_active;

DROP TABLE schedule_exceptions;

DROP INDEX uq_batch_one_off_identity;

DROP INDEX uq_batch_schedule_identity;

ALTER TABLE batch_schedules ADD CONSTRAINT uq_batch_schedule_identity UNIQUE (service_id, day_of_week, start_time);

ALTER TABLE batch_schedules DROP CONSTRAINT fk_batch_staff_tenant;

ALTER TABLE batch_schedules DROP COLUMN staff_member_id;

ALTER TABLE batch_schedules DROP COLUMN one_off_date;

UPDATE alembic_version SET version_num='7a41f0d62b33' WHERE alembic_version.version_num = 'd6f8a2c071bb';

-- Running downgrade 7a41f0d62b33 -> 03c7d9e21a60

DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM bookings WHERE is_demo) THEN
        RAISE EXCEPTION 'Downgrade refused: demo booking eligibility history exists';
      END IF;
    END $$;;

DROP INDEX uq_booking_demo_customer;

ALTER TABLE bookings DROP CONSTRAINT ck_bookings_booking_demo_free;

ALTER TABLE services DROP CONSTRAINT ck_services_service_demo_free;

ALTER TABLE bookings DROP COLUMN is_demo;

ALTER TABLE services DROP COLUMN is_free_demo;

UPDATE alembic_version SET version_num='03c7d9e21a60' WHERE alembic_version.version_num = '7a41f0d62b33';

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
