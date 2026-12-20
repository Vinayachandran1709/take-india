"""Pilot operating rules. Synthetic inputs and no provider traffic."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Row

import pytest
from pydantic import ValidationError

from app.api.v1.operations import can_correct, can_retain
from app.api.v1.schedule_exceptions import keep_session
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
def test_change_session(capacity, start, keep):
    plan = Row(
        kind="CHANGE_SESSION",
        start_time=start,
        end_time=12,
        max_capacity=capacity,
        booking_date=NOW.date(),
    )
    batch = Row(id=1, start_time=10, end_time=12, max_capacity=2)
    booked = Row(batch_schedule_id=1, booking_date=NOW.date(), start_time=10, end_time=12)
    assert keep_session(plan, Row(action="create"), batch, [(booked, None)] * 2) is keep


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
    assert can_retain(record)
    for override in [
        {"cancelled_by_customer": False},
        {"retention_disclosed": False},
        {"booking_status": BookingStatus.EXPIRED},
        {"amount_paid": 100},
        {"advance_status": "CLAIMED"},
    ]:
        assert not can_retain(Row(**{**vars(record), **override}))
