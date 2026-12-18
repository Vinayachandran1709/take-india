"""OWNER-RUN ONLY: reviewed c82 -> MVP head. Agents never execute --apply.

No environment-file reads, provider settings, deployment, stamps or repair.
Private configuration comes from the owner's already configured process.
"""

import argparse
import asyncio
import hashlib
import json
import os
import ssl
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg

from scripts.apply_whatsapp_staging import target_is_staging, upgraded_is_expected
from scripts.staging_revision_probe import checked_dsn, inspect

BASE = "c82a6d91e5f0"
HEAD = "9e72b1a430c6"
SQL_SHA256 = "E880907615A2E1595A1DFC923B9E6B871FA41633EE75E2BC4F68DD46436E7C95"
TABLES = ("booking_management_links", "schedule_exceptions", "auth_sessions", "password_resets")
COLUMNS = {"merchants": ("change_cutoff_hours", "upi_id", "onboarding_status"),
           "bookings": ("advance_status", "is_demo", "captcha_token_hash"),
           "batch_schedules": ("one_off_date",)}
BACKEND = Path(__file__).resolve().parents[1]
FULL_REPORT = BACKEND.parent / "work/browser-full/results.json"
ACCEPTANCE_REPORT = BACKEND.parent / "work/browser-acceptance/results.json"


def full_local_passed(commit):
    try:
        full_sql = BACKEND.parent / "docs/migrations/mvp_disposable_full_schema.sql"
        schema_hash = hashlib.sha256(full_sql.read_bytes()).hexdigest()
        for path, count in ((FULL_REPORT, 38), (ACCEPTANCE_REPORT, 12)):
            report = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(report, dict):
                return False
            rows, evidence, mode = report.get("results"), report.get("evidence"), report.get("mode")
            if not (isinstance(rows, list) and isinstance(evidence, dict) and isinstance(mode, str)
                    and mode.startswith("real local API/PostgreSQL")
                    and report.get("status") == "passed" and type(report.get("globalErrors")) is int
                    and report["globalErrors"] == 0 and len(rows) == count
                    and all(isinstance(row, dict)
                            and row.get("status") == row.get("expectedStatus") == "passed"
                            and type(row.get("attempt")) is int and row["attempt"] == 0
                            for row in rows)
                    and evidence.get("code_sha") == commit
                    and evidence.get("schema_sha256") == schema_hash):
                return False
        return True
    except (OSError, ValueError, TypeError, KeyError):
        return False


def artifacts_match(commit, supplied_hash):
    sql = BACKEND.parent / "docs/migrations/mvp_from_integrated_whatsapp.sql"
    if supplied_hash.upper() != SQL_SHA256 or hashlib.sha256(sql.read_bytes()).hexdigest().upper(
    ) != SQL_SHA256:
        return False
    options = {"cwd": BACKEND.parent, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL,
               "text": True, "check": False}
    current = subprocess.run(["git", "rev-parse", "HEAD"], **options)
    dirty = subprocess.run(["git", "status", "--porcelain"], **options)
    return (current.returncode == dirty.returncode == 0 and not dirty.stdout.strip()
            and current.stdout.strip() == commit and len(commit) == 40)


async def metadata():
    report = await inspect()
    connection = await asyncpg.connect(dsn=checked_dsn(), ssl=ssl.create_default_context(),
                                      timeout=10, command_timeout=10)
    try:
        async with connection.transaction(readonly=True):
            objects = {name: bool(await connection.fetchval(
                "SELECT to_regclass($1) IS NOT NULL", f"public.{name}")) for name in TABLES}
            for table, names in COLUMNS.items():
                for name in names:
                    objects[f"{table}.{name}"] = bool(await connection.fetchval(
                        "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema='public' AND table_name=$1 AND column_name=$2)",
                        table, name))
            report["feature_objects"] = objects
            report["captcha_unique"] = bool(await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE "
                "conrelid=to_regclass('public.bookings') "
                "AND conname='uq_bookings_captcha_token_hash')"))
    finally:
        await connection.close()
    return report


def schema_matches(report, *, upgraded=False):
    old = dict(report)
    old["alembic_version_rows"] = [BASE]
    features = report.get("feature_objects", {})
    expected_objects = set(TABLES) | {f"{table}.{name}" for table, names in COLUMNS.items()
                                    for name in names}
    return (report.get("alembic_version_rows") == [HEAD if upgraded else BASE]
            and upgraded_is_expected(old) and set(features) == expected_objects
            and all(value is upgraded for value in features.values())
            and report.get("captcha_unique") is upgraded)


async def apply_reviewed(args):
    if not all((args.apply, args.sql_reviewed, args.feature_rehearsal_passed,
                args.staging_mapping_confirmed)) or not target_is_staging():
        print("MVP_STAGING_MIGRATION=REFUSED owner gates/target identity")
        return 1
    if not artifacts_match(args.reviewed_commit, args.sql_sha256):
        print("MVP_STAGING_MIGRATION=REFUSED reviewed commit/SQL identity or dirty tree")
        return 1
    if not full_local_passed(args.reviewed_commit):
        print("MVP_STAGING_MIGRATION=REFUSED current reviewed full-local results required")
        return 1
    if "-pooler" in (urlsplit(checked_dsn()).hostname or ""):
        print("MVP_STAGING_MIGRATION=REFUSED DIRECT_DATABASE_URL")
        return 1
    if not schema_matches(await metadata()):
        print("MVP_STAGING_MIGRATION=REFUSED unexpected revision/schema; reconcile first")
        return 1
    marker = BACKEND / "__NO_ENV_FILE_FOR_OWNER_MVP_MIGRATION__"
    if marker.exists():
        print("MVP_STAGING_MIGRATION=REFUSED environment-file marker")
        return 1
    environment = dict(os.environ)
    environment.update(TAKE_INDIA_ENV_FILE=str(marker), ALLOW_TEST_DATABASE_RESET="false")
    completed = subprocess.run([sys.executable, "-m", "alembic", "-c", "alembic.ini",
        "upgrade", HEAD], cwd=BACKEND, env=environment, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, check=False)
    if completed.returncode:
        print("MVP_STAGING_MIGRATION=FAILED; inspect before retry; no automatic downgrade")
        return 1
    if not schema_matches(await metadata(), upgraded=True):
        print("MVP_STAGING_MIGRATION=UNVERIFIED; inspect before retry")
        return 1
    print(f"MVP_STAGING_MIGRATION=PASS revision={HEAD}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--sql-reviewed", action="store_true")
    parser.add_argument("--feature-rehearsal-passed", action="store_true")
    parser.add_argument("--staging-mapping-confirmed", action="store_true")
    parser.add_argument("--reviewed-commit", default="")
    parser.add_argument("--sql-sha256", default="")
    try:
        return asyncio.run(apply_reviewed(parser.parse_args()))
    except Exception:
        print("MVP_STAGING_MIGRATION=FAILED details withheld; inspect before retry")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
