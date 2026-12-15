"""Plan diagnostic checks with a mocked provider and no environment files."""
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from scripts import check_razorpay


@pytest.mark.parametrize("http_status,amount,expected", [(200, 149900, 0), (200, 100, 1),
                                                       (401, 149900, 1)])
async def test_plan_check_exit_code_and_safe_output(monkeypatch, capsys, http_status,
                                                   amount, expected):
    def settings(**kwargs):
        assert kwargs == {"_env_file": None}
        return SimpleNamespace(
            razorpay_key_id="rzp_test_dummy", razorpay_key_secret=SecretStr("dummy-secret"),
            razorpay_plan_id="plan_dummy", billing_plan_amount_paise=149900,
            environment="staging",
        )

    def provider(request):
        assert request.method == "GET" and request.url.path == "/v1/plans/plan_dummy"
        return httpx.Response(http_status, json={
            "id": "plan_dummy", "period": "monthly", "interval": 1,
            "item": {"amount": amount, "currency": "INR"},
        })

    client = httpx.AsyncClient
    monkeypatch.setattr(check_razorpay, "Settings", settings)
    monkeypatch.setattr(check_razorpay.httpx, "AsyncClient", lambda **kwargs: client(
        transport=httpx.MockTransport(provider), **kwargs,
    ))
    assert await check_razorpay.main() == expected
    output = capsys.readouterr().out
    assert "dummy-secret" not in output and "plan_dummy" not in output
    assert f"plan_matches={expected == 0}" in output


async def test_invalid_diagnostic_configuration_is_safe(monkeypatch, capsys):
    def invalid(**kwargs):
        raise ValueError("synthetic-sensitive-error-must-not-escape")

    monkeypatch.setattr(check_razorpay, "Settings", invalid)
    assert await check_razorpay.main() == 1
    assert "synthetic-sensitive-error" not in capsys.readouterr().out
