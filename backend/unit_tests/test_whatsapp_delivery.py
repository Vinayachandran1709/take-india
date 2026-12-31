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
            "owner_new_booking_v1",
            ("Anita", "Haircut", "07 Dec 2026 10:00", "Pay at venue", "https://dashboard.example.test/dashboard/bookings/example"),
        ),
        ("owner_booking_changed_v1", ("Anita", "Haircut", "Cancelled", "https://dashboard.example.test/dashboard/bookings/example")),
    ],
)
async def test_owner_templates_use_approved_parameter_order(monkeypatch, template, parameters):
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
        whatsapp_owner_new_booking_template="owner_new_booking_v1",
        whatsapp_owner_booking_changed_template="owner_booking_changed_v1",
    )
    monkeypatch.setattr(whatsapp_service, "get_settings", lambda: settings)
    result = await whatsapp_service._send_template(template, "+919876543210", *parameters)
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
        lambda: SimpleNamespace(
            whatsapp_app_secret=SecretStr("dummy-app-secret"), whatsapp_phone_number_id="own"),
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
            whatsapp_phone_number_id="own",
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
