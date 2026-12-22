"""Account selection at the mocked HTTP boundary; no provider or database access."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from app.services import redirect_reply, whatsapp_service


def settings(account):
    return SimpleNamespace(
        whatsapp_phone_number_id="synthetic-sender",
        whatsapp_business_account_id=account,
        whatsapp_api_version="v26.0",
        whatsapp_api_token=SecretStr("synthetic-credential-never-log"),
    )


def mock_http(monkeypatch, response):
    requests = []

    def handle(request):
        requests.append(request)
        return response

    client = httpx.AsyncClient
    monkeypatch.setattr(
        whatsapp_service.httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs),
    )
    return requests


@pytest.mark.parametrize(
    ("account", "existing"),
    [
        ("selected-template-account", None),
        ("selected-template-account", "other-account"),
        (None, None),
        ("", None),
    ],
)
async def test_configured_account_selects_request_without_mutating_input(
    monkeypatch,
    account,
    existing,
):
    payload = {
        "messaging_product": "whatsapp",
        "to": "919000000001",
        "type": "text",
        "text": {"body": "Synthetic update", "preview_url": False},
    }
    if existing:
        payload["messaging_account_id"] = existing
    before = deepcopy(payload)
    requests = mock_http(monkeypatch, httpx.Response(200, json={"messages": [{"id": "mock"}]}))

    result = await whatsapp_service.send_payload(settings(account), payload)

    assert result.accepted and len(requests) == 1
    assert str(requests[0].url) == "https://graph.facebook.com/v26.0/synthetic-sender/messages"
    expected = {**before, "messaging_account_id": account} if account else before
    assert json.loads(requests[0].content) == expected
    assert payload == before


async def test_automatic_redirect_reply_uses_same_configured_account(monkeypatch):
    monkeypatch.setattr(
        redirect_reply, "get_settings", lambda: settings("selected-template-account")
    )
    requests = mock_http(monkeypatch, httpx.Response(200, json={"messages": [{"id": "mock"}]}))

    await redirect_reply.reply_once("919000000001", datetime.now(UTC))

    assert len(requests) == 1
    assert json.loads(requests[0].content) == {
        "messaging_product": "whatsapp",
        "messaging_account_id": "selected-template-account",
        "to": "919000000001",
        "type": "text",
        "text": {"body": redirect_reply.TEXT, "preview_url": False},
    }


@pytest.mark.parametrize("code", [190, 132001])
async def test_rejection_does_not_fall_back_to_ambiguous_account_or_log_secrets(
    monkeypatch,
    caplog,
    code,
):
    payload = {
        "messaging_product": "whatsapp",
        "to": "919000000001",
        "type": "text",
        "text": {"body": "Synthetic private content"},
    }
    before = deepcopy(payload)
    requests = mock_http(
        monkeypatch,
        httpx.Response(
            400,
            json={
                "error": {"code": code, "message": "synthetic-provider-secret-never-log"},
            },
        ),
    )

    result = await whatsapp_service.send_payload(settings("selected-template-account"), payload)

    assert not result.accepted and not result.retryable and result.error_code == str(code)
    assert len(requests) == 1
    assert json.loads(requests[0].content)["messaging_account_id"] == "selected-template-account"
    assert payload == before
    assert f"status=400 code={code}" in caplog.text
    for private in (
        "synthetic-credential-never-log",
        "synthetic-provider-secret-never-log",
        "Synthetic private content",
        "919000000001",
    ):
        assert private not in caplog.text
