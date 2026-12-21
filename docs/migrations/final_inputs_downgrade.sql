BEGIN;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000006') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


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

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000005') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
