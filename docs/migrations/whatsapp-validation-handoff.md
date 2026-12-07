# WhatsApp migration validation handoff

Prepared locally from `v1-integration` at `fee3780` plus the preparation
commit. No database connection, migration, deployment, push, or message was
made while preparing these instructions.

## Static findings

- Alembic has one local head: `c82a6d91e5f0`, parent `a81d7e4c902b`.
- `d71e2a9014bc` creates `uq_booking_id_merchant` on
  `bookings(id, merchant_id)`. This is the composite uniqueness required by
  `fk_message_log_booking_tenant`.
- `whatsapp_consent_at` is added as nullable with no default. Existing
  bookings therefore remain without opt-in; the rehearsal checks this with a
  synthetic booking inserted before the new revision.
- The earlier `e913f6b2a004` revision owns `meta_webhook_events`.
  The new revision creates `whatsapp_webhook_events` separately. Its downgrade
  removes only the new WhatsApp tables, index, and consent column.
- The [single-revision SQL preview](c82a6d91e5f0_whatsapp_preview.sql)
  starts at `a81d7e4c902b`. It creates no existing Meta table and contains
  no data deletion. The current staging database revision is **unverified**.

## Disposable local PostgreSQL rehearsal

**Prerequisites:** Docker Desktop with its daemon running and a locally
available `postgres:16` image. The Docker CLI, `psql`, `pg_ctl`, and
`initdb` were not found on this computer when this handoff was prepared.
The existing Python environment at
`C:\Github_folder\take-india\backend\.venv\Scripts\python.exe` is available.
Install Docker Desktop first, then obtain the image once:

```bat
docker pull postgres:16
```

From Windows Command Prompt, run:

```bat
cd /d "C:\Github folder\take-india-v1-integration"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "backend\scripts\rehearse_whatsapp_migration.ps1"
```

The script refuses a missing Docker image, creates a random-name PostgreSQL
container with no volume, and binds its random port to `127.0.0.1` only.
It refuses URLs outside that fresh local database and checks that the
`public` schema is empty. It clears inherited database and outbound-service
settings, directs Alembic away from all `.env` files, and uses local generated
dummy credentials without displaying them. It applies migrations through
`a81d7e4c902b`, inserts one synthetic merchant, service, customer, booking,
and Meta event, applies `c82a6d91e5f0`, checks the new schema and preserved
data, downgrades only that one revision, verifies the earlier schema/data,
then upgrades again. It removes only its own container, including on failure.
It does not run the database-backed fixture suite or send anything.

Expected safe output comprises `REHEARSAL preflight: PASS`,
`REHEARSAL baseline migration: PASS`, `REHEARSAL seed: PASS`,
`REHEARSAL upgraded: PASS`, `REHEARSAL downgraded: PASS`,
`REHEARSAL reupgraded: PASS`, and a completion line. A failure prints its
step name without an exception or connection string. **Do not run this
downgrade against staging.**

## Separate read-only Railway staging check

The installed Railway CLI is version 5.52.0. Its help confirms that
`railway status` accepts explicit project and environment IDs with
`--json`, and `railway run` accepts explicit project, environment and
service IDs with `--no-local`. The wrapper validates project
`take-india` (`4c4826a8-0f8d-4ca3-8414-9f0cec36fed7`),
environment `staging` (`f995342c-d25e-4167-b926-18a59712c17e`),
and its `typein-v1-api` service instance
(`04aa0697-24aa-4a9f-a6f2-16aff7916a42`) before launching the probe.
It runs from the scripts directory without loading application configuration.
The probe takes the service's `DIRECT_DATABASE_URL` internally, requires a
Neon host and TLS, and uses a repeatable-read **read-only** transaction. It
selects only Alembic version rows and relevant schema metadata; it reads no
merchant or customer rows. Neither raw CLI output nor connection errors are
displayed.

If your CLI is not logged in, sign in privately in your own terminal. Do not
paste a token or database URL into chat. Then run this in Windows Command
Prompt:

```bat
cd /d "C:\Github folder\take-india-v1-integration"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "backend\scripts\check_staging_revision.ps1"
```

The small safe output to share is the `TARGET_OK` line and the single
`STAGING_REVISION_REPORT={...}` line. It reports **every** row of
`alembic_version` and booleans for the relevant tables, consent column,
composite uniqueness, index and foreign key. A failure prints only the step
and `details withheld`. This is inspection only; it never stamps, repairs,
or migrates staging.

## Interpret the staging report

- Exactly `["a81d7e4c902b"]`, with no new WhatsApp objects: the existing
  single-revision SQL preview covers the expected next migration.
- An earlier single revision requires review of every intervening migration.
  From `b7e3f29c41aa` to `a81d7e4c902b`, these are
  `d4c2e6a91b70` (billing grace), `e913f6b2a004` (Meta inbox),
  `f6a2c1e9d803` (booking cap index), and `a81d7e4c902b`
  (trial reminder deliveries). Start the list after the revision actually
  reported. If the database is before `b7e3f29c41aa`, review the earlier
  revisions shown by local `alembic history` as well. The single-revision
  preview does not cover these intervening steps.
- Multiple version rows, an unknown revision, or any pre-existing WhatsApp
  table/consent column before `c82a6d91e5f0` requires investigation before
  any migration.
- If `c82a6d91e5f0` is already reported, stop and reconcile that result
  with deployment history; this handoff does not presume it was applied.

Paste back only the safe report line and rehearsal PASS/FAILED lines. Keep the
manual-booking notification gap in [the local integration review](../whatsapp-integration-local.md);
this validation step does not change notification behavior.
