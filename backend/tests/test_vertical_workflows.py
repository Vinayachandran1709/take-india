import asyncio
from datetime import UTC, datetime, time
from uuid import uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.dependencies import get_clock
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
    owner.slot_interval_minutes = 60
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

async def test_ninety_minute_appointments_on_half_hour_grid_with_saved_gap(v1_client, db):
    owner = await merchant(db)
    owner.slot_interval_minutes = 30
    owner.buffer_minutes = 15
    offering = await service(db, owner.id, duration=90, advance="0")
    hours = monday_hours(owner.id)
    hours.close_time = time(20)
    db.add(hours)
    await db.commit()

    async def available():
        response = await v1_client.get(lookup(owner), params={
            "service_id": str(offering.id), "date": "2030-01-07",
        })
        assert response.status_code == 200
        return [item["start_time"] for item in response.json()["available_slots"] if item["available"]]

    async def book(start, phone):
        return await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
            str(offering.id), start_time=start, customer_phone=phone,
        ))

    slots = await available()
    assert (len(slots), slots[0], slots[-1]) == (18, "10:00", "18:30")
    assert (await book("10:00", "9900000001")).status_code == 201
    assert (await available())[0] == "12:00"
    assert (await book("14:00", "9900000002")).status_code == 201
    slots = await available()
    assert "12:00" in slots and "12:30" not in slots
    assert (await book("12:30", "9900000003")).status_code == 409
    assert (await book("12:00", "9900000003")).status_code == 201
    saved = list(await db.scalars(select(Booking.buffer_minutes)))
    assert saved == [15, 15, 15]


async def test_customer_notice_across_midnight_and_window_owner_bypass(v1_client, db, monkeypatch):
    from app.api.dependencies import get_current_merchant

    owner = await merchant(db)
    owner.slot_interval_minutes = 30
    owner.min_notice_minutes = 60
    owner.booking_window_days = 14
    offering = await service(db, owner.id, duration=30, advance="0")
    hours = monday_hours(owner.id)
    hours.open_time = time(0)
    hours.close_time = time(2)
    db.add(hours)
    await db.commit()
    now = datetime(2030, 1, 6, 18, tzinfo=UTC)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    params = {"service_id": str(offering.id), "date": "2030-01-07"}

    public = await v1_client.get(lookup(owner), params=params)
    private = await v1_client.get("/api/v1/merchants/me/available-slots", params=params)
    assert public.status_code == private.status_code == 200
    assert public.json()["available_slots"][0]["start_time"] == "00:30"
    assert private.json()["available_slots"][0]["start_time"] == "00:00"
    early = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
        str(offering.id), start_time="00:00",
    ))
    assert early.status_code == 409 and early.json()["error"]["code"] == "TOO_SOON"
    later = {"service_id": str(offering.id), "date": "2030-01-28"}
    assert not (await v1_client.get(lookup(owner), params=later)).json()["available_slots"]
    assert (await v1_client.get("/api/v1/merchants/me/available-slots", params=later)).json()[
        "available_slots"
    ]
    outside = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
        str(offering.id), booking_date=later["date"], start_time="00:30",
    ))
    assert outside.status_code == 409 and outside.json()["error"]["code"] == "TOO_FAR"

async def test_class_listing_and_creation_both_exclude_its_exact_start(v1_client, db, monkeypatch):
    owner = await merchant(db)
    offering = await service(
        db, owner.id, mode=BookingMode.BATCH, advance="0", duration=None, capacity=3,
    )
    schedule = BatchSchedule(
        merchant_id=owner.id, service_id=offering.id, day_of_week=1,
        start_time=time(10), end_time=time(11), max_capacity=3,
    )
    db.add_all([schedule, monday_hours(owner.id)])
    await db.commit()
    now = datetime(2030, 1, 7, 4, 30, tzinfo=UTC)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now)
    listed = await v1_client.get(lookup(owner), params={
        "service_id": str(offering.id), "date": "2030-01-07",
    })
    assert listed.status_code == 200 and listed.json()["available_slots"] == []
    denied = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
        str(offering.id), start_time=None, batch_schedule_id=str(schedule.id),
    ))
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "BATCH_UNAVAILABLE"
