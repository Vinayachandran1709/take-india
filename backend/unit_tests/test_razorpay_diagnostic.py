"""The Razorpay check with a mocked provider and no environment files."""
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from app.jobs import check_razorpay


def use(monkeypatch, provider, **changes):
    values = {
        "razorpay_key_id": "rzp_test_dummy", "razorpay_key_secret": SecretStr("dummy-secret"),
        "razorpay_webhook_secret": SecretStr("dummy-webhook"),
        "razorpay_plan_id": "plan_dummy", "billing_plan_amount_paise": 199900,
        "environment": "staging", **changes,
    }

    def settings(**kwargs):
        assert kwargs == {"_env_file": None}
        return SimpleNamespace(**values)

    client = httpx.AsyncClient
    monkeypatch.setattr(check_razorpay, "Settings", settings)
    monkeypatch.setattr(check_razorpay.httpx, "AsyncClient", lambda **kwargs: client(
        transport=httpx.MockTransport(provider), **kwargs,
    ))


@pytest.mark.parametrize("plan_status,amount,list_status,plan,subscriptions", [
    (200, 199900, 200, "yes", "yes"), (200, 100, 200, "no", "yes"),
    (401, 199900, 401, "no", "no"), (200, 199900, 400, "yes", "no"),
])
async def test_check_reads_only_and_prints_only_yes_or_no(
    monkeypatch, capsys, plan_status, amount, list_status, plan, subscriptions,
):
    def provider(request):
        assert request.method == "GET"
        if request.url.path == "/v1/subscriptions":
            return httpx.Response(list_status, json={"items": [{"id": "sub_private"}]})
        assert request.url.path == "/v1/plans/plan_dummy"
        return httpx.Response(plan_status, json={
            "id": "plan_dummy", "period": "monthly", "interval": 1,
            "item": {"amount": amount, "currency": "INR"},
        })

    use(monkeypatch, provider)
    assert await check_razorpay.main() == (0 if plan == subscriptions == "yes" else 1)
    output = capsys.readouterr().out
    assert not any(word in output for word in ("dummy", "sub_private", "rzp_"))
    assert f"The plan exists at Rs 1,999 a month: {plan}\n" in output
    assert f"Subscriptions can be used: {subscriptions}\n" in output
    assert "  subscription.charged\n" in output


async def test_production_needs_the_live_key_and_shows_the_live_address(monkeypatch, capsys):
    def provider(request):
        raise AssertionError("a wrong key must not be used")

    use(monkeypatch, provider, environment="production", razorpay_webhook_secret=None)
    assert await check_razorpay.main() == 1
    output = capsys.readouterr().out
    assert "The live key is set: no" in output and "The webhook secret is set: no" in output
    assert "https://api.typein.co/api/v1/webhooks/razorpay" in output


async def test_wrong_settings_are_not_printed(monkeypatch, capsys):
    def invalid(**kwargs):
        raise ValueError("synthetic-sensitive-error-must-not-escape")

    monkeypatch.setattr(check_razorpay, "Settings", invalid)
    assert await check_razorpay.main() == 1
    assert "synthetic-sensitive-error" not in capsys.readouterr().out
