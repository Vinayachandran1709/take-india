"""Captured Cloudflare calls and transactional replay guards; no real provider/DB."""

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import BackgroundTasks, Response
from pydantic import SecretStr
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.api.v1 import confirmed_bookings
from app.core.exceptions import AppError
from app.models import Booking
from app.schemas.api import BookingInitiateRequest
from app.services import turnstile

NOW = datetime(2030, 1, 1, tzinfo=UTC)


def verifier(monkeypatch, result, status=200):
    token = secrets.token_urlsafe(24)
    key = secrets.token_urlsafe(24)
    captured = []
    def handle(request):
        assert str(request.url) == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
        data = json.loads(request.content)
        assert data == {"secret": key, "response": token, "remoteip": "127.0.0.1"}
        captured.append(True)
        return httpx.Response(status, json=result)
    client = httpx.AsyncClient
    monkeypatch.setattr(turnstile.httpx, "AsyncClient", lambda **kwargs: client(
        transport=httpx.MockTransport(handle), **kwargs))
    monkeypatch.setattr(turnstile, "get_settings", lambda: SimpleNamespace(
        turnstile_secret_key=SecretStr(key), public_storefront_url="https://typein.co"))
    return SecretStr(token), captured


def valid(**changes):
    return {"success": True, "hostname": "typein.co", "action": "booking",
            "challenge_ts": NOW.isoformat(), **changes}


async def test_success_returns_only_digest_without_token_in_logs(monkeypatch, caplog):
    token, calls = verifier(monkeypatch, valid())
    result = await turnstile.validate_token(token, "127.0.0.1", NOW)
    assert result == hashlib.sha256(token.get_secret_value().encode()).hexdigest()
    assert calls == [True]
    assert token.get_secret_value() not in caplog.text


@pytest.mark.parametrize("changes", [
    {"success": False, "error-codes": ["timeout-or-duplicate"]}, {"success": "true"},
    {"hostname": "untrusted.example"}, {"action": "login"}, {"challenge_ts": "invalid"},
    {"challenge_ts": (NOW - timedelta(seconds=300)).isoformat()},
    {"challenge_ts": (NOW + timedelta(seconds=31)).isoformat()},
])
async def test_invalid_expired_reused_wrong_host_or_action_fail_closed(monkeypatch, changes):
    token, calls = verifier(monkeypatch, valid(**changes))
    with pytest.raises(AppError) as result:
        await turnstile.validate_token(token, "127.0.0.1", NOW)
    assert result.value.status_code == 400 and calls == [True]


async def test_missing_key_or_token_fails_without_network(monkeypatch):
    monkeypatch.setattr(turnstile, "get_settings", lambda: SimpleNamespace(
        turnstile_secret_key=None))
    with pytest.raises(AppError) as result:
        await turnstile.validate_token(None, "127.0.0.1", NOW)
    assert result.value.status_code == 503
    _, calls = verifier(monkeypatch, valid())
    with pytest.raises(AppError) as result:
        await turnstile.validate_token(None, "127.0.0.1", NOW)
    assert result.value.status_code == 400 and not calls


@pytest.mark.parametrize("status,body", [(503, valid()), (200, []), (200, None)])
async def test_provider_unavailable_or_malformed_is_safe(monkeypatch, status, body):
    token, _ = verifier(monkeypatch, body, status)
    with pytest.raises(AppError) as result:
        await turnstile.validate_token(token, "127.0.0.1", NOW)
    assert result.value.status_code == 503


async def test_replay_guard_locks_hash_before_lookup_and_rejects_before_booking(monkeypatch):
    calls = []
    class Database:
        def begin(self):
            return self
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            calls.append("rollback")
        async def execute(self, query):
            assert "pg_advisory_xact_lock" in str(query)
            calls.append("lock")
        async def scalar(self, query):
            if "client_plans.request_id" in str(query):
                assert next(iter(query.compile().params.values())).hex == "a" * 32
                calls.append("plan")
                return None
            assert "bookings.captcha_token_hash" in str(query)
            calls.append("booking")
            return uuid4()
    payload = BookingInitiateRequest(service_id=uuid4(), customer_name="Synthetic Customer",
        customer_phone="9000000002", booking_date="2030-01-02", start_time="10:00")
    with pytest.raises(AppError) as result:
        await confirmed_bookings.create_confirmed_booking(payload, "a" * 64, Database(),
            lambda: NOW, Response(), BackgroundTasks(), None)
    assert result.value.code == "VERIFICATION_REQUIRED"
    assert calls == ["lock", "booking", "plan", "rollback"]
    ddl = str(CreateTable(Booking.__table__).compile(dialect=postgresql.dialect()))
    assert "UNIQUE (captcha_token_hash)" in ddl


def test_request_token_is_masked_and_bounded():
    value = secrets.token_urlsafe(32)
    request = BookingInitiateRequest(service_id=uuid4(), customer_name="Synthetic Customer",
        customer_phone="9000000002", booking_date="2030-01-02", turnstile_token=value)
    assert value not in repr(request)
    with pytest.raises(ValueError):
        BookingInitiateRequest(**{**request.model_dump(), "turnstile_token": "x" * 2049})
