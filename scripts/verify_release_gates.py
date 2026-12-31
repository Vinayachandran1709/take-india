"""Offline gates. Never open a dotenv file, connect to a database or contact a provider."""

import argparse
import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BACK = ROOT / "backend"
APP = BACK / "app"


def guarded_sql(sql, base, head):
    """Executable offline review SQL: reject wrong heads atomically before any DDL."""
    sql = sql.replace("\r\n", "\n").strip()
    if not sql.startswith("BEGIN;") or not sql.endswith("COMMIT;"):
        raise ValueError("Expected one Alembic transaction")
    if any(value is not None and not re.fullmatch(r"[a-f0-9]{12}", value) for value in (base, head)):
        raise ValueError("Expected fixed revision identifiers")
    def assertion(revision):
        return f"""DO $$ BEGIN
    IF (SELECT count(*) FROM alembic_version) <> 1
       OR NOT EXISTS (SELECT FROM alembic_version WHERE version_num = '{revision}') THEN
        RAISE EXCEPTION 'Unexpected migration version; stop and reconcile';
    END IF;
END $$;
"""
    if base is not None:
        sql = sql.replace("BEGIN;", "BEGIN;\n\n" + assertion(base), 1)
    return sql[:-len("COMMIT;")] + assertion(head) + "\nCOMMIT;\n"


def check(ok, label):
    if not ok:
        raise SystemExit("FAIL " + label)
    print("PASS", label)


def constants(path):
    tree = ast.parse(path.read_text("utf8"))
    return {
        item.targets[0].id: ast.literal_eval(item.value)
        for item in tree.body
        if isinstance(item, ast.Assign)
        and isinstance(item.targets[0], ast.Name)
        and item.targets[0].id
        in {
            "EXPECTED_SCHEMA_REVISION",
            "REQUIRED_SETTINGS",
            "revision",
            "down_revision",
        }
    }


def presence(area, settings):
    groups = {
        "api": {name.upper() for name in settings["REQUIRED_SETTINGS"]}
        | {
            "ENVIRONMENT",
            "PUBLIC_API_URL",
            "PUBLIC_STOREFRONT_URL",
            "PUBLIC_DASHBOARD_URL",
            "BILLING_TRIAL_DAYS",
            "CORS_ORIGINS",
        },
        "dashboard": {"VITE_API_URL"},
        "storefront": {
            "NEXT_PUBLIC_API_URL",
            "NEXT_PUBLIC_TURNSTILE_SITE_KEY",
            "NEXT_PUBLIC_WAITLIST_API_URL",
        },
    }
    keys = set(os.environ)
    for name, required in groups.items():
        if area and area != name:
            continue
        missing = sorted(required - keys)
        if missing:
            print("MISSING", name, *missing)
        if area:
            check(not missing, name + " required names only")
    if not area:
        print(
            "Deployment configuration remains unverified. Run --require-env per surface."
        )


def sources(settings):
    head = settings["EXPECTED_SCHEMA_REVISION"]
    guard = (ROOT / "e2e/local-target.cjs").read_text("utf8")
    check(f"const revision = '{head}'" in guard, "runtime and test head alignment")
    config = (APP / "core/config.py").read_text("utf8")
    actual = set(re.findall(r'whatsapp_\w+_template: str = "([^"]+)"', config))
    approved = {
        "booking_confirmation_v1",
        "reschedule_confirmation_v1",
        "booking_cancelled_v1",
        "booking_cancelled_by_business_v1",
        "owner_new_booking_v1",
        "owner_booking_changed_v1",
        "owner_new_booking_v2",
        "owner_booking_changed_v3",
        "owner_day_summary_v1",
        "owner_payment_check_v1",
        "owner_payment_reminder_v1",
    }
    check(actual == approved, "reviewed template defaults")
    check(
        "DEFAULT_BILLING_TRIAL_DAYS = 7" in config
        and "billing_plan_amount_paise: int = Field(default=199900," in config
        and "billing_grace_days: int = Field(default=3," in config,
        "trial, INR price and grace",
    )
    issues = []
    for folder in [APP, ROOT / "storefront/src", ROOT / "dashboard/src", ROOT / "docs"]:
        for path in folder.rglob("*"):
            if (
                path.suffix not in {".md", ".py", ".tsx", ".ts", ".jsx"}
                or not path.is_file()
            ):
                continue
            for number, line in enumerate(path.read_text("utf8").splitlines(), 1):
                # An old trial length. The Instagram comment log is really kept this long.
                stale = re.search(r"\b30[ -]days?\b(?! refresh)", line, re.IGNORECASE) and not (
                    re.search(r"\bcomments?\b", line, re.IGNORECASE)
                )
                upload = re.search(r"\bfile upload\b", line, re.IGNORECASE)
                label = re.search(
                    r"(?:>|(?:label|title|placeholder)=['\"])\s*(?:[A-Z]+_[A-Z_]+|Batch)\s*(?:<|['\"])",
                    line,
                )
                if stale or (
                    path.suffix in {".tsx", ".ts", ".jsx"} and (upload or label)
                ):
                    issues.append(f"{path.relative_to(ROOT)}:{number}")
    check(not issues, "customer copy scan " + " ".join(issues[:10]))


def offline(head):
    with tempfile.TemporaryDirectory(prefix="typein-gate-") as tmp:
        env = {
            k: os.environ[k]
            for k in (
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "COMSPEC",
                "USERPROFILE",
                "LOCALAPPDATA",
                "PATHEXT",
                "SYSTEMDRIVE",
                "PROGRAMDATA",
                "PROGRAMFILES",
                "APPDATA",
            )
            if k in os.environ
        }
        env.update(
            TEMP=tmp,
            TMP=tmp,
            TMPDIR=tmp,
            TAKE_INDIA_ENV_FILE=str(Path(tmp) / "absent"),
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONPATH=str(ROOT / "work/python-deps"),
            CORS_ORIGINS="http://127.0.0.1:4173,http://test",
        )

        def run(*argv):
            result = subprocess.run(
                [sys.executable, "-m", *argv],
                check=False,
                cwd=BACK,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf8",
                timeout=240,
            )
            if result.returncode:
                for name in re.findall(
                    r"^(?:ERROR|FAILED) ([\w./\\:]+)", result.stdout, re.MULTILINE
                ):
                    print(name)
                raise SystemExit("FAIL " + argv[0] + " (output withheld)")
            return result.stdout

        check(
            run("alembic", "heads").strip() == f"{head} (head)", "single head " + head
        )
        for file, args in {
            "upgrade": ("upgrade", "9e72b1a430c6:head"),
            "downgrade": ("downgrade", "head:9e72b1a430c6"),
            "disposable_full_schema": ("upgrade", "head"),
        }.items():
            sql = run("alembic", *args, "--sql").rstrip()
            baseline = {"upgrade": "9e72b1a430c6", "downgrade": head,
                        "disposable_full_schema": None}[file]
            destination = "9e72b1a430c6" if file == "downgrade" else head
            sql = guarded_sql(sql, baseline, destination).rstrip()
            expected = ROOT / "docs/migrations" / f"pilot_{file}.sql"
            check(sql == expected.read_text("utf8").rstrip(), file + " SQL matches")
        # Released files are history: each is checked against its own fixed step.
        prior, stage_two = "10ac00000007", "10ac00000008"
        check(
            guarded_sql(run("alembic", "upgrade", f"{prior}:{stage_two}", "--sql"), prior, stage_two)
            == (ROOT / "docs/migrations/stage_2_upgrade.sql").read_text("utf8"),
            "Stage 2 one-step SQL matches",
        )
        from scripts.release_sql import CURRENT, RELEASES, release_sql, rollback_sql

        check(RELEASES[CURRENT][1] == head, "release SQL head alignment")
        for release, (before, after) in RELEASES.items():
            raw = run("alembic", "upgrade", f"{before}:{after}", "--sql")
            for place in ("staging", "production"):
                check(
                    release_sql(place, raw, release)
                    == (ROOT / f"docs/migrations/release_{release}_{place}.sql").read_text("utf8"),
                    f"Release {release} {place} SQL matches",
                )
        before, after = RELEASES[CURRENT]
        check(
            rollback_sql(run("alembic", "downgrade", f"{after}:{before}", "--sql"))
            == (ROOT / f"docs/migrations/release_{CURRENT}_production_rollback.sql").read_text("utf8"),
            f"Release {CURRENT} rollback SQL matches",
        )
        tests = (
            "release_dry_run",
            "v1_readiness",
            "pilot",
            "whatsapp_delivery",
            "subscription_billing",
            "trial_reminders",
            "email_service",
            "owner_sessions",
            "production_safety",
        )
        out = run(
            "pytest",
            "-p",
            "pytest_asyncio.plugin",
            "-p",
            "unit_tests.no_io_guard",
            "-p",
            "no:cacheprovider",
            "--disable-warnings",
            "-q",
            "--tb=no",
            *(f"unit_tests/test_{name}.py" for name in tests),
        )
        count = re.search(r"(\d+) passed", out)
        check(
            count and not re.search(r"\d+ (skipped|xfailed|xpassed)", out),
            f"dry runs ({count[1] if count else 0} checks)",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-env", choices=["api", "dashboard", "storefront"])
    args = parser.parse_args()
    settings = constants(APP / "core/runtime_readiness.py")
    presence(args.require_env, settings)
    if not args.require_env:
        sources(settings)
        offline(settings["EXPECTED_SCHEMA_REVISION"])
        print(
            "LOCAL ONLY. Provider, infrastructure, device and pilot gates remain open."
        )
