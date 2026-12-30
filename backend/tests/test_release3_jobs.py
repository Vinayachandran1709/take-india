"""Release 3: trial reminder retries and owner alert runs on real PostgreSQL."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.models import MessageLog
from app.services import owner_alerts
from app.services.trial_reminders import run_trial_reminders
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import fixture

NOW = datetime(2030, 1, 10, 12, 10, tzinfo=UTC)


class Mailbox:
    """Accepts one message per idempotency key for 24 hours, like the email provider."""

    def __init__(self, *answers):
        self.answers, self.keys = list(answers), []

    async def __call__(self, *_args, idempotency_key, **_kwargs):
        self.keys.append(idempotency_key)
        answer = self.answers.pop(0) if self.answers else True
        if isinstance(answer, Exception):
            raise answer
        return answer


async def run(session_maker, mailbox, now):
    async with session_maker() as session:
        return await run_trial_reminders(
            session, now, delivery_enabled=True, production=True, send=mailbox)


async def trial(db, **changes):
    owner = await merchant(
        db, slug=changes.pop("slug", "test-studio"), email=changes.pop("email", "owner@example.com")
    )
    owner.subscription_status = "trialing"
    owner.trial_ends_at = NOW + timedelta(days=2, hours=12)
    for name, value in changes.items():
        setattr(owner, name, value)
    await db.commit()
    return owner


@pytest.mark.parametrize("late", [
    timedelta(minutes=59, seconds=30), timedelta(hours=1, minutes=8), timedelta(hours=2),
    timedelta(hours=5), timedelta(hours=20),
])
@pytest.mark.parametrize("failure", [False, RuntimeError("synthetic")])
async def test_failed_trial_reminder_is_retried_when_the_job_runs_late(
    db, session_maker, late, failure,
):
    await trial(db)
    mailbox = Mailbox(failure)
    assert (await run(session_maker, mailbox, NOW))["failed"] == 1
    assert (await run(session_maker, mailbox, NOW + timedelta(minutes=10)))["skipped"] == 1
    assert (await run(session_maker, mailbox, NOW + late))["sent"] == 1
    assert (await run(session_maker, mailbox, NOW + late + timedelta(hours=2)))["skipped"] == 1
    assert len(mailbox.keys) == 2 and len(set(mailbox.keys)) == 1


async def test_trial_reminder_is_never_retried_after_the_duplicate_protection_ends(
    db, session_maker,
):
    await trial(db)
    mailbox = Mailbox(False, False)
    await run(session_maker, mailbox, NOW)
    await run(session_maker, mailbox, NOW + timedelta(hours=20))
    late = await run(session_maker, mailbox, NOW + timedelta(hours=24))
    assert late["skipped"] == 1 and len(mailbox.keys) == 2


async def test_reminder_saved_before_this_release_keeps_its_time_limit(db, session_maker):
    owner = await trial(db)
    await db.execute(text("""INSERT INTO trial_reminder_deliveries
        (merchant_id, kind, status, attempt_count, last_attempt_at)
        VALUES (:id, 'three_days', 'failed', 1, :at)"""), {"id": owner.id, "at": NOW})
    await db.commit()
    mailbox = Mailbox()
    assert (await run(session_maker, mailbox, NOW + timedelta(hours=26)))["skipped"] == 1
    assert mailbox.keys == []
    assert (await run(session_maker, mailbox, NOW + timedelta(hours=6)))["sent"] == 1


async def test_one_failing_owner_does_not_stop_the_next_reminder(db, session_maker):
    await trial(db)
    await trial(db, slug="second-studio", email="second@example.com")
    result = await run(session_maker, Mailbox(RuntimeError("synthetic")), NOW)
    assert result["failed"] == 1 and result["sent"] == 1


async def test_unexpected_alert_error_is_counted_as_an_error(db, session_maker, monkeypatch):
    owner, booking = await fixture(db)
    alert = MessageLog(
        merchant_id=owner.id, booking_id=booking.id, kind=owner_alerts.NEW, status="queued",
        recipient="+919000000001", template_name="booking_new_owner", dedupe_key="synthetic",
        attempts=0, payload={"parameters": []}, next_attempt_at=NOW,
    )
    db.add(alert)
    await db.commit()

    async def broken(*_args, **_kwargs):
        raise RuntimeError("synthetic")

    monkeypatch.setattr(owner_alerts, "SessionLocal", session_maker)
    monkeypatch.setattr(owner_alerts, "claim_alert", broken)
    assert await owner_alerts.deliver_owner_alert(alert.id) == "error"
    assert await db.scalar(select(MessageLog.status)) == "queued"
