"""Release 3: the destructive test guard and what the scheduled jobs report."""

import json
from types import SimpleNamespace

import pytest

from app.core import observability
from app.core.config import Settings
from app.core.test_safety import assert_test_database_safe
from app.jobs import owner_alerts, trial_reminders

LOCAL = "postgresql+asyncpg://typein_e2e@127.0.0.1:54500/typein_mvp_e2e"


def guarded(url):
    return assert_test_database_safe(Settings(
        _env_file=None, environment="test", test_database_url=url, database_url=None,
        direct_database_url=None, allow_test_database_reset=True,
    ))


def test_database_tests_accept_only_a_local_disposable_database():
    assert guarded(LOCAL) == LOCAL
    assert guarded(LOCAL.replace("127.0.0.1", "localhost").replace("mvp_e2e", "r3_2"))


@pytest.mark.parametrize("url", [
    "postgresql+asyncpg://owner@ep-synthetic.ap-southeast-1.aws.neon.tech/typein_mvp_e2e",
    "postgresql+asyncpg://owner@db.example.test/typein_mvp_e2e",
    "postgresql+asyncpg://owner@192.168.1.4/typein_mvp_e2e",
    LOCAL.replace("typein_mvp_e2e", "neondb"),
    LOCAL.replace("typein_mvp_e2e", "postgres"),
    LOCAL + "?host=db.example.test",
    LOCAL + "?database=neondb",
])
def test_database_tests_refuse_every_other_database(url):
    with pytest.raises(RuntimeError, match="local disposable database") as refusal:
        guarded(url)
    assert "example.test" not in str(refusal.value) and "neon.tech" not in str(refusal.value)


@pytest.mark.parametrize("job", [owner_alerts, trial_reminders])
@pytest.mark.parametrize("problem", ["crash", "failed"])
async def test_job_problems_reach_error_reporting_without_private_data(
    job, problem, monkeypatch, capsys,
):
    private = "customer +919000000001 https://typein.co/manage/secret"
    captured, started = [], []

    def start(settings):
        started.append(settings)
        monkeypatch.setattr(observability, "_capture", captured.append)

    async def run(*_args, **_kwargs):
        if problem == "crash":
            raise RuntimeError(private)
        return 1, {"mode": "delivery", "failed": 2}

    monkeypatch.setattr(observability, "initialize_error_reporting", start)
    monkeypatch.setattr(observability, "_capture", None)
    monkeypatch.setattr(job, "run_operator", run)
    monkeypatch.setattr("app.core.config.get_settings", _settings())
    code = await job.main(["--check-config"])
    assert code == (2 if problem == "crash" else 1)
    assert len(started) == 1 and len(captured) == 1
    event = observability.scrub_event({"exception": {"values": [{
        "type": type(captured[0]).__name__, "value": str(captured[0]),
    }]}}, None)
    assert private not in json.dumps(event)
    if problem == "failed":
        assert type(captured[0]).__name__ in {"OwnerAlertJobFailed", "TrialReminderJobFailed"}
        assert str(captured[0]) == ""
    assert private not in capsys.readouterr().out


async def test_job_without_problems_reports_nothing(monkeypatch):
    captured = []

    async def run(*_args, **_kwargs):
        return 0, {"mode": "delivery"}

    monkeypatch.setattr(observability, "initialize_error_reporting", lambda _: monkeypatch.setattr(
        observability, "_capture", captured.append))
    monkeypatch.setattr(owner_alerts, "run_operator", run)
    monkeypatch.setattr("app.core.config.get_settings", _settings())
    assert await owner_alerts.main(["--deliver-due"]) == 0
    assert captured == []


def _settings():
    def read():
        return SimpleNamespace(environment="staging", sentry_dsn=None)

    read.cache_clear = lambda: None
    return read


@pytest.mark.parametrize("counts,code", [
    ({"sent": 3, "emailed": 1, "resolved": 1, "skipped": 2}, 0),
    ({"sent": 3, "queued": 1}, 1),
    ({"email_unconfirmed": 1}, 1),
    ({"error": 1}, 1),
    ({"attempts_exhausted": 1}, 1),
])
def test_run_with_failed_alerts_is_not_successful(counts, code):
    assert owner_alerts.exit_code(counts) == code
