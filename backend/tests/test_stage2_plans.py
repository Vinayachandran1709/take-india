"""Exercise plan terms, owner billing and a private ₹0 booking locally."""

from datetime import date
from uuid import uuid4

from sqlalchemy import func, select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking, Customer, MoneyEntry, Person
from app.services.plans import month_end
from app.v1_main import app
from tests.helpers import merchant, monday_hours, service
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client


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
    offer = await v1_client.post(
        api + "/plan-offers",
        json={
            "name": "Sample sessions",
            "kind": "SESSIONS",
            "price": "329.50",
            "sessions": 1,
            "valid_days": 30,
            "service_ids": [str(offering.id)],
        },
    )
    assert offer.status_code == 201, offer.json()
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
    result = await v1_client.post("/api/v1/plans/book", json=booking)
    assert result.status_code == 201, result.json()
    assert result.json()["amount_to_pay"] == "0.00"
    blocked = await v1_client.post(
        "/api/v1/plans/book", json={**booking, "start_time": "12:00"}
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "NO_SESSIONS"
    assert await db.scalar(select(func.count(MoneyEntry.id))) == 1
    saved = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    assert saved.source == "PLAN" and saved.client_plan_id is not None
