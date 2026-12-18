"""Pure guards only. Never apply or connect to rehearse a migration."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from scripts import apply_mvp_staging as migration
from scripts.staging_revision_probe import EXPECTED
from unit_tests.test_owner_migration_guard import baseline as old_baseline


def snapshot(upgraded=False):
    report = old_baseline()
    report.update(alembic_version_rows=[migration.HEAD if upgraded else migration.BASE],
        bookings_whatsapp_consent_at=True, message_log_merchant_index=True,
        message_log_booking_merchant_fk=True, captcha_unique=upgraded)
    report["tables"].update(
        message_log=True, whatsapp_webhook_events=True, meta_inbound_messages=True,
    )
    objects = {name: upgraded for name in migration.TABLES}
    objects.update({f"{table}.{name}": upgraded for table, names in migration.COLUMNS.items()
                    for name in names})
    report["feature_objects"] = objects
    return report


def test_known_baseline_and_final_feature_schemas_are_distinct():
    assert migration.schema_matches(snapshot())
    assert migration.schema_matches(snapshot(True), upgraded=True)
    for versions in ([], ["a81d7e4c902b"], [migration.BASE, migration.HEAD], ["unknown"]):
        report = snapshot()
        report["alembic_version_rows"] = versions
        assert not migration.schema_matches(report)
    changed = snapshot()
    changed["feature_objects"]["auth_sessions"] = True
    assert not migration.schema_matches(changed)


def test_reviewed_sql_hash_matches_owned_file():
    path = migration.BACKEND.parent / "docs/migrations/mvp_from_integrated_whatsapp.sql"
    assert hashlib.sha256(path.read_bytes()).hexdigest().upper() == migration.SQL_SHA256


async def test_wrong_target_or_missing_owner_gates_never_reach_database(monkeypatch):
    async def forbidden():
        pytest.fail("Database access before target/owner gates")
    monkeypatch.setattr(migration, "metadata", forbidden)
    monkeypatch.setattr(migration, "target_is_staging", lambda: False)
    args = SimpleNamespace(apply=True, sql_reviewed=True, feature_rehearsal_passed=True,
                           staging_mapping_confirmed=True)
    assert await migration.apply_reviewed(args) == 1


async def test_unexpected_revision_never_invokes_migration(monkeypatch):
    from scripts import staging_revision_probe
    for name, value in EXPECTED.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setattr(migration, "artifacts_match", lambda *_: True)
    monkeypatch.setattr(migration, "full_local_passed", lambda *_: True)
    monkeypatch.setattr(migration, "checked_dsn", lambda: "postgresql://synthetic.neon.tech/local")
    async def unexpected():
        return {"alembic_version_rows": ["unknown"]}
    monkeypatch.setattr(migration, "metadata", unexpected)
    monkeypatch.setattr(staging_revision_probe, "inspect", unexpected)
    def forbidden(*_, **__):
        pytest.fail("No migration on unexpected revision")
    monkeypatch.setattr(migration.subprocess, "run", forbidden)
    args = SimpleNamespace(apply=True, sql_reviewed=True, feature_rehearsal_passed=True,
        staging_mapping_confirmed=True, reviewed_commit="synthetic",
        sql_sha256=migration.SQL_SHA256)
    assert await migration.apply_reviewed(args) == 1


def test_stale_partial_skipped_or_missing_full_results_cannot_release(monkeypatch, tmp_path):
    target = tmp_path / "report.json"
    acceptance = tmp_path / "acceptance.json"
    monkeypatch.setattr(migration, "FULL_REPORT", target)
    monkeypatch.setattr(migration, "ACCEPTANCE_REPORT", acceptance)
    assert not migration.full_local_passed("a" * 40)
    schema = migration.BACKEND.parent / "docs/migrations/mvp_disposable_full_schema.sql"
    report = {"mode": "real local API/PostgreSQL; external providers doubled", "status": "passed",
        "globalErrors": 0,
        "evidence": {"code_sha": "a" * 40, "schema_sha256": hashlib.sha256(
            schema.read_bytes()).hexdigest()},
        "results": [{"status": "passed", "expectedStatus": "passed", "attempt": 0}
                    for _ in range(38)]}
    target.write_text(json.dumps(report))
    assert not migration.full_local_passed("a" * 40)
    added = {**report, "results": [{"status": "passed", "expectedStatus": "passed", "attempt": 0}
                                 for _ in range(14)]}
    acceptance.write_text(json.dumps(added))
    assert migration.full_local_passed("a" * 40)
    original_added_rows = added["results"]
    added["results"] = original_added_rows[:12]
    acceptance.write_text(json.dumps(added))
    assert not migration.full_local_passed("a" * 40)
    added["results"] = original_added_rows
    acceptance.write_text(json.dumps(added))
    assert not migration.full_local_passed("b" * 40)
    for key, value in (("status", "skipped"), ("attempt", 1)):
        added["results"][0][key] = value
        acceptance.write_text(json.dumps(added))
        assert not migration.full_local_passed("a" * 40)
        added["results"][0] = {"status": "passed", "expectedStatus": "passed", "attempt": 0}
    added["evidence"] = {**report["evidence"], "code_sha": "b" * 40}
    acceptance.write_text(json.dumps(added))
    assert not migration.full_local_passed("a" * 40)
    added["evidence"] = report["evidence"]
    acceptance.write_text(json.dumps(added))
    report["results"][0]["status"] = "skipped"
    target.write_text(json.dumps(report))
    assert not migration.full_local_passed("a" * 40)
    report["results"] = []
    target.write_text(json.dumps(report))
    assert not migration.full_local_passed("a" * 40)


@pytest.mark.parametrize("target", ["baseline", "added"])
@pytest.mark.parametrize("fault", ["retry", "missing_attempt", "string_attempt", "boolean_attempt",
    "missing_code", "wrong_code", "missing_schema", "wrong_schema", "missing_status",
    "failed_status",
    "wrong_count", "missing_global_errors", "global_errors", "malformed_row", "malformed_evidence"])
def test_current_report_format_fails_closed(monkeypatch, tmp_path, target, fault):
    full, added = tmp_path / "full.json", tmp_path / "added.json"
    monkeypatch.setattr(migration, "FULL_REPORT", full)
    monkeypatch.setattr(migration, "ACCEPTANCE_REPORT", added)
    schema = migration.BACKEND.parent / "docs/migrations/mvp_disposable_full_schema.sql"
    def report(count):
        return {"mode": "real local API/PostgreSQL; external providers doubled", "status": "passed",
            "globalErrors": 0, "evidence": {"code_sha": "a" * 40,
                "schema_sha256": hashlib.sha256(schema.read_bytes()).hexdigest()},
            "results": [{"status": "passed", "expectedStatus": "passed", "attempt": 0}
                        for _ in range(count)]}
    baseline, extra = report(38), report(14)
    candidate = baseline if target == "baseline" else extra
    row = candidate["results"][0]
    if fault == "retry":
        row["attempt"] = 1
    elif fault == "missing_attempt":
        del row["attempt"]
    elif fault == "string_attempt":
        row["attempt"] = "0"
    elif fault == "boolean_attempt":
        row["attempt"] = False
    elif fault == "missing_code":
        del candidate["evidence"]["code_sha"]
    elif fault == "wrong_code":
        candidate["evidence"]["code_sha"] = "b" * 40
    elif fault == "missing_schema":
        del candidate["evidence"]["schema_sha256"]
    elif fault == "wrong_schema":
        candidate["evidence"]["schema_sha256"] = "b" * 64
    elif fault == "missing_status":
        del candidate["status"]
    elif fault == "failed_status":
        candidate["status"] = "failed"
    elif fault == "wrong_count":
        candidate["results"].pop()
    elif fault == "missing_global_errors":
        del candidate["globalErrors"]
    elif fault == "global_errors":
        candidate["globalErrors"] = 1
    elif fault == "malformed_row":
        candidate["results"][0] = None
    elif fault == "malformed_evidence":
        candidate["evidence"] = []
    full.write_text(json.dumps(baseline))
    added.write_text(json.dumps(extra))
    assert not migration.full_local_passed("a" * 40)
