"""Exercise plan terms, owner billing and a private ₹0 booking locally."""

import asyncio
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking, Customer, MoneyEntry, Person, PlanDue
from app.services.plans import month_end
from app.v1_main import app
from tests.helpers import merchant, monday_hours, service
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client


@pytest.mark.parametrize(("starts_on", "months", "paid_till"), [
    (date(2030, 1, 28), 1, date(2030, 2, 27)),
    (date(2032, 1, 29), 1, date(2032, 2, 28)),
    (date(2031, 12, 31), 1, date(2032, 1, 30)),
    (date(2031, 10, 31), 3, date(2032, 1, 30)),
    (date(2030, 8, 31), 6, date(2031, 2, 27)),
    (date(2032, 2, 29), 12, date(2033, 2, 27)),
])
def test_monthly_period_for_supported_billing_intervals(starts_on, months, paid_till):
    assert month_end(starts_on, months) == paid_till


def test_monthly_period_keeps_the_original_day_after_short_months():
    begins = date(2030, 1, 31)
    first = month_end(begins, 1)
    assert first == date(2030, 2, 27)
    assert month_end(begins, 1, first) == date(2030, 3, 30)


async def test_plan_purchase_and_private_booking_do_not_consume_money_twice(
    v1_client,
    db,
    monkeypatch,
):
    owner = await merchant(db)
    offering = await service(db, owner.id, advance="0")
    customer = Customer(
        merchant_id=owner.id, full_name="Plan Client", phone_number="+919000000003"
    )
    db.add_all([customer, monday_hours(owner.id)])
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=customer.id, name="Plan Client")
    db.add(person)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    api = "/api/v1/merchants/me"
    offered = {
        "name": "Sample sessions",
        "kind": "SESSIONS",
        "price": "329.50",
        "sessions": 1,
        "valid_days": 30,
        "service_ids": [str(offering.id)],
        "request_id": str(uuid4()),
    }
    candidates = await asyncio.gather(*(
        v1_client.post(api + "/plan-offers", json=offered) for _ in range(2)
    ))
    offer = candidates[0]
    assert all(row.status_code == 201 for row in candidates)
    assert candidates[1].json() == offer.json()
    assert len((await v1_client.get(api + "/plan-offers")).json()) == 1
    payload = {
        "offer_id": offer.json()["id"],
        "person_id": str(person.id),
        "starts_on": "2030-01-07",
        "request_id": str(uuid4()),
        "payment": {"amount": "329.50", "method": "CASH", "request_id": str(uuid4())},
    }
    first = await v1_client.post(api + "/plans", json=payload)
    assert first.status_code == 201, first.json()
    assert (await v1_client.post(api + "/plans", json=payload)).json() == first.json()
    plan_path = api + "/plans/" + first.json()["id"]
    link = await v1_client.post(plan_path + "/link")
    assert link.status_code == 200, link.json()
    secret = link.json()["url"].rsplit("/", 1)[1]
    private = await v1_client.get("/api/v1/plans/" + secret)
    assert private.status_code == 200 and private.headers["Referrer-Policy"] == "no-referrer"
    assert private.json()["sessions_left"] == 1 and private.json()["free_to_book"] == 1
    booking = {
        "token": secret,
        "service_id": str(offering.id),
        "booking_date": "2030-01-07",
        "start_time": "10:00",
    }
    contenders = await asyncio.gather(
        v1_client.post("/api/v1/plans/book", json=booking),
        v1_client.post("/api/v1/plans/book", json={**booking, "start_time": "12:00"}),
    )
    assert sorted(result.status_code for result in contenders) == [201, 409]
    result = next(result for result in contenders if result.status_code == 201)
    failure = next(result for result in contenders if result.status_code == 409)
    assert failure.json()["error"]["code"] == "NO_SESSIONS"
    assert result.json()["amount_to_pay"] == "0.00"
    blocked = await v1_client.post(
        "/api/v1/plans/book", json={**booking, "start_time": "16:00"}
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "NO_SESSIONS"
    assert await db.scalar(select(func.count(MoneyEntry.id))) == 1
    saved = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    assert saved.source == "PLAN" and saved.client_plan_id is not None
    move = f"{api}/bookings/{saved.id}/reschedule"
    accepted = await v1_client.post(move, json={
        "new_booking_date": "2030-01-07", "new_start_time": "14:00", "customer_agreed": True,
    })
    assert accepted.status_code == 200
    expired = await v1_client.post(move, json={
        "new_booking_date": "2030-02-11", "new_start_time": "14:00", "customer_agreed": True,
    })
    assert expired.status_code == 409 and expired.json()["error"]["code"] == "NO_SESSIONS"
    await db.refresh(saved)
    assert saved.booking_date == date(2030, 1, 7) and saved.start_time.hour == 14

async def test_today_reviews_the_specific_plan_claim(v1_client, db, monkeypatch):
    owner = await merchant(db)
    other = await merchant(db, slug="plan-tenant-other", email="plan-tenant-other@example.invalid")
    client = Customer(merchant_id=owner.id, full_name="Plan Client", phone_number="+919000000003")
    db.add(client)
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=client.id, name="Plan Client")
    db.add(person)
    await db.commit()
    active = owner
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: active)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    api = "/api/v1/merchants/me"
    service_row = await service(db, owner.id, advance="0")
    await db.commit()
    offer = await v1_client.post(api + "/plan-offers", json={
        "name": "Monthly plan", "kind": "MONTHLY", "price": "125", "months": 1,
        "service_ids": [str(service_row.id)],
    })
    assert offer.status_code == 201
    created = await v1_client.post(api + "/plans", json={
        "offer_id": offer.json()["id"], "person_id": str(person.id), "starts_on": "2030-01-07",
        "request_id": str(uuid4()),
        "payment": {"amount": "125", "method": "UPI", "request_id": str(uuid4())},
    })
    assert created.status_code == 201
    plan_id = UUID(created.json()["id"])
    older = PlanDue(merchant_id=owner.id, client_plan_id=plan_id, amount=Decimal("125"),
                    status="CLAIMED", reference="SYNTHETIC-OLDER", claimed_at=NOW)
    newer = PlanDue(merchant_id=owner.id, client_plan_id=plan_id, amount=Decimal("125"),
                    status="CLAIMED", reference="SYNTHETIC-NEWER",
                    claimed_at=NOW + timedelta(minutes=1))
    db.add_all([older, newer])
    await db.commit()

    card = (await v1_client.get(api + "/today")).json()["attention"][0]
    assert card["kind"] == "plan_payment" and card["due_id"] == str(older.id)
    decision = f"{api}/plans/{plan_id}/decision"
    accepted = {"due_id": card["due_id"], "action": "RECEIVED"}
    active = other
    assert (await v1_client.post(decision, json=accepted)).status_code == 404
    active = owner
    assert (await v1_client.post(decision, json=accepted)).status_code == 200
    assert (await v1_client.post(decision, json=accepted)).status_code == 200
    opposite = await v1_client.post(decision, json={**accepted, "action": "NOT_RECEIVED"})
    assert opposite.status_code == 409
    await db.refresh(older)
    await db.refresh(newer)
    assert older.status == "RECEIVED" and newer.status == "CLAIMED"
    assert (await v1_client.post(decision, json={
        "due_id": str(newer.id), "action": "NOT_RECEIVED",
    })).status_code == 200
    await db.refresh(newer)
    assert newer.status == "NOT_RECEIVED"
    assert await db.scalar(select(func.count(MoneyEntry.id)).where(
        MoneyEntry.merchant_id == owner.id, MoneyEntry.client_plan_id == plan_id,
    )) == 2

async def test_imported_monthly_receipt_override_renewal_and_void(v1_client, db, monkeypatch):
    from app.models import ClientPlan

    owner = await merchant(db)
    client = Customer(
        merchant_id=owner.id, full_name="Monthly Client", phone_number="+919000000003",
    )
    db.add(client)
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=client.id, name="Monthly Client")
    db.add(person)
    await db.flush()
    plan = ClientPlan(
        merchant_id=owner.id, customer_id=client.id, person_id=person.id,
        name="Monthly plan", kind="MONTHLY", months=1, price=Decimal("125"),
        source="IMPORT", status="ACTIVE", starts_on=date(2026, 12, 28),
        paid_till=date(2026, 12, 31),
    )
    db.add(plan)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    now = [NOW]
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now[0])
    path = f"/api/v1/merchants/me/plans/{plan.id}"

    async def receive(expected, override=None):
        now[0] += timedelta(minutes=1)
        payment = {"amount": "125", "method": "CASH", "request_id": str(uuid4())}
        if override:
            payment["covers_till"] = override
        reply = await v1_client.post(path + "/decision", json={
            "action": "RECEIVED", "payment": payment,
        })
        assert reply.status_code == 200
        await db.refresh(plan)
        assert plan.paid_till == date.fromisoformat(expected)

    await receive("2027-01-31")
    await receive("2027-02-09", "2027-02-09")
    await receive("2027-03-09")
    receipt = await db.scalar(select(MoneyEntry).where(MoneyEntry.client_plan_id == plan.id)
                              .order_by(MoneyEntry.created_at.desc()).limit(1))
    response = await v1_client.post(f"{path}/money/{receipt.id}/void")
    assert response.status_code == 200
    await db.refresh(plan)
    assert plan.paid_till == date(2027, 2, 9)
