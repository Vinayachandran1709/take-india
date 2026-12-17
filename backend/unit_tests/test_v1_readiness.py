from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

import app.v1_main as v1_main


class WorkingEngine:
    versions = [v1_main.EXPECTED_SCHEMA_REVISION]
    present = ("auth_sessions", "message_log", "whatsapp_webhook_events", "meta_webhook_events")
    @asynccontextmanager
    async def connect(self):
        yield self

    async def execute(self, statement):
        if "version_num" in str(statement):
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: self.versions))
        return SimpleNamespace(one=lambda: self.present)


class BrokenEngine:
    @asynccontextmanager
    async def connect(self):
        raise OSError("private database detail")
        yield  # pragma: no cover


async def test_readiness_checks_database(monkeypatch):
    monkeypatch.setattr(v1_main, "engine", WorkingEngine())
    async with AsyncClient(
        transport=ASGITransport(app=v1_main.app), base_url="http://test"
    ) as client:
        response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "schema": v1_main.EXPECTED_SCHEMA_REVISION}


async def test_readiness_fails_closed_without_database_detail(monkeypatch):
    monkeypatch.setattr(v1_main, "engine", BrokenEngine())
    async with AsyncClient(
        transport=ASGITransport(app=v1_main.app), base_url="http://test"
    ) as client:
        response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert "private database detail" not in response.text


@pytest.mark.parametrize("versions,present", [([], (True,) * 4),
    (["a81d7e4c902b"], (True,) * 4), ([v1_main.EXPECTED_SCHEMA_REVISION, "other"], (True,) * 4),
    ([v1_main.EXPECTED_SCHEMA_REVISION], (True, True, False, True))])
async def test_wrong_multiple_missing_revision_or_inbox_is_not_ready(
    monkeypatch, versions, present,
):
    engine = WorkingEngine()
    engine.versions, engine.present = versions, present
    monkeypatch.setattr(v1_main, "engine", engine)
    async with AsyncClient(
        transport=ASGITransport(app=v1_main.app), base_url="http://test",
    ) as client:
        response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
