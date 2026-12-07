"""Read only Alembic and WhatsApp schema metadata from the selected Railway service.

No application module or environment file is loaded. Never print a connection URL.
"""

import asyncio
import json
import os
import ssl
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg

EXPECTED = {
    "RAILWAY_PROJECT_ID": "4c4826a8-0f8d-4ca3-8414-9f0cec36fed7",
    "RAILWAY_ENVIRONMENT_ID": "f995342c-d25e-4167-b926-18a59712c17e",
    "RAILWAY_SERVICE_ID": "04aa0697-24aa-4a9f-a6f2-16aff7916a42",
}


def checked_dsn() -> str:
    for name, expected in EXPECTED.items():
        actual = os.environ.get(name)
        if actual and actual != expected:
            raise ValueError("Railway service identity mismatch")

    raw = os.environ.get("DIRECT_DATABASE_URL", "")
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}
        or not host.endswith(".neon.tech")
        or not parsed.username
        or not parsed.password
        or not parsed.path.lstrip("/")
        or parsed.fragment
    ):
        raise ValueError("Expected Neon direct database target is unavailable")
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.pop("sslmode", None)
    query.pop("channel_binding", None)
    return urlunsplit(("postgresql", parsed.netloc, parsed.path, urlencode(query), ""))


async def exists(connection: asyncpg.Connection, name: str) -> bool:
    return bool(await connection.fetchval("SELECT to_regclass($1) IS NOT NULL", f"public.{name}"))


async def inspect() -> dict[str, object]:
    connection = await asyncpg.connect(
        dsn=checked_dsn(), ssl=ssl.create_default_context(), timeout=10, command_timeout=10
    )
    try:
        async with connection.transaction(isolation="repeatable_read", readonly=True):
            version_table = await exists(connection, "alembic_version")
            revisions = (
                [row["version_num"] for row in await connection.fetch(
                    "SELECT version_num FROM public.alembic_version ORDER BY version_num"
                )]
                if version_table
                else []
            )
            tables = {}
            for name in (
                "meta_webhook_events", "message_log",
                "whatsapp_webhook_events", "meta_inbound_messages",
            ):
                tables[name] = await exists(connection, name)
            consent_column = bool(await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'bookings' "
                "AND column_name = 'whatsapp_consent_at')"
            ))
            meta_columns = {
                row["column_name"]
                for row in await connection.fetch(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'meta_webhook_events'"
                )
            }
            booking_unique = bool(await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint "
                "WHERE conrelid = to_regclass('public.bookings') "
                "AND conname = 'uq_booking_id_merchant')"
            ))
            message_index = bool(await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_indexes "
                "WHERE schemaname = 'public' AND tablename = 'message_log' "
                "AND indexname = 'ix_message_log_merchant_id')"
            ))
            message_fk = bool(await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint "
                "WHERE conrelid = to_regclass('public.message_log') "
                "AND conname = 'fk_message_log_booking_tenant')"
            ))
            return {
                "alembic_version_table": version_table,
                "alembic_version_rows": revisions,
                "tables": tables,
                "meta_webhook_schema_expected": {
                    "body_sha256", "object_type", "processing_status", "received_at"
                } <= meta_columns,
                "bookings_whatsapp_consent_at": consent_column,
                "booking_composite_unique": booking_unique,
                "message_log_merchant_index": message_index,
                "message_log_booking_merchant_fk": message_fk,
            }
    finally:
        await connection.close()


if __name__ == "__main__":
    try:
        report = asyncio.run(inspect())
    except Exception:
        print("STAGING_REVISION_CHECK=FAILED (details withheld)")
        raise SystemExit(1) from None
    print("STAGING_REVISION_REPORT=" + json.dumps(report, sort_keys=True, separators=(",", ":")))
    raise SystemExit(0)
