BEGIN;

-- typein Release 4, PRODUCTION database only: the way back to schema 10ac00000009.
-- It stops and changes nothing when any Release 4 data exists.

-- Give up after 10 seconds instead of making the app wait.
SET LOCAL lock_timeout = '10s';

DO $$ BEGIN
    IF EXISTS (SELECT FROM merchants WHERE slug = 'stage-one-test') THEN
        RAISE EXCEPTION 'Wrong database: this file is for production. Nothing was changed.';
    END IF;
END $$;

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000010') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;


-- Nobody can add Release 4 data between the check below and the end of this file.
LOCK TABLE merchants, bookings, customers, client_plans, services, customer_message_tasks,
    instagram_connections, instagram_logins, instagram_auto_dms, instagram_comments,
    whatsapp_connections, customer_messages IN ACCESS EXCLUSIVE MODE;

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

DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '10ac00000009') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;

COMMIT;
