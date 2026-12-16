"""Owner-run, single-revision migration. Agents must never execute --apply.

The owner privately supplies Railway's environment through `railway run`.
Only safe result labels are printed, including on failure.
"""

import argparse
import asyncio
import os
import subprocess
import sys
from pathlib import Path

from scripts.staging_revision_probe import EXPECTED, inspect

BASE = "a81d7e4c902b"
HEAD = "c82a6d91e5f0"
NEW_TABLES = ("message_log", "whatsapp_webhook_events", "meta_inbound_messages")


def target_is_staging() -> bool:
    return (
        all(os.environ.get(name) == expected for name, expected in EXPECTED.items())
        and os.environ.get("ENVIRONMENT") == "staging"
    )


def baseline_is_expected(report: dict) -> bool:
    tables = report.get("tables", {})
    return (
        report.get("alembic_version_rows") == [BASE]
        and report.get("booking_composite_unique") is True
        and report.get("meta_webhook_schema_expected") is True
        and tables.get("meta_webhook_events") is True
        and all(tables.get(name) is False for name in NEW_TABLES)
        and report.get("bookings_whatsapp_consent_at") is False
    )


def upgraded_is_expected(report: dict) -> bool:
    tables = report.get("tables", {})
    return (
        report.get("alembic_version_rows") == [HEAD]
        and report.get("booking_composite_unique") is True
        and report.get("meta_webhook_schema_expected") is True
        and tables.get("meta_webhook_events") is True
        and all(tables.get(name) is True for name in NEW_TABLES)
        and report.get("bookings_whatsapp_consent_at") is True
        and report.get("message_log_merchant_index") is True
        and report.get("message_log_booking_merchant_fk") is True
    )


async def apply_reviewed() -> int:
    if not target_is_staging():
        print("STAGING_MIGRATION=REFUSED target identity/environment")
        return 1
    if not baseline_is_expected(await inspect()):
        print("STAGING_MIGRATION=REFUSED unexpected revision/schema; review required")
        return 1
    backend = Path(__file__).resolve().parents[1]
    disabled_env = backend / "scripts" / "__NO_ENV_FILE_FOR_OWNER_MIGRATION__"
    if disabled_env.exists():
        print("STAGING_MIGRATION=REFUSED environment-file guard")
        return 1
    os.environ["TAKE_INDIA_ENV_FILE"] = str(disabled_env)
    os.environ["ALLOW_TEST_DATABASE_RESET"] = "false"
    # The owner-run process receives private Railway variables; never expose them
    # as command arguments, application logs or credential-bearing exceptions.
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", HEAD],
        cwd=backend, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    if result.returncode:
        print("STAGING_MIGRATION=FAILED; no automatic retry or downgrade")
        return 1
    if not upgraded_is_expected(await inspect()):
        print("STAGING_MIGRATION=UNVERIFIED; inspect state before retrying")
        return 1
    print(f"STAGING_MIGRATION=PASS revision={HEAD}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Owner explicitly runs the migration")
    parser.add_argument("--sql-reviewed", action="store_true")
    parser.add_argument("--rehearsal-passed", action="store_true")
    parser.add_argument("--staging-mapping-confirmed", action="store_true")
    args = parser.parse_args()
    if not all((args.apply, args.sql_reviewed, args.rehearsal_passed,
                args.staging_mapping_confirmed)):
        print("STAGING_MIGRATION=REFUSED owner review/rehearsal/mapping required")
        return 1
    try:
        return asyncio.run(apply_reviewed())
    except Exception:
        print("STAGING_MIGRATION=FAILED details withheld; inspect state before retrying")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
