from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select

from app.core.config import Settings
from app.models import MessageLog
from app.services import owner_alerts as alerts
from app.services.whatsapp_service import SendResult
from tests.test_stage1_owner_alerts import fixture

DUE = datetime(2030, 1, 7, 3, 10, tzinfo=UTC)


async def test_morning_local_window_and_email_fallback(db, session_maker, monkeypatch):
    merchant, booking = await fixture(db)
    merchant.onboarding_status = "complete"
    merchant.morning_message_hour = 8
    merchant.timezone = "Asia/Kolkata"
    merchant.alert_phone_verified = merchant.phone_number
    booking.start_time = time(10)
    await db.commit()
    monkeypatch.setattr(alerts, "SessionLocal", session_maker)
    monkeypatch.setattr(alerts, "utc_now", lambda: DUE)
    settings = Settings(_env_file=None, owner_day_whatsapp_enabled=True)
    monkeypatch.setattr(alerts, "get_settings", lambda: settings)
    assert await alerts.create_morning_alerts(db, DUE - timedelta(hours=1)) == 0
    assert await alerts.create_morning_alerts(db, DUE + timedelta(hours=2)) == 0
    assert await alerts.create_morning_alerts(db, DUE, dry_run=True) == 1
    assert await alerts.create_morning_alerts(db, DUE) == 1
    assert await alerts.create_morning_alerts(db, DUE) == 0
    await db.commit()
    row = await db.scalar(select(MessageLog).where(MessageLog.kind == alerts.OWNER_DAY))
    assert row.booking_id is None and row.dedupe_key == f"day:{merchant.id}:2030-01-07"
    assert row.payload["parameters"] == ["Mon, 7 Jan", "1 visit", "0", "10:00 AM"]
    sends = []

    async def rejected(template, _recipient, *parameters, button_value):
        assert template == "owner_day_summary_v1" and button_value is None
        assert parameters == ("Mon, 7 Jan", "1 visit", "0", "10:00 AM")
        return SendResult(False, error_code="132001")

    async def email(_owner, subject, _html, plain, **options):
        sends.append((subject, options["idempotency_key"]))
        assert plain == (f"Good morning. Today at {merchant.business_name}: 1 visit. "
                         "First: 10:00 AM. Open Today: https://app.typein.co/dashboard")
        return len(sends) > 1

    monkeypatch.setattr(alerts, "_send_template", rejected)
    monkeypatch.setattr(alerts, "send_email", email)
    assert await alerts.deliver_owner_alert(row.id) == "email_unconfirmed"
    await db.refresh(row)
    assert row.payload.keys() == {"email"} and row.email_sent_at is None
    assert await alerts.send_fallback(row.id) is True
    assert await alerts.send_fallback(row.id) is None
    assert sends[0] == sends[1] == ("typein: Morning message", f"owner-alert/{row.id}")
    await db.refresh(row)
    assert row.email_sent_at == DUE and row.payload is None


async def test_morning_empty_and_legacy_fallback_expires(db):
    merchant, booking = await fixture(db)
    merchant.onboarding_status = "complete"
    merchant.morning_message_hour = 8
    booking.booking_status = "CANCELLED"
    await db.commit()
    assert await alerts.create_morning_alerts(db, DUE) == 0
    older = DUE - timedelta(hours=24)
    identifier = await alerts.queue_plan_request_alert(db, merchant, merchant.id, older)
    row = await db.get(MessageLog, identifier)
    row.status = "failed"
    await db.flush()
    found = await db.scalar(select(MessageLog.id).where(
        MessageLog.id == identifier, *alerts.fallback_eligible(DUE),
    ))
    assert found is None
