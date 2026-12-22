"""Mocked WhatsApp delivery and webhook tests; no live network or database."""

import hashlib
import hmac
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.api.v1 import whatsapp_webhooks
from app.core.database import get_db
from app.services import whatsapp_service
from app.v1_main import app


@pytest.mark.parametrize(
    ("template", "parameters"),
    [
        (
            "booking_confirmation_v1",
            ("Haircut", "Studio", "07 Dec 2026 10:00", "https://typein.co/manage/x"),
        ),
        (
            "reschedule_confirmation_v1",
            ("Haircut", "Studio", "08 Dec 2026 10:00", "https://typein.co/manage/x"),
        ),
        (
            "booking_cancelled_v1",
            ("Haircut", "Studio", "07 Dec 2026 10:00", "https://typein.co/studio"),
        ),
        (
            "booking_cancelled_by_business_v1",
            ("Studio", "Haircut", "07 Dec 2026 10:00", "https://typein.co/studio"),
        ),
        (
            "owner_new_booking_v1",
            ("Anita", "Haircut", "07 Dec 2026 10:00", "Pay at venue", "https://app.typein.co/"),
        ),
        ("owner_booking_changed_v1", ("Anita", "Haircut", "Cancelled", "https://app.typein.co/")),
    ],
)
async def test_all_template_senders_use_approved_parameter_order(monkeypatch, template, parameters):
    seen = {}

    def handle(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.mock"}]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        whatsapp_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handle), **kwargs),
    )
    settings = SimpleNamespace(
        whatsapp_phone_number_id="123",
        whatsapp_business_account_id="selected-template-account",
        whatsapp_api_token=SecretStr("dummy"),
        whatsapp_api_version="v25.0",
        whatsapp_booking_confirmation_template="booking_confirmation_v1",
        whatsapp_reschedule_confirmation_template="reschedule_confirmation_v1",
        whatsapp_booking_cancelled_template="booking_cancelled_v1",
        whatsapp_booking_cancelled_by_business_template="booking_cancelled_by_business_v1",
        whatsapp_owner_new_booking_template="owner_new_booking_v1",
        whatsapp_owner_booking_changed_template="owner_booking_changed_v1",
    )
    monkeypatch.setattr(whatsapp_service, "get_settings", lambda: settings)
    names = {
        "booking_confirmation_v1": whatsapp_service.send_booking_confirmation,
        "reschedule_confirmation_v1": whatsapp_service.send_reschedule_confirmation,
        "booking_cancelled_v1": whatsapp_service.send_booking_cancelled,
        "booking_cancelled_by_business_v1": whatsapp_service.send_booking_cancelled_by_business,
        "owner_new_booking_v1": whatsapp_service.send_owner_new_booking,
        "owner_booking_changed_v1": whatsapp_service.send_owner_booking_changed,
    }
    result = await names[template]("+919876543210", *parameters)
    assert result.accepted and result.provider_message_id == "wamid.mock"
    assert seen["body"]["messaging_account_id"] == "selected-template-account"
    assert seen["body"]["template"]["name"] == template
    assert seen["body"]["template"]["language"]["code"] == "en"
    assert [v["text"] for v in seen["body"]["template"]["components"][0]["parameters"]] == list(
        parameters
    )


def test_retry_classifier_distinguishes_transient_and_permanent_errors():
    for code in ("80007", "80008", "130429", "131000", "131016"):
        assert whatsapp_service.classify_error(400, code)
    assert whatsapp_service.classify_error(503, None)
    assert not whatsapp_service.classify_error(400, "131026")
    assert not whatsapp_service.classify_error(400, "131048")
    assert not whatsapp_service.classify_error(401, "190")


class FakeLogSession:
    def __init__(self, state):
        self.state = state

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def add(self, record):
        assert self.state.get("merchant_lock") == record.merchant_id
        self.state["record"] = record

    async def execute(self, query):
        sql = str(query)
        assert "merchants.id" in sql and "FOR UPDATE" in sql
        self.state["merchant_lock"] = query.compile().params["id_1"]

    async def get(self, _model, _id):
        return self.state["record"]

    async def scalar(self, query):
        from datetime import UTC, datetime

        params = query.compile().params
        assert "id_1" in params and "merchant_id_1" in params
        return self.state.get("consent", datetime(2030, 1, 1, tzinfo=UTC))

    async def commit(self):
        self.state["commits"] += 1


async def test_withdrawal_stops_queued_customer_retry_but_keeps_owner_alerts(monkeypatch):
    state = {"commits": 0, "consent": None}
    calls = []
    monkeypatch.setattr(whatsapp_service, "SessionLocal", lambda: FakeLogSession(state))

    async def send(*args):
        calls.append(args[0])
        return whatsapp_service.SendResult(False, retryable=True, error_code="130429")

    async def withdraw_during_wait(_):
        state["consent"] = None

    monkeypatch.setattr(whatsapp_service, "_send_template", send)
    monkeypatch.setattr(whatsapp_service.asyncio, "sleep", withdraw_during_wait)
    args = (uuid4(), uuid4(), "+919000000002")
    await whatsapp_service.dispatch_booking_message(*args, "booking_confirmation_v1", ())
    assert calls == [] and state["record"].attempts == 0
    assert state["record"].error_code == "consent_withdrawn"
    state["consent"] = True
    await whatsapp_service.dispatch_booking_message(*args, "reschedule_confirmation_v1", ())
    assert calls == ["reschedule_confirmation_v1"]
    assert state["record"].attempts == 1 and state["record"].error_code == "consent_withdrawn"
    await whatsapp_service.dispatch_booking_message(
        *args,
        "owner_booking_changed_v1",
        (),
        max_attempts=1,
    )
    assert calls[-1] == "owner_booking_changed_v1"


async def test_log_insert_takes_merchant_lock_before_booking_foreign_key(monkeypatch):
    state = {"commits": 0}
    merchant_id, booking_id = uuid4(), uuid4()
    monkeypatch.setattr(whatsapp_service, "SessionLocal", lambda: FakeLogSession(state))

    async def send(*args):
        assert state["merchant_lock"] == merchant_id
        assert state["commits"] == 1
        return whatsapp_service.SendResult(True, provider_message_id="synthetic")

    monkeypatch.setattr(whatsapp_service, "_send_template", send)
    await whatsapp_service.dispatch_booking_message(
        merchant_id, booking_id, "+919000000001", "owner_new_booking_v1", ()
    )
    assert state["commits"] == 2
    assert state["record"].status == "sent"


async def test_retry_is_bounded_and_owner_email_fallback_runs(monkeypatch):
    state = {"commits": 0}
    attempts = []
    emails = []
    monkeypatch.setattr(whatsapp_service, "SessionLocal", lambda: FakeLogSession(state))

    async def send(*_args):
        attempts.append(True)
        return whatsapp_service.SendResult(False, retryable=True, error_code="130429")

    async def email(*args, **kwargs):
        assert kwargs["idempotency_key"].startswith("owner-alert/")
        assert kwargs["max_attempts"] == 3
        emails.append(args)
        return True

    async def no_delay(_seconds):
        return None

    monkeypatch.setattr(whatsapp_service, "_send_template", send)
    monkeypatch.setattr(whatsapp_service, "send_email", email)
    monkeypatch.setattr(whatsapp_service.asyncio, "sleep", no_delay)
    await whatsapp_service.dispatch_booking_message(
        uuid4(),
        uuid4(),
        "+919876543210",
        "owner_new_booking_v1",
        ("Anita", "Haircut", "Now", "Pay at venue", "https://app.typein.co/"),
        owner_email="owner@example.test",
    )
    assert len(attempts) == 3
    assert state["record"].attempts == 3
    assert state["record"].status == "failed"
    assert state["record"].error_code == "130429"
    assert state["commits"] == 4
    assert len(emails) == 1 and emails[0][0] == "owner@example.test"


@pytest.mark.parametrize("accepted", [True, False])
async def test_dispatch_stops_after_acceptance_or_permanent_failure(monkeypatch, accepted):
    state = {"commits": 0}
    calls, emails = [], []
    monkeypatch.setattr(whatsapp_service, "SessionLocal", lambda: FakeLogSession(state))

    async def send(*_args):
        calls.append(True)
        return whatsapp_service.SendResult(
            accepted,
            provider_message_id="wamid.mock" if accepted else None,
            error_code=None if accepted else "131026",
        )

    async def email(*_args, **_kwargs):
        emails.append(True)

    monkeypatch.setattr(whatsapp_service, "_send_template", send)
    monkeypatch.setattr(whatsapp_service, "send_email", email)
    await whatsapp_service.dispatch_booking_message(
        uuid4(),
        uuid4(),
        "+919876543210",
        "owner_new_booking_v1",
        (),
        owner_email="owner@example.test",
    )
    assert len(calls) == 1 and len(emails) == (0 if accepted else 1)
    assert state["record"].attempts == 1
    assert state["record"].status == ("sent" if accepted else "failed")


async def test_dispatch_database_failure_does_not_raise_or_send(monkeypatch):
    def unavailable():
        raise RuntimeError("synthetic log failure")

    async def unexpected(*_args):
        pytest.fail("No send is allowed without the application delivery log")

    monkeypatch.setattr(whatsapp_service, "SessionLocal", unavailable)
    monkeypatch.setattr(whatsapp_service, "_send_template", unexpected)
    await whatsapp_service.dispatch_booking_message(
        uuid4(),
        uuid4(),
        "+919876543210",
        "booking_confirmation_v1",
        (),
    )


async def test_controlled_dispatch_can_disable_retries_and_email(monkeypatch):
    state = {"commits": 0}
    attempts = []
    monkeypatch.setattr(whatsapp_service, "SessionLocal", lambda: FakeLogSession(state))

    async def ambiguous(*_args):
        attempts.append(True)
        return whatsapp_service.SendResult(False, retryable=True, error_code="transport")

    async def forbidden_email(*_args):
        pytest.fail("The controlled single-message action must not send fallback email")

    monkeypatch.setattr(whatsapp_service, "_send_template", ambiguous)
    monkeypatch.setattr(whatsapp_service, "send_email", forbidden_email)
    await whatsapp_service.dispatch_booking_message(
        uuid4(),
        uuid4(),
        "+919876543210",
        "booking_confirmation_v1",
        (),
        max_attempts=1,
    )
    assert len(attempts) == state["record"].attempts == 1
    assert state["record"].error_code == "transport"


class FakeWebhookDB:
    def __init__(self):
        self.keys = set()
        self.status = "sent"
        self.record = SimpleNamespace(status="sent", error_code=None)
        self.inbound_writes = 0

    def begin(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def scalar(self, statement):
        compiled = statement.compile()
        if "whatsapp_webhook_events" in str(statement):
            key = next(
                value
                for value in compiled.params.values()
                if isinstance(value, str) and len(value) == 64
            )
            if key in self.keys:
                return None
            self.keys.add(key)
            return uuid4()
        assert statement._for_update_arg is not None
        return self.record

    async def execute(self, statement):
        assert "meta_inbound_messages" in str(statement)
        self.inbound_writes += 1


@pytest.mark.parametrize(
    "initial,incoming,expected",
    [
        ("failed", "sent", "failed"),
        ("delivered", "failed", "delivered"),
        ("read", "delivered", "read"),
        ("failed", "delivered", "delivered"),
    ],
)
async def test_receipt_order_never_regresses(monkeypatch, initial, incoming, expected):
    monkeypatch.setattr(
        whatsapp_webhooks,
        "get_settings",
        lambda: SimpleNamespace(whatsapp_app_secret=SecretStr("dummy-app-secret")),
    )
    db = FakeWebhookDB()
    db.record.status = initial
    db.record.error_code = "131026"
    app.dependency_overrides[get_db] = lambda: db
    raw = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "statuses": [{"id": "wamid.mock", "status": incoming}],
                            },
                        }
                    ]
                }
            ],
        }
    ).encode()
    signature = "sha256=" + hmac.new(b"dummy-app-secret", raw, hashlib.sha256).hexdigest()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            result = await client.post(
                "/api/v1/webhooks/whatsapp",
                content=raw,
                headers={"X-Hub-Signature-256": signature},
            )
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert result.status_code == 200
    assert db.record.status == expected
    assert db.record.error_code == (None if incoming == expected == "delivered" else "131026")


async def test_webhook_handshake_signature_status_and_dedupe(monkeypatch):
    monkeypatch.setattr(
        whatsapp_webhooks,
        "get_settings",
        lambda: SimpleNamespace(
            whatsapp_app_secret=SecretStr("dummy-app-secret"),
            whatsapp_webhook_verify_token=SecretStr("dummy-verify-token"),
        ),
    )
    db = FakeWebhookDB()
    app.dependency_overrides[get_db] = lambda: db
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "statuses": [{"id": "wamid.mock", "status": "delivered"}],
                            "messages": [{"id": "inbound-id", "text": {"body": "private"}}],
                        },
                    }
                ]
            }
        ],
    }
    raw = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(b"dummy-app-secret", raw, hashlib.sha256).hexdigest()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            handshake = await client.get(
                "/api/v1/webhooks/whatsapp",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "dummy-verify-token",
                    "hub.challenge": "123",
                },
            )
            denied = await client.get(
                "/api/v1/webhooks/whatsapp",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "wrong",
                    "hub.challenge": "123",
                },
            )
            invalid = await client.post(
                "/api/v1/webhooks/whatsapp",
                content=raw,
                headers={"X-Hub-Signature-256": "sha256=wrong"},
            )
            first = await client.post(
                "/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": signature}
            )
            duplicate = await client.post(
                "/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": signature}
            )
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert handshake.status_code == 200 and handshake.text == "123"
    assert denied.status_code == invalid.status_code == 403
    assert first.json() == {"status": "ok"}
    assert duplicate.json() == {"status": "duplicate"}
    assert db.record.status == "delivered"
    assert db.inbound_writes == 1
