"""No real telemetry/DB: capture only sanitized events and validate runtime guards."""

import json
import secrets
from pathlib import Path

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import SecretStr

from app.core import observability
from app.core.config import Settings
from app.core.runtime_readiness import EXPECTED_SCHEMA_REVISION, production_issues


def test_schema_readiness_constant_matches_single_head():
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    assert ScriptDirectory.from_config(config).get_heads() == [EXPECTED_SCHEMA_REVISION]


def test_event_allowlist_drops_sensitive_context_and_exception_text():
    private = secrets.token_urlsafe(32)
    event = {"event_id": "synthetic", "timestamp": 1, "platform": "python", "level": "error",
        "request": {"url": f"https://example.test/manage/{private}",
                    "headers": {"Cookie": private}},
        "extra": {"payload": private}, "user": {"email": private}, "breadcrumbs": [private],
        "contexts": {"trace": private}, "message": private, "transaction": private,
        "exception": {"values": [{"type": "RuntimeError", "value": private,
            "stacktrace": {"frames": [{"filename": "app/private.py", "lineno": 12,
                "vars": {"token": private}, "context_line": private, "abs_path": private}]}}]}}
    clean = observability.scrub_event(event, {"original_exception": private})
    assert private not in json.dumps(clean)
    assert set(clean) == {"event_id", "timestamp", "platform", "level", "exception"}
    assert clean["exception"]["values"][0]["stacktrace"]["frames"] == [
        {"filename": "private.py", "lineno": 12}]


async def test_unhandled_private_errors_never_reach_client_or_terminal(monkeypatch, caplog):
    private = secrets.token_urlsafe(32)
    async def application(scope, receive, send):
        raise RuntimeError(private)
    monkeypatch.setattr(observability, "_capture", None)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(
        app=observability.PrivateErrorBoundary(application)), base_url="http://test") as client:
        result = await client.get(f"/manage/{private}?hub.verify_token={private}",
                                  headers={"Authorization": private})
    assert result.status_code == 500
    assert private not in result.text and private not in caplog.text
    assert result.json()["error"]["code"] == "INTERNAL_ERROR"


def test_sdk_configuration_is_supported_with_memory_only_transport(monkeypatch):
    import sentry_sdk
    from sentry_sdk.transport import Transport
    captured = []
    class MemoryTransport(Transport):
        def capture_envelope(self, envelope):
            captured.append(envelope)
    real_init = sentry_sdk.init
    def initialize(**options):
        assert options["data_collection"]["user_info"] is False
        assert options["data_collection"]["stack_frame_variables"] is False
        assert options["data_collection"]["http_bodies"] == []
        assert options["max_request_body_size"] == "never"
        assert options["default_integrations"] is False
        return real_init(**options, transport=MemoryTransport)
    monkeypatch.setattr(sentry_sdk, "init", initialize)
    settings = Settings(_env_file=None, environment="staging", sentry_dsn=SecretStr(
        "https://synthetic@sentry.invalid/1"))
    try:
        observability.initialize_error_reporting(settings)
        observability._capture(RuntimeError("synthetic private error"))
        assert len(captured) == 1
        assert "synthetic private error" not in captured[0].serialize().decode()
    finally:
        sentry_sdk.get_client().close()
        monkeypatch.setattr(observability, "_capture", None)


def test_production_guard_reports_only_names_and_rejects_test_mode():
    settings = Settings(_env_file=None, environment="production", cors_origins=["*"],
        razorpay_key_id="rzp_test_synthetic", test_database_url="synthetic-rejected")
    issues = production_issues(settings)
    assert {"CORS_ORIGINS", "RAZORPAY_KEY_ID", "PUBLIC_API_URL",
            "ALLOW_TEST_DATABASE_RESET/TEST_DATABASE_URL"}.issubset(issues)
    assert all(name.replace("_", "").replace("/", "").isupper() for name in issues)


def test_production_trial_policy_accepts_fourteen_days_and_rejects_old_override():
    settings = Settings(_env_file=None, billing_trial_days=14)
    assert "BILLING_TRIAL_DAYS" not in production_issues(settings)
    stale = settings.model_copy(update={"billing_trial_days": 30})
    assert "BILLING_TRIAL_DAYS" in production_issues(stale)


def test_production_does_not_read_environment_files(monkeypatch):
    from app.core import config
    captured = []
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TAKE_INDIA_ENV_FILE", "must-not-open")
    monkeypatch.setattr(config, "Settings", lambda **kwargs: captured.append(kwargs))
    config.get_settings.cache_clear()
    try:
        config.get_settings()
        assert captured == [{"_env_file": None}]
    finally:
        config.get_settings.cache_clear()


def test_container_disables_private_access_logs_and_extra_workers():
    docker = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text()
    assert "--no-access-log" in docker and "--workers 1" in docker
    assert "--no-proxy-headers" in docker
