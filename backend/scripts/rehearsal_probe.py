"""Inspect only the disposable local PostgreSQL rehearsal database.

This script deliberately does not import the application or load environment files.
"""

import asyncio
import os
import re
import sys
from urllib.parse import urlsplit

import asyncpg

MERCHANT_ID = "00000000-0000-4000-8000-000000000001"
SERVICE_ID = "00000000-0000-4000-8000-000000000002"
CUSTOMER_ID = "00000000-0000-4000-8000-000000000003"
BOOKING_ID = "00000000-0000-4000-8000-000000000004"
META_HASH = "a" * 64
BASE_REVISION = "a81d7e4c902b"
NEW_REVISION = "c82a6d91e5f0"
NEW_TABLES = ("message_log", "whatsapp_webhook_events", "meta_inbound_messages")
MESSAGE_CONSTRAINTS = {
    "fk_message_log_booking_tenant", "ck_message_log_ck_message_log_message_log_status",
    "ck_message_log_ck_message_log_message_log_attempts", "uq_message_log_provider_message_id",
}


def require(condition: bool) -> None:
    if not condition:
        raise RuntimeError("Rehearsal verification failed")


def local_url() -> tuple[str, str]:
    value = os.environ.get("TEST_DATABASE_URL", "")
    parsed = urlsplit(value)
    database = parsed.path.lstrip("/")
    if (
        parsed.scheme not in {"postgres", "postgresql"}
        or parsed.hostname != "127.0.0.1"
        or parsed.username != "typein_rehearsal"
        or not parsed.port
        or not re.fullmatch(r"typein_wa_rehearsal_[0-9a-f]{12}", database)
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Rehearsal target refused")
    return value, database


async def table_exists(connection: asyncpg.Connection, name: str) -> bool:
    return await connection.fetchval("SELECT to_regclass($1) IS NOT NULL", f"public.{name}")


async def revisions(connection: asyncpg.Connection) -> list[str]:
    if not await table_exists(connection, "alembic_version"):
        return []
    return [
        row["version_num"]
        for row in await connection.fetch(
            "SELECT version_num FROM public.alembic_version ORDER BY version_num"
        )
    ]


async def assert_base_data(connection: asyncpg.Connection) -> None:
    require(await connection.fetchval(
        "SELECT count(*) FROM public.bookings WHERE id = $1::uuid", BOOKING_ID
    ) == 1)
    require(await connection.fetchval(
        "SELECT count(*) FROM public.meta_webhook_events "
        "WHERE body_sha256 = $1 AND object_type = 'whatsapp_business_account' "
        "AND processing_status = 'received'",
        META_HASH,
    ) == 1)
    require(await connection.fetchval(
        "SELECT count(*) FROM pg_constraint WHERE conname = 'uq_booking_id_merchant' "
        "AND conrelid = 'public.bookings'::regclass"
    ) == 1)


async def inspect(connection: asyncpg.Connection, phase: str, database: str) -> None:
    require(await connection.fetchval("SELECT current_database()") == database)
    found = await revisions(connection)
    if phase == "preflight":
        require(found == [])
        require(await connection.fetchval("SELECT current_user") == "typein_rehearsal")
        require(await connection.fetchval(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ) == 0)
        return

    await assert_base_data(connection)
    consent_column = await connection.fetchrow(
        "SELECT data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'bookings' "
        "AND column_name = 'whatsapp_consent_at'"
    )
    if phase == "downgraded":
        require(found == [BASE_REVISION])
        require(consent_column is None)
        for name in NEW_TABLES:
            require(not await table_exists(connection, name))
        return

    require(phase in {"upgraded", "reupgraded"})
    require(found == [NEW_REVISION])
    require(consent_column is not None)
    require(dict(consent_column) == {
        "data_type": "timestamp with time zone",
        "is_nullable": "YES",
    })
    for name in NEW_TABLES:
        require(await table_exists(connection, name))
    require(await connection.fetchval(
        "SELECT whatsapp_consent_at FROM public.bookings WHERE id = $1::uuid", BOOKING_ID
    ) is None)
    columns = {
        row["column_name"]
        for row in await connection.fetch(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'message_log'"
        )
    }
    require({
        "id", "merchant_id", "booking_id", "recipient", "template_name", "status",
        "attempts", "provider_message_id", "error_code", "created_at", "updated_at",
    } <= columns)
    require(await connection.fetchval(
        "SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' "
        "AND tablename = 'message_log' AND indexname = 'ix_message_log_merchant_id'"
    ) == 1)
    constraints = {
        row["conname"]: row["definition"]
        for row in await connection.fetch(
            "SELECT conname, pg_get_constraintdef(oid) AS definition FROM pg_constraint "
            "WHERE conrelid = 'public.message_log'::regclass"
        )
    }
    require(MESSAGE_CONSTRAINTS <= constraints.keys())
    foreign_key = re.sub(r"\s+", "", constraints["fk_message_log_booking_tenant"].lower())
    require("foreignkey(booking_id,merchant_id)references" in foreign_key)
    require("bookings(id,merchant_id)" in foreign_key)
    require("ondeletecascade" in foreign_key)


async def seed(connection: asyncpg.Connection, database: str) -> None:
    require(await connection.fetchval("SELECT current_database()") == database)
    require(await revisions(connection) == [BASE_REVISION])
    await connection.execute(
        """INSERT INTO public.merchants
        (id, business_name, slug, business_type, owner_name, phone_number,
         email, password_hash, timezone, is_active, trial_ends_at)
        VALUES ($1::uuid, 'Synthetic Rehearsal Studio', 'wa-rehearsal-studio',
                'SALON', 'Synthetic Owner', '+910000000000',
                'rehearsal@example.invalid', 'not-a-real-password-hash',
                'Asia/Kolkata', true, CURRENT_TIMESTAMP + INTERVAL '30 days')""",
        MERCHANT_ID,
    )
    await connection.execute(
        """INSERT INTO public.services
        (id, merchant_id, title, category, booking_mode, price,
         advance_token_amount, duration_minutes, is_active)
        VALUES ($1::uuid, $2::uuid, 'Synthetic Service', 'Rehearsal',
                'APPOINTMENT', 100, 0, 30, true)""",
        SERVICE_ID, MERCHANT_ID,
    )
    await connection.execute(
        """INSERT INTO public.customers
        (id, merchant_id, full_name, phone_number, total_bookings_count)
        VALUES ($1::uuid, $2::uuid, 'Synthetic Customer', '+910000000001', 1)""",
        CUSTOMER_ID, MERCHANT_ID,
    )
    await connection.execute(
        """INSERT INTO public.bookings
        (id, booking_reference, merchant_id, service_id, customer_id,
         booking_date, start_time, end_time, custom_field_responses,
         total_amount, amount_to_pay, payment_status, booking_status)
        VALUES ($1::uuid, 'WA-REHEARSAL-1', $2::uuid, $3::uuid, $4::uuid,
                DATE '2030-01-06', TIME '10:00', TIME '10:30', '{}'::jsonb,
                100, 0, 'PENDING', 'CONFIRMED')""",
        BOOKING_ID, MERCHANT_ID, SERVICE_ID, CUSTOMER_ID,
    )
    await connection.execute(
        """INSERT INTO public.meta_webhook_events
        (body_sha256, object_type, processing_status)
        VALUES ($1, 'whatsapp_business_account', 'received')""",
        META_HASH,
    )


async def main(phase: str) -> None:
    url, database = local_url()
    connection = await asyncpg.connect(dsn=url, timeout=8)
    try:
        async with connection.transaction(readonly=phase != "seed"):
            if phase == "seed":
                await seed(connection, database)
            else:
                await inspect(connection, phase, database)
    finally:
        await connection.close()


if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) == 2 else ""
    if phase not in {"preflight", "seed", "upgraded", "downgraded", "reupgraded"}:
        print("REHEARSAL: invalid phase")
        raise SystemExit(2)
    try:
        asyncio.run(main(phase))
    except Exception:
        print(f"REHEARSAL {phase}: FAILED (details withheld)")
        raise SystemExit(1) from None
    print(f"REHEARSAL {phase}: PASS")
