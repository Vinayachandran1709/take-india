"""Durability through real transactions on the guarded disposable test database."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import select

from app.models import Booking, Customer, MessageLog
from app.models.enums import BookingStatus, PaymentStatus
from app.services import owner_alerts
from app.services.whatsapp_service import SendResult
from tests.helpers import merchant, service

NOW = datetime(2030, 1, 7, 0, 0, tzinfo=UTC)


async def fixture(db, *, reference="TI-TEST-ALERT", **owner_data):
    owner = await merchant(db, **owner_data)
    item = await service(db, owner.id, advance="0")
    customer = Customer(
        merchant_id=owner.id, full_name="Sample customer", phone_number="+919000000002"
    )
    db.add(customer)
    await db.flush()
    booking = Booking(
        booking_reference=reference, merchant_id=owner.id, service_id=item.id,
        customer_id=customer.id, booking_date=date(2030, 1, 7), start_time=time(10),
        end_time=time(11), booking_status=BookingStatus.CONFIRMED,
        payment_status=PaymentStatus.PENDING, total_amount=100, amount_to_pay=0,
    )
    db.add(booking)
    await db.flush()
    await db.commit()
    return owner, booking


async def queue(db, booking, suffix="", now=NOW):
    return await owner_alerts.queue_booking_alert(
        db, booking, owner_alerts.NEW, f"new:{booking.id}{suffix}", now
    )


async def test_queue_rolls_back_with_booking_and_claims_only_once(db, session_maker):
    _, booking = await fixture(db)
    identifier = booking.id
    booking.booking_status = BookingStatus.CANCELLED
    await queue(db, booking)
    await db.rollback()
    booking = await db.get(Booking, identifier)
    assert booking.booking_status == BookingStatus.CONFIRMED
    assert await db.scalar(select(MessageLog.id)) is None
    alert_id = await queue(db, booking)
    assert await queue(db, booking) is None
    await db.commit()

    async def claim():
        async with session_maker() as target, target.begin():
            return await owner_alerts.claim_alert(target, alert_id, NOW)

    claims = await asyncio.gather(claim(), claim())
    assert sum(item is not None for item in claims) == 1


@pytest.mark.parametrize("verified,age,reason", [
    (False, 0, "unverified"), (True, 13, "expired"),
])
async def test_terminal_alert_uses_one_pii_free_email(
    db, session_maker, monkeypatch, verified, age, reason
):
    owner, booking = await fixture(db)
    owner.alert_phone_verified = owner.phone_number if verified else None
    identifier = await queue(db, booking, now=NOW - timedelta(hours=age))
    await db.commit()
    calls = []

    async def unexpected(*args, **kwargs):
        pytest.fail("WhatsApp must not send for an expired or unverified alert")

    async def email(to, subject, html, text, **options):
        calls.append((to, subject, options["idempotency_key"]))
        assert "Sample customer" not in text
        assert "Sample customer" not in html and booking.booking_reference not in text
        assert f"/dashboard/bookings/{booking.id}" in text
        return True

    monkeypatch.setattr(owner_alerts, "SessionLocal", session_maker)
    monkeypatch.setattr(owner_alerts, "utc_now", lambda: NOW)
    monkeypatch.setattr(owner_alerts, "_send_template", unexpected)
    monkeypatch.setattr(owner_alerts, "send_email", email)
    assert await owner_alerts.deliver_owner_alert(identifier) == "emailed"
    assert await owner_alerts.deliver_owner_alert(identifier) == "skipped"
    assert await owner_alerts.send_fallback(identifier) is None
    async with session_maker() as audit:
        row = await audit.get(MessageLog, identifier)
        assert row.error_code == reason and row.email_sent_at == NOW and row.payload is None
    assert calls == [(owner.email, "typein: New booking", f"owner-alert/{identifier}")]


async def test_late_webhook_failure_still_has_idempotent_fallback(db, session_maker, monkeypatch):
    owner, booking = await fixture(db)
    owner.alert_phone_verified = owner.phone_number
    identifier = await queue(db, booking)
    await db.commit()
    calls = []

    async def meta(template, recipient, *parameters, button_value=None):
        assert recipient == owner.phone_number and template == "owner_new_booking_v1"
        assert button_value is None and f"/dashboard/bookings/{booking.id}" in parameters[-1]
        return SendResult(True, provider_message_id="synthetic-owner-receipt")

    async def email(*args, **kwargs):
        calls.append(kwargs["idempotency_key"])
        return True

    monkeypatch.setattr(owner_alerts, "SessionLocal", session_maker)
    monkeypatch.setattr(owner_alerts, "utc_now", lambda: NOW)
    monkeypatch.setattr(owner_alerts, "_send_template", meta)
    monkeypatch.setattr(owner_alerts, "send_email", email)
    assert await owner_alerts.deliver_owner_alert(identifier) == "sent"
    async with session_maker() as audit, audit.begin():
        alert = await audit.get(MessageLog, identifier)
        assert set(alert.payload) == {"email"}
        assert alert.provider_message_id == "synthetic-owner-receipt"
        alert.status = "failed"
        alert.error_code = "131026"
    first, second = await asyncio.gather(
        owner_alerts.send_fallback(identifier), owner_alerts.send_fallback(identifier),
    )
    assert [first, second].count(True) == 1
    assert [first, second].count(None) == 1
    assert calls == [f"owner-alert/{identifier}"]

async def test_reminders_apply_both_timers_and_dedupe_at_the_job(db, session_maker):
    owner, booking = await fixture(db)
    booking.booking_status = BookingStatus.PAYMENT_UNDER_REVIEW
    booking.advance_status = "CLAIMED"
    booking.start_time = time(19)
    booking.end_time = time(20)
    # Merchant-local 10 PM the previous evening. At 08:00 the first is due.
    claim = datetime(2030, 1, 6, 16, 30, tzinfo=UTC)
    booking.payment_claimed_at = claim
    identifier = booking.id
    await db.commit()

    async def run(now, dry_run=False):
        async with session_maker() as target, target.begin():
            return await owner_alerts.create_payment_reminders(target, now, dry_run=dry_run)

    opening = datetime(2030, 1, 7, 2, 30, tzinfo=UTC)
    assert await run(claim + timedelta(hours=3)) == 0
    assert await run(opening - timedelta(minutes=1)) == 0
    assert await run(opening, dry_run=True) == 1
    assert await db.scalar(select(MessageLog.id)) is None
    assert sum(await asyncio.gather(run(opening), run(opening))) == 1
    assert await run(opening + timedelta(minutes=149)) == 0
    assert await run(opening + timedelta(minutes=150)) == 1
    assert await run(opening + timedelta(hours=5)) == 0
    logs = list(await db.scalars(select(MessageLog).where(MessageLog.merchant_id == owner.id)))
    assert {log.dedupe_key for log in logs} == {
        owner_alerts.reminder_key(identifier, 1), owner_alerts.reminder_key(identifier, 2),
    }


async def test_resolved_payment_reminder_never_sends_or_falls_back(db, session_maker, monkeypatch):
    _, booking = await fixture(db)
    booking.booking_status = BookingStatus.PAYMENT_UNDER_REVIEW
    booking.advance_status = "CLAIMED"
    now = datetime(2030, 1, 7, 3, 30, tzinfo=UTC)
    booking.payment_claimed_at = now - timedelta(minutes=30)
    await db.commit()
    assert await owner_alerts.create_payment_reminders(db, now) == 1
    await db.commit()
    identifier = await db.scalar(select(MessageLog.id))
    booking.booking_status = BookingStatus.CONFIRMED
    booking.advance_status = "RECEIVED"
    await db.commit()

    async def unexpected(*args, **kwargs):
        pytest.fail("A resolved reminder must not call a sender")

    monkeypatch.setattr(owner_alerts, "SessionLocal", session_maker)
    monkeypatch.setattr(owner_alerts, "utc_now", lambda: now)
    monkeypatch.setattr(owner_alerts, "_send_template", unexpected)
    monkeypatch.setattr(owner_alerts, "send_email", unexpected)
    assert await owner_alerts.deliver_owner_alert(identifier) == "resolved"
    log = await db.get(MessageLog, identifier, populate_existing=True)
    assert (log.status, log.error_code, log.email_sent_at) == ("failed", "resolved", None)


def test_payment_reminder_minute_boundaries_and_local_retry_time():
    claim = datetime(2030, 1, 7, 3, 30, tzinfo=UTC)
    first = claim + timedelta(minutes=30)
    assert owner_alerts.reminder_step(claim, None, None, claim + timedelta(minutes=29)) is None
    assert owner_alerts.reminder_step(claim, None, None, first) == 1
    assert owner_alerts.reminder_step(claim, first, None, claim + timedelta(minutes=179)) is None
    assert owner_alerts.reminder_step(claim, first, None, claim + timedelta(hours=3)) == 2
    night = datetime(2030, 1, 7, 15, 30, tzinfo=UTC)
    assert owner_alerts.reminder_delivery_time(night, "Asia/Kolkata") == datetime(
        2030, 1, 8, 2, 30, tzinfo=UTC,
    )
