import asyncio
from datetime import time
from uuid import uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.dependencies import get_clock
from app.api.v1 import confirmed_bookings
from app.core import booking_limits
from app.core.auth_limits import AuthRateLimiter
from app.core.database import get_db
from app.models import BatchSchedule, Booking
from app.models.enums import BookingMode
from app.services.turnstile import get_turnstile_verifier
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.helpers import assign, merchant, monday_hours, service, staff
from tests.test_booking_engine import booking_payload


@pytest_asyncio.fixture
async def v1_client(session_maker, monkeypatch):
    async def database():
        async with session_maker() as session:
            yield session

    async def verification(*_):
        return None

    async def no_delivery(*_, **__):
        return None

    monkeypatch.setattr(confirmed_bookings, "enqueue_confirmation", no_delivery)
    monkeypatch.setattr(booking_limits, "creation_limiter", AuthRateLimiter())
    app.dependency_overrides.update(
        {
            get_db: database,
            get_clock: lambda: lambda: FIXED_NOW,
            get_turnstile_verifier: lambda: verification,
        }
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def lookup(owner):
    return f"/api/v1/storefront/{owner.slug}/available-slots"


async def test_split_hours_shift_and_break_enforced_at_submission(v1_client, db):
    owner = await merchant(db)
    offering = await service(db, owner.id, advance="0")
    staffer = await staff(db, owner.id, "Stylist")
    staffer.weekly_hours = {
        "1": [
            {"start": "10:00", "end": "11:00"},
            {"start": "16:00", "end": "18:00"},
        ]
    }
    hours = monday_hours(owner.id)
    hours.close_time = time(13)
    hours.additional_windows = [{"start": "15:00", "end": "18:00"}]
    db.add_all([hours, assign(offering, staffer)])
    await db.commit()
    result = await v1_client.get(
        lookup(owner),
        params={
            "service_id": str(offering.id),
            "date": "2030-01-07",
        },
    )
    assert result.status_code == 200
    assert [s["start_time"] for s in result.json()["available_slots"] if s["available"]] == [
        "10:00",
        "16:00",
        "17:00",
    ]
    for start in ("11:00", "14:00", "15:00"):
        denied = await v1_client.post(
            "/api/v1/bookings/initiate",
            json=booking_payload(
                str(offering.id),
                start_time=start,
            ),
        )
        assert denied.status_code == 409
    booked = await v1_client.post(
        "/api/v1/bookings/initiate",
        json=booking_payload(
            str(offering.id),
            start_time="16:00",
        ),
    )
    assert booked.status_code == 201
    assert booked.json()["booking_status"] == "CONFIRMED"


async def test_options_quote_staff_intersection_snapshot_and_stale_price(v1_client, db):
    owner = await merchant(db)
    first = await service(db, owner.id, advance="0", title="Cut")
    extra = await service(db, owner.id, price="300", advance="0", duration=15, title="Wash")
    common = await staff(db, owner.id, "Common")
    single = await staff(db, owner.id, "Cut only")
    variant, art = str(uuid4()), str(uuid4())
    first.appointment_options = {
        "allow_combination": True,
        "variants": [{"id": variant, "label": "Long", "price": "1800.00", "minutes": 75}],
        "add_ons": [{"id": art, "label": "Treatment", "price": "200.00", "minutes": 15}],
    }
    extra.appointment_options = {"allow_combination": True}
    db.add_all(
        [
            monday_hours(owner.id),
            assign(first, common),
            assign(first, single),
            assign(extra, common),
        ]
    )
    await db.commit()
    selections = {
        "variant_id": variant,
        "add_on_ids": [art],
        "additional_service_ids": [str(extra.id)],
    }
    slots = await v1_client.get(
        lookup(owner),
        params={
            "service_id": str(first.id),
            "date": "2030-01-07",
            **selections,
        },
    )
    assert slots.status_code == 200
    quote = slots.json()["appointment_total"]
    assert quote["duration_minutes"] == 105
    assert quote["total_price"] == "2300.00"
    assert slots.json()["available_slots"][0]["available_staff"] == [
        {"id": str(common.id), "name": common.name},
    ]
    payload = booking_payload(str(first.id), appointment=selections, expected_appointment=quote)
    stale = await v1_client.post(
        "/api/v1/bookings/initiate",
        json={
            **payload,
            "expected_appointment": {**quote, "total_price": "3.00"},
        },
    )
    assert stale.status_code == 409
    denied = await v1_client.post(
        "/api/v1/bookings/initiate",
        json={
            **payload,
            "staff_member_id": str(single.id),
        },
    )
    assert denied.status_code == 409
    done = await v1_client.post("/api/v1/bookings/initiate", json=payload)
    assert done.status_code == 201
    assert done.json()["end_time"] == "11:45:00"
    first.title = "Changed title"
    first.appointment_options = None
    await db.commit()
    saved = await db.scalar(select(Booking))
    assert saved.duration_minutes == 105
    assert [item["label"] for item in saved.appointment_items] == [
        "Cut · Long",
        "Treatment",
        "Wash",
    ]
    assert saved.staff_member_id == common.id


async def test_trial_and_paid_seats_share_capacity_under_concurrency(v1_client, db):
    owner = await merchant(db)
    offering = await service(
        db, owner.id, mode=BookingMode.BATCH, advance="0", duration=None, capacity=2
    )
    offering.demo_seats_per_session = 1
    schedule = BatchSchedule(
        merchant_id=owner.id,
        service_id=offering.id,
        day_of_week=1,
        start_time=time(10),
        end_time=time(11),
        max_capacity=2,
        is_active=True,
    )
    db.add(schedule)
    await db.commit()
    shared = {"start_time": None, "batch_schedule_id": str(schedule.id)}
    trials = await asyncio.gather(
        *(
            v1_client.post(
                "/api/v1/bookings/initiate",
                json=booking_payload(
                    str(offering.id),
                    **shared,
                    use_demo_seat=True,
                    customer_phone=f"98765432{n:02d}",
                ),
            )
            for n in (10, 11)
        )
    )
    assert sorted(result.status_code for result in trials) == [201, 409]
    charged = await v1_client.post(
        "/api/v1/bookings/initiate",
        json=booking_payload(
            str(offering.id),
            **shared,
            customer_phone="9876543212",
        ),
    )
    assert charged.status_code == 201
    extra = await v1_client.post(
        "/api/v1/bookings/initiate",
        json=booking_payload(
            str(offering.id),
            **shared,
            customer_phone="9876543213",
        ),
    )
    assert extra.status_code == 409
    saved = (await db.scalars(select(Booking).order_by(Booking.is_demo))).all()
    assert [item.is_demo for item in saved] == [False, True]
    assert [int(item.total_amount) for item in saved] == [1500, 0]
