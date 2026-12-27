"""Pilot operating rules. Synthetic inputs and no provider traffic."""

from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace as Row

import pytest
from pydantic import ValidationError

from app.api.v1.operations import can_correct, can_retain
from app.api.v1.schedule_exceptions import keep_session
from app.core.exceptions import AppError
from app.models.enums import BookingStatus
from app.schemas.api import MerchantUpdate
from app.services.redirect_reply import eligible

NOW = datetime(2030, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("minutes,allowed", [(0, True), (1439, True), (1440, False), (-1, False)])
def test_correction_and_user_window(minutes, allowed):
    at = NOW - timedelta(minutes=minutes)
    row = Row(booking_status=BookingStatus.NO_SHOW, attendance_marked_at=at)
    assert can_correct(row, NOW) is allowed
    assert bool(inbound(timestamp=str(int(at.timestamp())))) is allowed


def inbound(**overrides):
    phone = "919000000001"
    return eligible(
        {"id": "account"},
        {"field": "messages"},
        {
            "metadata": {"phone_number_id": "sender"},
            "contacts": [{"wa_id": phone}],
            "messaging_product": "whatsapp",
        },
        {
            "id": "synthetic",
            "timestamp": str(int(NOW.timestamp())),
            "type": "text",
            "from": phone,
            **overrides,
        },
        Row(
            whatsapp_phone_number_id="sender",
            whatsapp_business_account_id="account",
            whatsapp_api_token=True,
        ),
        NOW,
    )


@pytest.mark.parametrize(
    "event",
    [
        {"echo": True},
        {"is_echo": True},
        {"type": "system"},
        {"type": "status"},
        {"from": "another"},
        {"timestamp": "invalid"},
        {"type": "reaction"},
    ],
)
def test_non_user_event_is_silent(event):
    assert inbound(**event) is None


@pytest.mark.parametrize(
    "url",
    [
        "https://maps.app.goo.gl/sample",
        "https://www.google.com/maps/place/Studio",
        "https://goo.gl/maps/sample",
    ],
)
def test_maps(url):
    assert MerchantUpdate(maps_url=url).maps_url == url
    with pytest.raises(ValidationError):
        MerchantUpdate(maps_url="https://maps.app.goo.gl.example.org/sample")


@pytest.mark.parametrize(
    "capacity,start,keep", [(2, 10, True), (3, 10, True), (1, 10, False), (2, 11, False)]
)
async def test_change_session(capacity, start, keep, monkeypatch):
    plan = Row(
        kind="CHANGE_SESSION",
        start_time=start,
        end_time=12,
        max_capacity=capacity,
        booking_date=NOW.date(),
    )
    batch = Row(id=1, start_time=10, end_time=12, max_capacity=2)
    booked = Row(batch_schedule_id=1, booking_date=NOW.date(), start_time=10, end_time=12)
    db, merchant = object(), Row(id=1)

    async def occupied(session, merchant_id, schedules, day, now):
        assert session is db and merchant_id == merchant.id
        assert set(schedules) == {batch.id} and day == NOW.date() and now == NOW
        return {batch.id: (2, 0)}

    monkeypatch.setattr("app.api.v1.schedule_exceptions.class_seat_counts", occupied)
    result = await keep_session(db, merchant, plan, Row(action="create"), batch,
                                [(booked, None)] * 2, NOW)
    assert result is keep


def test_retain_requires_customer_and_disclosure():
    record = Row(
        booking_status=BookingStatus.CANCELLED,
        refund_due=True,
        cancelled_by_customer=True,
        retention_disclosed=True,
        advance_status="RECEIVED",
        amount_paid=25,
        amount_to_pay=25,
    )
    assert can_retain(record, "Asia/Kolkata")
    for override in [
        {"cancelled_by_customer": False},
        {"retention_disclosed": False},
        {"booking_status": BookingStatus.EXPIRED},
        {"amount_paid": 100},
        {"advance_status": "CLAIMED"},
    ]:
        assert not can_retain(Row(**{**vars(record), **override}), "Asia/Kolkata")


@pytest.mark.parametrize("preference,requested", [(False, None), (True, 7), (None, 7)])
async def test_reschedule_preserves_explicit_and_legacy_staff(monkeypatch, preference, requested):
    from datetime import time
    from unittest.mock import AsyncMock

    from app.services import booking_changes as moves

    hours = Row(is_closed=False, open_time=time(10), close_time=time(20))
    monkeypatch.setattr(moves, "require_open_day", AsyncMock())
    monkeypatch.setattr(moves, "operating_hour_for", AsyncMock(return_value=hours))
    choose = AsyncMock(return_value=requested or 8)
    monkeypatch.setattr(moves, "appointment_resource", choose)
    booking = Row(id=8, duration_minutes=60, staff_requested=preference, staff_member_id=7,
                  batch_schedule_id=None, client_plan_id=None)
    await moves.move_booking(
        None,
        booking,
        Row(is_active=True, duration_minutes=30, booking_mode="APPOINTMENT"),
        Row(id=1, timezone="Asia/Kolkata"),
        Row(new_booking_date=NOW.date() + timedelta(days=1), new_start_time=time(11)),
        NOW,
        customer=True,
    )
    assert choose.await_args.kwargs["requested_staff_id"] == requested
    assert booking.staff_member_id == (requested or 8)
    assert booking.end_time == time(12)

async def test_legacy_custom_order_manage_slots_preserve_saved_duration(monkeypatch):
    from datetime import date, time
    from unittest.mock import AsyncMock

    from app.services import availability_service as availability

    monkeypatch.setattr(availability, "get_availability", AsyncMock(return_value=([
        {"start_time": "10:00", "end_time": "10:30", "available": True},
        {"start_time": "13:00", "end_time": "16:00", "available": True},
    ], None)))
    merchant = Row(timezone="Asia/Kolkata")
    booking = Row(booking_date=date(2030, 1, 7), start_time=time(10), end_time=time(11))
    rows = await availability.booking_move_availability(
        None, merchant, Row(booking_mode="CUSTOM_ORDER"), booking, NOW.date(), NOW, customer=True,
    )
    assert rows == [{
        "start_time": "13:00", "end_time": "16:00", "available": True,
        "latest_start_time": "15:00",
    }]

async def test_initial_legacy_request_rejects_current_minute_and_accepts_future_lead(monkeypatch):
    from app.services import booking_service

    async def hours(*args):
        return Row(is_closed=False, open_time=time(5), close_time=time(20))

    monkeypatch.setattr(booking_service, "operating_hour_for", hours)
    owner = Row(id=1, timezone="Asia/Kolkata")
    service = Row(prep_lead_time_hours=0)
    payload = Row(booking_date=NOW.date(), start_time=time(5, 30), end_time=time(6, 30),
                  batch_schedule_id=None)
    with pytest.raises(AppError) as failed:
        await booking_service.custom_order_values(None, owner, service, payload, NOW)
    assert failed.value.code == "LEAD_TIME_REQUIRED"

    service.prep_lead_time_hours = 1
    payload.start_time, payload.end_time = time(6, 30), time(7, 30)
    start, end, _, _ = await booking_service.custom_order_values(None, owner, service, payload, NOW)
    assert (start, end) == (time(6, 30), time(7, 30))
