import json
import sys
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.jobs import trial_reminders as operator
from app.services import trial_reminders

NOW = datetime(2030, 1, 10, 12, tzinfo=UTC)


def settings(**changes):
    values = dict(
        environment="staging",
        database_url="synthetic-database",
        resend_api_key="synthetic-credential",
        email_from="sender@example.test",
        trial_reminder_merchant_slug="synthetic-studio",
        trial_reminder_test_recipient="owner@example.test",
        trial_reminder_delivery_enabled=False,
        sentry_dsn=None,
    )
    return SimpleNamespace(**(values | changes))


class ReadOnlyDatabase:
    def __init__(self, owner="owner@example.test", found=True, dates=(), failed=0, blocked=0):
        self.merchant = (
            SimpleNamespace(
                email=owner,
                business_name="Synthetic <Studio>",
                subscription_status="past_due",
                trial_ends_at=NOW,
                subscription_authenticated_at=NOW,
            )
            if found
            else None
        )
        self.statements = []
        self.rollbacks = 0
        self.dates = dates
        self.failed, self.blocked = failed, blocked

    async def execute(self, statement, params=None):
        assert str(statement) == "SET TRANSACTION READ ONLY" or (
            str(statement).lstrip().startswith("SELECT count(*) FILTER")
            and "JOIN merchants" in str(statement)
            and params["slug"] == "synthetic-studio"
        )
        self.statements.append(statement)
        return SimpleNamespace(
            one=lambda: SimpleNamespace(sent=0, failed=self.failed, blocked=self.blocked, waiting=0)
        )

    async def scalar(self, statement):
        assert statement.compile().params["slug_1"] == "synthetic-studio"
        self.statements.append(statement)
        return self.merchant

    async def scalars(self, statement):
        assert statement.compile().params["slug_1"] == "synthetic-studio"
        self.statements.append(statement)
        return self.dates

    async def rollback(self):
        self.rollbacks += 1


def preview_args(*extra):
    return operator.arguments(["--send-preview", "--preview-key", "synthetic-preview-01", *extra])


async def test_default_is_read_only_scoped_eligibility_not_delivery():
    db = ReadOnlyDatabase(dates=(NOW + timedelta(days=2), NOW + timedelta(hours=1), NOW))
    send = AsyncMock()
    code, report = await operator.run_operator(
        settings(), operator.arguments([]), db, send=send, now=NOW
    )
    assert code == 0 and report == {
        "mode": "eligibility_dry_run",
        "eligible": 3,
        "three_days": 1,
        "one_day": 1,
        "ended": 1,
        "ledger_sent": 0,
        "ledger_failed": 0,
        "manual_recovery_required": 0,
        "retry_wait": 0,
    }
    assert db.rollbacks == 1
    send.assert_not_awaited()
    assert not any(
        str(s).lstrip().startswith(("INSERT", "UPDATE", "DELETE")) for s in db.statements
    )


async def test_configuration_check_never_uses_database_or_emits_values():
    code, report = await operator.run_operator(settings(), operator.arguments(["--check-config"]))
    assert code == 0 and report["ready"] and not report["due_delivery_enabled"]
    for private in ("synthetic-credential", "owner@example.test", "synthetic-database"):
        assert private not in json.dumps(report)


@pytest.mark.parametrize(
    "changes",
    [
        {"environment": "production"},
        {"environment": "development"},
        {"trial_reminder_test_recipient": None},
        {"trial_reminder_merchant_slug": None},
        {"resend_api_key": None},
    ],
)
async def test_preview_gate_refuses_before_database_or_send(changes):
    send = AsyncMock()
    with pytest.raises(operator.OperatorRefusal):
        await operator.run_operator(settings(**changes), preview_args(), object(), send=send)
    send.assert_not_awaited()


async def test_preview_requires_explicit_reusable_key_before_database():
    with pytest.raises(operator.OperatorRefusal):
        await operator.run_operator(settings(), operator.arguments(["--send-preview"]), object())


@pytest.mark.parametrize(
    "owner,found", [("other@example.test", True), ("owner@example.test", False)]
)
async def test_preview_requires_exact_selected_owner_match(owner, found):
    send = AsyncMock()
    with pytest.raises(operator.OperatorRefusal, match="owner_match"):
        await operator.run_operator(
            settings(), preview_args(), ReadOnlyDatabase(owner, found), send=send
        )
    send.assert_not_awaited()


@pytest.mark.parametrize("kind", ["three_days", "one_day", "ended"])
async def test_one_labelled_preview_reuses_template_without_due_history_mutation(kind):
    db, send = ReadOnlyDatabase(), AsyncMock(return_value=True)
    before = vars(db.merchant).copy()
    code, report = await operator.run_operator(
        settings(), preview_args("--preview-kind", kind), db, send=send, now=NOW
    )
    assert code == 0 and report["accepted"] and not report["ledger_changed"]
    assert not report["due_reminder"] and db.rollbacks == 1
    send.assert_awaited_once()
    args, kwargs = send.call_args
    assert args[0] == "owner@example.test" and args[1].startswith("[PREVIEW ONLY] ")
    assert "does not report your trial dates or eligibility" in args[3]
    assert "Synthetic &lt;Studio&gt;" in args[2] and "Synthetic <Studio>" not in args[2]
    assert trial_reminders.notice(kind, before["business_name"])[1] in args[3]
    assert kwargs["max_attempts"] == 1 and kwargs["idempotency_key"].startswith(
        "typein-trial-preview-synthetic-studio-" + kind,
    )
    assert vars(db.merchant) == before  # Authenticated/past-due preview is not made eligible.
    assert all("trial_reminder_deliveries" not in str(s) for s in db.statements)


async def test_preview_repeat_uses_same_provider_key_and_failure_is_not_retried():
    send = AsyncMock(return_value=False)
    for _ in range(2):
        code, report = await operator.run_operator(
            settings(), preview_args(), ReadOnlyDatabase(), send=send
        )
        assert code == 1 and not report["accepted"]
    assert send.await_count == 2  # One attempt per invocation, no automatic retry.
    assert send.await_args_list[0].kwargs == send.await_args_list[1].kwargs


async def test_due_delivery_requires_explicit_enabled_gate():
    with pytest.raises(operator.OperatorRefusal, match="delivery_disabled"):
        await operator.run_operator(settings(), operator.arguments(["--deliver-due"]), object())


async def test_due_delivery_propagates_scope_and_failure_exit(monkeypatch):
    due = AsyncMock(return_value={"due": 1, "sent": 0, "failed": 1, "skipped": 0})
    monkeypatch.setattr(trial_reminders, "run_trial_reminders", due)
    db = ReadOnlyDatabase()
    code, report = await operator.run_operator(
        settings(trial_reminder_delivery_enabled=True),
        operator.arguments(["--deliver-due"]),
        db,
        now=NOW,
    )
    assert code == 1 and report["failed"] == 1 and db.rollbacks == 2
    assert due.call_args.kwargs["merchant_slug"] == "synthetic-studio"
    assert due.call_args.kwargs["production"] is False


@pytest.mark.parametrize("failed,blocked", [(1, 0), (0, 1)])
async def test_no_eligible_merchants_does_not_hide_failed_or_terminal_ledger(failed, blocked):
    db = ReadOnlyDatabase(failed=failed, blocked=blocked)
    code, report = await operator.run_operator(settings(), operator.arguments([]), db, now=NOW)
    assert code == 1 and report["eligible"] == 0
    assert report["ledger_failed"] == failed and report["manual_recovery_required"] == blocked
    assert db.rollbacks == 1


def test_candidate_query_preserves_existing_due_filters_and_binds_scope():
    query = trial_reminders.candidate_query(NOW, "synthetic-studio")
    compiled = query.compile()
    assert "synthetic-studio" in compiled.params.values()
    assert "trialing" in compiled.params.values()
    assert "subscription_authenticated_at IS NULL" in str(query)
    assert "trial_ends_at <=" in str(query)
    assert "synthetic-studio" not in str(query)


def test_parser_does_not_echo_unexpected_private_arguments(capsys):
    with pytest.raises(SystemExit) as result:
        operator.arguments(["--preview-kind", "synthetic-private-input"])
    assert result.value.code == 2
    assert "synthetic-private-input" not in capsys.readouterr().err


async def test_cli_forces_environment_files_off_and_reports_only_safe_config(monkeypatch, capsys):
    from app.core import config

    seen = []
    monkeypatch.setenv("TAKE_INDIA_ENV_FILE", "must-never-be-opened")

    def construct(**kwargs):
        seen.append(kwargs)
        return settings()

    monkeypatch.setattr(config, "Settings", construct)
    try:
        assert await operator.main(["--check-config"]) == 0
        assert seen == [{"_env_file": None}]
        output = capsys.readouterr().out
        assert "synthetic-credential" not in output and "owner@example.test" not in output
        assert json.loads(output)["ready"]
    finally:
        config.get_settings.cache_clear()


async def test_cli_suppresses_credential_bearing_configuration_errors(monkeypatch, capsys):
    from app.core import config

    def forbidden(**_kwargs):
        raise ValueError("synthetic-private-connection-error")

    monkeypatch.setattr(config, "Settings", forbidden)
    try:
        assert await operator.main(["--check-config"]) == 2
        assert capsys.readouterr().out == "REMINDER_OPERATOR=REFUSED configuration_or_execution\n"
    finally:
        config.get_settings.cache_clear()


@pytest.mark.parametrize("failure", [False, True])
async def test_cli_closes_session_and_engine_on_success_and_failure(monkeypatch, capsys, failure):
    from app.core import config

    closed = []

    @asynccontextmanager
    async def session():
        try:
            yield object()
        finally:
            closed.append(True)

    engine = SimpleNamespace(dispose=AsyncMock())
    monkeypatch.setitem(
        sys.modules, "app.core.database", SimpleNamespace(SessionLocal=session, engine=engine)
    )
    monkeypatch.setattr(config, "Settings", lambda **_kwargs: settings())
    run = AsyncMock(return_value=(0, {"mode": "eligibility_dry_run", "eligible": 0}))
    if failure:
        run.side_effect = RuntimeError("synthetic-credential-bearing-database-error")
    monkeypatch.setattr(operator, "run_operator", run)
    try:
        assert await operator.main(["--dry-run"]) == (2 if failure else 0)
        assert closed == [True]
        engine.dispose.assert_awaited_once()
        assert "synthetic-credential-bearing" not in capsys.readouterr().out
    finally:
        config.get_settings.cache_clear()


@pytest.mark.parametrize("failed_now,errors", [(0, 0), (1, 1)])
async def test_an_old_failed_reminder_is_not_a_new_error_every_hour(
    monkeypatch, failed_now, errors,
):
    from app.core import config, observability

    @asynccontextmanager
    async def session():
        yield object()

    monkeypatch.setitem(sys.modules, "app.core.database", SimpleNamespace(
        SessionLocal=session, engine=SimpleNamespace(dispose=AsyncMock())))
    monkeypatch.setattr(config, "Settings", lambda **_kwargs: settings())
    monkeypatch.setattr(operator, "run_operator", AsyncMock(return_value=(
        1, {"mode": "due_delivery", "failed": failed_now, "manual_recovery_required": 1})))
    seen = []
    monkeypatch.setattr(observability, "report_job_error", seen.append)
    try:
        assert await operator.main(["--deliver-due"]) == 1
        assert len(seen) == errors
    finally:
        config.get_settings.cache_clear()


async def test_scoped_service_rechecks_owner_under_lock_before_ledger_or_send():
    class Transaction:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    db = SimpleNamespace(
        scalars=AsyncMock(return_value=["selected"]),
        rollback=AsyncMock(),
        scalar=AsyncMock(
            return_value=SimpleNamespace(
                slug="synthetic-studio",
                email="other@example.test",
                subscription_status="trialing",
                subscription_authenticated_at=None,
                trial_ends_at=NOW,
            )
        ),
        begin=Transaction,
        execute=AsyncMock(),
    )
    send = AsyncMock()
    with pytest.raises(ValueError, match="Controlled recipient"):
        await trial_reminders.run_trial_reminders(
            db,
            NOW,
            delivery_enabled=True,
            test_recipient="owner@example.test",
            merchant_slug="synthetic-studio",
            send=send,
        )
    db.execute.assert_not_awaited()
    send.assert_not_awaited()
