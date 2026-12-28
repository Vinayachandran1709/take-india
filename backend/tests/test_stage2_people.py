"""Stage 2 household identities and seat requests through the guarded API."""

import asyncio
from datetime import time

from sqlalchemy import func, select

from app.api.dependencies import get_clock
from app.models import BatchSchedule, Booking, BookingGuest, Customer, Person
from app.models.enums import BookingMode
from app.v1_main import app
from tests.helpers import merchant, monday_hours, service
from tests.test_booking_engine import booking_payload
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client


async def test_family_keeps_saved_client_name_and_multiplies_class_amount(v1_client, db):
    owner = await merchant(db)
    owner.upi_id = "example@upi"
    owner.upi_payee_name = "Example Studio"
    lesson = await service(
        db, owner.id, mode=BookingMode.BATCH, price="250", advance="100", capacity=3,
    )
    existing = Customer(
        merchant_id=owner.id, full_name="Saved Client", phone_number="+919876543211",
    )
    schedule = BatchSchedule(
        merchant_id=owner.id, service_id=lesson.id, day_of_week=1,
        start_time=time(13), end_time=time(14), max_capacity=3,
    )
    db.add_all([existing, schedule, monday_hours(owner.id)])
    await db.commit()
    payload = booking_payload(str(lesson.id), start_time=None, batch_schedule_id=str(schedule.id))
    response = await v1_client.post("/api/v1/bookings/initiate", json={
        **payload, "customer_name": "Submitted Name", "for_other_name": "First Person",
        "seat_count": 2, "attendee_names": ["First Person", "Second Person"],
    })
    assert response.status_code == 201, response.json()
    assert response.json()["seats"] == 2 and response.json()["amount_to_pay"] == "200.00"
    booking = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    assert str(booking.total_amount) == "500.00"
    assert booking.customer_display_name == "Submitted Name"
    await db.refresh(existing)
    assert existing.full_name == "Saved Client"
    person = await db.get(Person, booking.person_id)
    assert person.name == "First Person" and person.customer_id == existing.id
    guests = list(await db.scalars(select(BookingGuest.name).where(
        BookingGuest.booking_id == booking.id,
    ).order_by(BookingGuest.sort_order)))
    assert guests == ["First Person", "Second Person"]
    details = await v1_client.get("/api/v1/manage/" + response.json()["management_token"])
    assert details.json()["seats"] == 2
    slots = await v1_client.get(f"/api/v1/storefront/{owner.slug}/available-slots", params={
        "service_id": str(lesson.id), "date": "2030-01-07",
    })
    assert slots.json()["available_slots"][0]["remaining_capacity"] == 1

    async def reserve(phone):
        return await v1_client.post("/api/v1/bookings/initiate", json={
            **payload, "customer_phone": phone,
        })

    contenders = await asyncio.gather(reserve("+919000000011"), reserve("+919000000022"))
    assert sorted(result.status_code for result in contenders) == [201, 409]
    assert await db.scalar(select(func.sum(Booking.seats)).where(
        Booking.merchant_id == owner.id, Booking.batch_schedule_id == schedule.id,
    )) == 3


async def test_public_booking_does_not_tell_known_and_new_phones_apart(v1_client, db):
    owner = await merchant(db)
    lesson = await service(db, owner.id, mode=BookingMode.BATCH, capacity=3, advance="0")
    saved = Customer(merchant_id=owner.id, full_name="Saved Client", phone_number="+919000000011")
    session = BatchSchedule(
        merchant_id=owner.id, service_id=lesson.id, day_of_week=1,
        start_time=time(13), end_time=time(14), max_capacity=3,
    )
    db.add_all([saved, session, monday_hours(owner.id)])
    await db.commit()
    payload = booking_payload(str(lesson.id), start_time=None, batch_schedule_id=str(session.id))
    answers = []
    for phone in ("+919000000011", "+919000000022"):
        response = await v1_client.post("/api/v1/bookings/initiate", json={
            **payload, "customer_phone": phone, "customer_name": "Submitted Name",
        })
        assert response.status_code == 201
        answers.append(response.json())
    for field in ("booking_reference", "public_booking_token", "management_token", "server_now"):
        for answer in answers:
            answer.pop(field)
    assert answers[0] == answers[1]
    assert answers[0]["owner_booking_id"] is None
    await db.refresh(saved)
    assert saved.full_name == "Saved Client"


async def test_only_two_claimed_advances_can_wait_for_the_same_client(v1_client, db, monkeypatch):
    owner = await merchant(db)
    owner.upi_id = "synthetic@upi"
    owner.upi_payee_name = "Synthetic Studio"
    appointments = await service(db, owner.id, price="100", advance="25")
    db.add(monday_hours(owner.id))
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)

    for hour in ("10:00", "11:00"):
        held = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
            str(appointments.id), start_time=hour,
        ))
        assert held.status_code == 201
        token = held.json()["management_token"]
        claimed = await v1_client.post(f"/api/v1/manage/{token}/payment-claim", json={})
        assert claimed.status_code == 200
        assert claimed.json()["booking_status"] == "PAYMENT_UNDER_REVIEW"

    refused = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
        str(appointments.id), start_time="12:00",
    ))
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "CLAIM_LIMIT"
    assert await db.scalar(select(func.count(Booking.id)).where(
        Booking.merchant_id == owner.id,
    )) == 2
