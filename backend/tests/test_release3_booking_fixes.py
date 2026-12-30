"""Release 3, section 2: staff, class changes, offers and repeated saves on real PostgreSQL."""

import asyncio
from datetime import date, time, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.api.dependencies import get_clock, get_current_merchant
from app.models import (
    BatchSchedule,
    Booking,
    ClientPlan,
    ClientPlanService,
    Customer,
    Person,
    PlanBatch,
    PlanOffer,
    PlanOfferService,
)
from app.services.plans import create_plan_link
from app.v1_main import app
from sqlalchemy import func, select

from tests.helpers import assign, merchant, monday_hours, service, staff
from tests.test_booking_engine import booking_payload
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client

ME = "/api/v1/merchants/me"
MONDAY = date(2030, 1, 7)


def sign_in(monkeypatch, owner):
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)


# 2.9


@pytest.mark.parametrize("remove", ["delete", "patch"])
async def test_staff_with_future_bookings_cannot_be_removed(v1_client, db, monkeypatch, remove):
    owner = await merchant(db)
    item = await service(db, owner.id, advance="0")
    asha, ravi = await staff(db, owner.id, "Asha"), await staff(db, owner.id, "Ravi")
    db.add_all([assign(item, asha), assign(item, ravi), monday_hours(owner.id)])
    await db.commit()
    sign_in(monkeypatch, owner)

    async def submit(member):
        if remove == "delete":
            return await v1_client.delete(f"/api/v1/staff/{member.id}")
        return await v1_client.patch(f"/api/v1/staff/{member.id}", json={"is_active": False})

    for hour, phone in ((10, "9000000011"), (12, "9000000012")):
        made = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
            str(item.id), start_time=f"{hour}:00", customer_phone=phone,
            staff_member_id=str(asha.id)))
        assert made.status_code == 201, made.json()
    refused = await submit(asha)
    assert refused.status_code == 409
    error = refused.json()["error"]
    assert error["code"] == "STAFF_HAS_BOOKINGS" and error["details"]["count"] == 2
    assert error["message"] == "Asha has 2 future bookings. Move or cancel them first."
    listed = await v1_client.get(ME + "/bookings", params={
        "period": "all", "future_staff_id": str(asha.id)})
    assert listed.json()["total"] == 2
    await db.refresh(asha)
    assert asha.is_active is True
    assert (await submit(ravi)).status_code in {200, 204}
    for row in await db.scalars(select(Booking)):
        row.booking_status = "CANCELLED"
    await db.commit()
    assert (await submit(asha)).status_code in {200, 204}
    await db.refresh(asha)
    assert asha.is_active is False


# 2.10


async def monthly_student(db, owner, batch, number):
    client = Customer(merchant_id=owner.id, full_name=f"Student {number}",
                      phone_number=f"+91900000010{number}")
    db.add(client)
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=client.id, name=client.full_name)
    db.add(person)
    await db.flush()
    plan = ClientPlan(
        merchant_id=owner.id, customer_id=client.id, person_id=person.id, name="Monthly",
        kind="MONTHLY", months=1, price=Decimal("900"), source="OWNER", status="ACTIVE",
        starts_on=MONDAY,
    )
    db.add(plan)
    await db.flush()
    db.add(PlanBatch(merchant_id=owner.id, client_plan_id=plan.id, batch_schedule_id=batch.id,
                     from_date=MONDAY))


@pytest.mark.parametrize("change", ["student", "booking"])
async def test_class_change_asks_for_a_new_preview_when_seats_changed(
    v1_client, db, monkeypatch, change,
):
    owner = await merchant(db)
    yoga = await service(db, owner.id, mode="BATCH", capacity=5, advance="0")
    batch = BatchSchedule(
        merchant_id=owner.id, service_id=yoga.id, day_of_week=1, start_time=time(10),
        end_time=time(11), max_capacity=5, is_active=True,
    )
    db.add(batch)
    await db.commit()
    sign_in(monkeypatch, owner)

    async def book(phone):
        made = await v1_client.post("/api/v1/bookings/initiate", json={
            "service_id": str(yoga.id), "booking_date": "2030-01-07",
            "batch_schedule_id": str(batch.id), "customer_name": "Class Client",
            "customer_phone": phone})
        assert made.status_code == 201, made.json()

    await book("9000000021")
    operation = {"action": "create", "request_id": str(uuid4()), "draft": {
        "kind": "CHANGE_SESSION", "booking_date": "2030-01-07",
        "batch_schedule_id": str(batch.id), "max_capacity": 1}}
    preview = (await v1_client.post(
        ME + "/schedule-exceptions/preview", json=operation)).json()
    assert preview["keep_bookings"] is True
    if change == "student":
        await monthly_student(db, owner, batch, 1)
        await db.commit()
    else:
        await book("9000000022")
    body = {"operation": operation, "preview_hash": preview["preview_hash"],
            "confirm_cancellations": True}
    stale = await v1_client.post(ME + "/schedule-exceptions/confirm", json=body)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_PREVIEW"
    statuses = set(await db.scalars(select(Booking.booking_status)))
    assert statuses == {"CONFIRMED"}
    again = (await v1_client.post(ME + "/schedule-exceptions/preview", json=operation)).json()
    assert again["keep_bookings"] is False
    done = await v1_client.post(ME + "/schedule-exceptions/confirm", json={
        **body, "preview_hash": again["preview_hash"]})
    assert done.status_code == 200, done.json()


# 2.11


@pytest.mark.parametrize("route", ["booking", "plan"])
async def test_public_request_cannot_turn_offers_on_again(v1_client, db, monkeypatch, route):
    owner = await merchant(db)
    item = await service(db, owner.id, advance="0")
    offer = PlanOffer(merchant_id=owner.id, name="Ten visits", kind="SESSIONS", sessions=10,
                      valid_days=60, price=Decimal("900"), sort_order=0)
    stopped, new = (Customer(
        merchant_id=owner.id, full_name=name, phone_number=phone,
        offers_opt_in_at=since, offers_opt_out_at=until,
    ) for name, phone, since, until in (
        ("Stopped Client", "+919000000031", NOW - timedelta(days=9), NOW - timedelta(days=1)),
        ("New Client", "+919000000032", None, None),
    ))
    db.add_all([offer, stopped, new, monday_hours(owner.id)])
    await db.flush()
    db.add(PlanOfferService(merchant_id=owner.id, plan_offer_id=offer.id, service_id=item.id))
    await db.commit()
    sign_in(monkeypatch, owner)
    for client, hour in ((stopped, 10), (new, 12)):
        if route == "booking":
            made = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
                str(item.id), start_time=f"{hour}:00", customer_name=client.full_name,
                customer_phone=client.phone_number, offers_consent=True))
        else:
            made = await v1_client.post(f"/api/v1/storefront/{owner.slug}/plans/{offer.id}", json={
                "customer_name": client.full_name, "customer_phone": client.phone_number,
                "starts_on": "2030-01-07", "offers_consent": True})
        assert made.status_code == 201, made.json()
        await db.refresh(client)
    assert stopped.offers_opt_out_at == NOW - timedelta(days=1)
    assert new.offers_opt_in_at == NOW and new.offers_opt_out_at is None
    profile = (await v1_client.get(f"{ME}/clients/{stopped.id}")).json()
    assert profile["offers_allowed"] is False


# 2.12


async def test_repeated_plan_booking_creates_one_booking(v1_client, db, monkeypatch):
    owner = await merchant(db)
    item = await service(db, owner.id, advance="0")
    client = Customer(merchant_id=owner.id, full_name="Plan Client",
                      phone_number="+919000000041")
    db.add_all([client, monday_hours(owner.id)])
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=client.id, name="Plan Client")
    db.add(person)
    await db.flush()
    plan = ClientPlan(
        merchant_id=owner.id, customer_id=client.id, person_id=person.id, name="Ten visits",
        kind="SESSIONS", sessions=10, sessions_total=10, valid_days=60, price=Decimal("900"),
        source="OWNER", status="ACTIVE", starts_on=MONDAY, ends_on=date(2030, 3, 1),
    )
    db.add(plan)
    await db.flush()
    db.add(ClientPlanService(merchant_id=owner.id, client_plan_id=plan.id, service_id=item.id))
    token = create_plan_link(db, plan)
    owner.public_booking_limit = 3
    await db.commit()
    sign_in(monkeypatch, owner)
    body = {"token": token, "service_id": str(item.id), "booking_date": "2030-01-07",
            "start_time": "10:00", "request_id": str(uuid4())}
    replies = await asyncio.gather(*(
        v1_client.post("/api/v1/plans/book", json=body) for _ in range(2)))
    replies.append(await v1_client.post("/api/v1/plans/book", json=body))
    assert [reply.status_code for reply in replies] == [201, 201, 201], replies[1].json()
    assert len({reply.json()["booking_reference"] for reply in replies}) == 1
    assert await db.scalar(select(func.count(Booking.id))) == 1
    # Every reply carries a private link that works.
    for reply in replies:
        page = await v1_client.get("/api/v1/manage/" + reply.json()["management_token"])
        assert page.status_code == 200
    changed = await v1_client.post("/api/v1/plans/book", json={**body, "start_time": "12:00"})
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "REQUEST_CONFLICT"
    # Bookings with a request id still count for the public limit of three a day.
    for hour, status in (("12:00", 201), ("14:00", 201), ("16:00", 429)):
        reply = await v1_client.post("/api/v1/plans/book", json={
            **body, "start_time": hour, "request_id": str(uuid4())})
        assert reply.status_code == status, reply.json()
