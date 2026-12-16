BEGIN;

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

COMMIT;
