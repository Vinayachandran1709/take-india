"""Non-connecting checks only; the actual migration is always owner-run."""

import pytest

from scripts import apply_whatsapp_staging as migration


def baseline():
    return {
        "alembic_version_rows": [migration.BASE], "booking_composite_unique": True,
        "meta_webhook_schema_expected": True, "bookings_whatsapp_consent_at": False,
        "tables": {"meta_webhook_events": True, **dict.fromkeys(migration.NEW_TABLES, False)},
    }


@pytest.mark.parametrize("field,value", [
    ("alembic_version_rows", [migration.HEAD]),
    ("alembic_version_rows", [migration.BASE, migration.HEAD]),
    ("alembic_version_rows", ["unknown"]),
    ("booking_composite_unique", False), ("bookings_whatsapp_consent_at", True),
])
def test_unknown_or_unexpected_schema_refused(field, value):
    report = baseline()
    assert migration.baseline_is_expected(report)
    report[field] = value
    assert not migration.baseline_is_expected(report)


def test_existing_whatsapp_object_refused():
    report = baseline()
    report["tables"]["message_log"] = True
    assert not migration.baseline_is_expected(report)


async def test_wrong_target_stops_before_any_database_or_migration(monkeypatch):
    async def forbidden():
        pytest.fail("No database check is permitted for an unverified target")

    for name in migration.EXPECTED:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(migration, "inspect", forbidden)
    assert await migration.apply_reviewed() == 1


async def test_wrong_revision_stops_before_migration(monkeypatch):
    async def unexpected():
        return {"alembic_version_rows": ["unknown"]}

    def forbidden(*args, **kwargs):
        pytest.fail("No migration command may run on an unexpected schema")

    for name, value in migration.EXPECTED.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setattr(migration, "inspect", unexpected)
    monkeypatch.setattr(migration.subprocess, "run", forbidden)
    assert await migration.apply_reviewed() == 1
