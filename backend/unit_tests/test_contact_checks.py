"""Synthetic verification flow tests. No provider or database access."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app.api.dependencies import get_clock
from app.api.v1 import whatsapp_webhooks
from app.core import auth_limits
from app.core.exceptions import AppError
from app.services import contact_checks
from app.services.session_service import token_hash
from unit_tests.test_owner_operations import NOW, Database, client_for, synthetic
from unit_tests.test_whatsapp_delivery import FakeWebhookDB


class CheckRows:
    def __init__(self, merchant, row):
        self.merchant = merchant
        self.row = row

    async def scalar(self, query):
        return self.row if "FROM contact_checks" in str(query) else self.merchant


def contact_fixture():
    merchant = SimpleNamespace(
        id=uuid4(), phone_number="+919000000003", owner_alert_phone=None,
        alert_phone_verified=None, email="owner@example.test", business_name="Studio",
    )
    check = SimpleNamespace(
        merchant_id=merchant.id, used_at=None, expires_at=NOW + timedelta(minutes=15),
        target=merchant.phone_number,
    )
    return merchant, check


@pytest.mark.parametrize(
    "case", ["valid", "wrong_sender", "expired", "reused", "mistyped", "changed"]
)
async def test_phone_confirms_only_matching_unused_current_check(case):
    merchant, check = contact_fixture()
    db = CheckRows(merchant, check)
    phone = "919000000003"
    if case == "wrong_sender":
        phone = "919000000004"
    elif case == "expired":
        check.expires_at = NOW
    elif case == "reused":
        check.used_at = NOW
    elif case == "mistyped":
        db.row = None
    elif case == "changed":
        merchant.owner_alert_phone = "+919000000004"
    result = await contact_checks.consume_phone(db, "SAMPLE", phone, NOW)
    assert contact_checks.phone_verified(merchant) is (case == "valid")
    assert result == (
        "Done. This number will now get booking alerts for Studio."
        if case == "valid" else contact_checks.INVALID_PHONE
    )
    if case == "valid":
        assert check.used_at == NOW
        merchant.owner_alert_phone = "+919000000005"
        assert not contact_checks.phone_verified(merchant)


async def test_email_single_use_and_exact_current_target():
    merchant, check = contact_fixture()
    check.target = merchant.email
    db = CheckRows(merchant, check)
    await contact_checks.consume_email(db, "synthetic", NOW)
    assert check.used_at == merchant.email_verified_at == NOW
    with pytest.raises(AppError, match="invalid or expired"):
        await contact_checks.consume_email(db, "synthetic", NOW)
    check.used_at = None
    merchant.email = "new@example.test"
    with pytest.raises(AppError, match="invalid or expired"):
        await contact_checks.consume_email(db, "synthetic", NOW)
    assert check.used_at is None


async def test_generated_phone_checks_retry_collisions_and_store_digest_only(monkeypatch):
    merchant, _ = contact_fixture()
    parameters = []
    codes = iter("AAAAAABBBBBB")
    monkeypatch.setattr(contact_checks.secrets, "choice", lambda _: next(codes))

    async def insert(query):
        parameters.append(query.compile().params)
        return None if len(parameters) == 1 else uuid4()

    async def invalidate(query):
        args = query.compile().params
        assert merchant.id in args.values()
        assert "PHONE" in args.values()
        assert NOW in args.values()
        assert "contact_checks.used_at IS NULL" in str(query)

    code, expiry = await contact_checks.create_phone_check(
        SimpleNamespace(scalar=insert, execute=invalidate), merchant, NOW
    )
    assert code == "BBBBBB" and expiry == NOW + timedelta(minutes=15)
    assert [row["token_hash"] for row in parameters] == [
        token_hash("phone:AAAAAA"), token_hash("phone:BBBBBB")
    ]
    assert all(code not in list(row.values()) for row in parameters)


async def test_public_verification_route_uses_origin_limit_and_commits(monkeypatch):
    merchant, booking = synthetic()
    db = Database(merchant, booking)
    seen = []

    async def consume(*args):
        seen.append(args)

    from app.api.v1 import auth_sessions

    monkeypatch.setattr(auth_sessions, "consume_email", consume)
    async with client_for(db) as client:
        assert get_clock in whatsapp_webhooks_router_app().dependency_overrides
        denied = await client.post("/api/v1/auth/verify-email", headers={"Origin": "https://wrong.invalid"},
                                   json={"token": "x" * 43})
        result = await client.post("/api/v1/auth/verify-email", json={"token": "x" * 43})
    assert denied.status_code == 403 and result.status_code == 200
    assert result.json() == {"message": "Email confirmed."}
    assert db.commits == len(seen) == 1


def whatsapp_webhooks_router_app():
    from app.v1_main import app

    return app


async def test_verify_webhook_replies_once_without_saving_body_or_phone(monkeypatch, caplog):
    from app.core.database import get_db

    db = FakeWebhookDB()
    config = SimpleNamespace(
        whatsapp_phone_number_id="sender", whatsapp_business_account_id="account",
        whatsapp_api_token=SecretStr("synthetic"), whatsapp_app_secret=SecretStr("synthetic"),
    )
    calls = []
    phone = "919000000006"
    code = "QWERTY"

    async def consume(session, received_code, received_phone, now):
        assert session is db and received_code == code and received_phone == phone
        return contact_checks.INVALID_PHONE

    async def reply(to, at, text):
        assert to == phone and text == contact_checks.INVALID_PHONE
        calls.append(True)

    async def no_redirect(*args):
        pytest.fail("Verification messages must not reserve a generic redirect")

    original_execute = db.execute

    async def execute(statement):
        assert code not in repr(statement.compile().params)
        assert phone not in repr(statement.compile().params)
        await original_execute(statement)
        return SimpleNamespace(scalar_one_or_none=uuid4)

    monkeypatch.setattr(db, "execute", execute)
    monkeypatch.setattr(whatsapp_webhooks, "consume_phone", consume)
    monkeypatch.setattr(whatsapp_webhooks, "reply_text", reply)
    monkeypatch.setattr(whatsapp_webhooks, "reserve", no_redirect)
    monkeypatch.setattr(whatsapp_webhooks, "get_settings", lambda: config)
    contents = {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": "sender"},
        "contacts": [{"wa_id": phone}],
        "messages": [{"id": "inbound-synthetic", "from": phone, "type": "text",
                      "timestamp": str(int(datetime.now(UTC).timestamp())),
                      "text": {"body": " VERIFY " + code.lower() + " "}}],
    }
    raw = json.dumps({"object": "whatsapp_business_account", "entry": [
        {"id": "account", "changes": [{"field": "messages", "value": contents}]}
    ]}).encode()
    signature = "sha256=" + hmac.new(b"synthetic", raw, hashlib.sha256).hexdigest()
    app = whatsapp_webhooks_router_app()
    app.dependency_overrides[get_db] = lambda: db
    try:
        from httpx import ASGITransport, AsyncClient

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for expected in ("ok", "duplicate"):
                response = await client.post("/api/v1/webhooks/whatsapp", content=raw,
                                             headers={"X-Hub-Signature-256": signature})
                assert response.json()["status"] == expected
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert calls == [True] and db.inbound_writes == 1
    assert code not in caplog.text and phone not in caplog.text


async def test_failed_verification_replies_are_limited_per_sender():
    merchant, _ = contact_fixture()
    awaitables = CheckRows(merchant, None)
    previous = auth_limits.limiter
    auth_limits.limiter = auth_limits.AuthRateLimiter()
    try:
        for _ in range(5):
            assert await contact_checks.consume_phone(awaitables, "WRONG1", "919000000007", NOW)
        assert await contact_checks.consume_phone(awaitables, "WRONG1", "919000000007", NOW) is None
    finally:
        auth_limits.limiter = previous


@pytest.mark.parametrize("order", [("account", "second"), ("second", "account")])
@pytest.mark.parametrize("body,answer", [("VERIFY QWERTY", "code"), ("Hello", "redirect")])
async def test_second_messaging_account_copy_never_hides_a_message(
    monkeypatch, caplog, order, body, answer
):
    """Meta sends one copy for each messaging account of the number, in any order."""
    from httpx import ASGITransport, AsyncClient

    from app.core.database import get_db

    db = FakeWebhookDB()
    seen, answers = set(), []
    phone = "919000000006"

    async def execute(statement):
        key = statement.compile().params["provider_message_id"]
        new = key not in seen
        seen.add(key)
        return SimpleNamespace(scalar_one_or_none=lambda: uuid4() if new else None)

    async def consume(*_):
        answers.append("code")

    async def reserve(*_):
        return True

    async def redirect(*_):
        answers.append("redirect")

    monkeypatch.setattr(db, "execute", execute)
    monkeypatch.setattr(whatsapp_webhooks, "consume_phone", consume)
    monkeypatch.setattr(whatsapp_webhooks, "reserve", reserve)
    monkeypatch.setattr(whatsapp_webhooks, "reply_once", redirect)
    monkeypatch.setattr(whatsapp_webhooks, "get_settings", lambda: SimpleNamespace(
        whatsapp_phone_number_id="sender", whatsapp_business_account_id="account",
        whatsapp_api_token=SecretStr("synthetic"), whatsapp_app_secret=SecretStr("synthetic"),
    ))
    value = {
        "messaging_product": "whatsapp", "metadata": {"phone_number_id": "sender"},
        "contacts": [{"wa_id": phone}],
        "messages": [{"id": "one-message", "from": phone, "type": "text",
                      "timestamp": str(int(datetime.now(UTC).timestamp())),
                      "text": {"body": body}}],
    }
    app = whatsapp_webhooks_router_app()
    app.dependency_overrides[get_db] = lambda: db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for account in order:
                raw = json.dumps({"object": "whatsapp_business_account", "entry": [
                    {"id": account, "changes": [{"field": "messages", "value": value}]}
                ]}).encode()
                signature = "sha256=" + hmac.new(b"synthetic", raw, hashlib.sha256).hexdigest()
                response = await client.post("/api/v1/webhooks/whatsapp", content=raw,
                                             headers={"X-Hub-Signature-256": signature})
                assert response.json() == {"status": "ok"}
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert answers == [answer]
    assert phone not in caplog.text
