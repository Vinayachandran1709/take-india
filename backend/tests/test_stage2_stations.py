"""Station capacity and closures under the same local booking transaction."""

import asyncio
from datetime import time
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking
from app.services.availability_service import station_peak
from app.v1_main import app
from tests.helpers import assign, merchant, monday_hours, service, staff
from tests.test_booking_engine import booking_payload
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client


def test_station_peak_does_not_count_back_to_back_appointments_as_two():
    rows = [
        SimpleNamespace(start_time=time(10), end_time=time(11), buffer_minutes=0),
        SimpleNamespace(start_time=time(11), end_time=time(12), buffer_minutes=0),
    ]
    assert station_peak(rows, time(10, 30), time(11, 30)) == 1
    rows[0].buffer_minutes = 5
    assert station_peak(rows, time(10, 30), time(11, 30)) == 2
    assert station_peak(rows, time(12), time(13)) == 0


async def test_one_station_blocks_concurrent_different_staff_but_hours_keep_booking(
    v1_client, db, monkeypatch,
):
    owner = await merchant(db)
    owner.station_limit = 1
    offering = await service(db, owner.id, advance="0")
    first = await staff(db, owner.id, "First staff")
    second = await staff(db, owner.id, "Second staff")
    db.add_all([monday_hours(owner.id), assign(offering, first), assign(offering, second)])
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)

    async def book(member, phone):
        return await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
            str(offering.id), staff_member_id=str(member.id), customer_phone=phone,
            start_time="14:00",
        ))

    results = await asyncio.gather(book(first, "9000000001"), book(second, "9000000002"))
    assert sorted(result.status_code for result in results) == [201, 409]
    denied = next(result for result in results if result.status_code == 409)
    assert denied.json()["error"]["message"] == "All 1 places are taken at this time."
    hours = {
        "action": "create", "request_id": str(uuid4()),
        "draft": {"kind": "BLOCK_HOURS", "booking_date": "2030-01-07",
                  "start_time": "14:00", "end_time": "16:00"},
    }
    base = "/api/v1/merchants/me/schedule-exceptions"
    review = await v1_client.post(base + "/preview", json=hours)
    assert review.status_code == 200, review.json()
    assert review.json()["keep_bookings"] is True and len(review.json()["affected"]) == 1
    changed = await v1_client.post(base + "/confirm", json={
        "operation": hours, "preview_hash": review.json()["preview_hash"],
        "confirm_cancellations": True,
    })
    assert changed.status_code == 200, changed.json()
    booking = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    assert booking.booking_status == "CONFIRMED"
    rejected = await v1_client.post("/api/v1/bookings/manual", json=booking_payload(
        str(offering.id), start_time="15:00", any_time=True,
    ))
    assert rejected.status_code == 409
