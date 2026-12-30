"""Release 3, sections 5 and 6, on real PostgreSQL."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.api.dependencies import get_clock, get_current_merchant
from app.jobs import manual_access
from app.jobs.data_deletion import erase_merchant, qualifies_for_retirement
from app.models import ClientPlan, Customer, ManualAccessRecord, Merchant, Person
from app.services.billing_service import billing_summary
from app.services.trial_reminders import candidate_query
from app.v1_main import app
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client

ROOT = "/api/v1/merchants/me"


@pytest.fixture
async def owner(db, monkeypatch):
    row = await merchant(db)
    row.trial_ends_at = NOW - timedelta(days=5)
    await db.commit()
    identifier = row.id

    async def current():
        return await db.get(Merchant, identifier)

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, current)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    return row


async def records(db):
    return await db.scalar(select(func.count()).select_from(ManualAccessRecord))


# 5.1 ---------------------------------------------------------------------------------


async def test_manual_access_opens_a_locked_business_until_the_last_day(v1_client, db, owner):
    subscription = (owner.subscription_status, owner.razorpay_subscription_id)
    assert billing_summary(owner, NOW)["locked"]
    assert (await v1_client.get("/api/v1/services")).status_code == 403
    until = NOW.date() + timedelta(days=10)
    for _ in range(2):
        report = await manual_access.grant_access(
            db, owner.slug, until, "Paid by bank transfer", "Founder", NOW,
        )
        await db.commit()
        assert report["open_until"] == until.isoformat()
    assert await records(db) == 1
    saved = await db.scalar(select(ManualAccessRecord))
    assert (saved.reason, saved.granted_by) == ("Paid by bank transfer", "Founder")
    assert (await v1_client.get("/api/v1/services")).status_code == 200
    summary = (await v1_client.get("/api/v1/billing")).json()["summary"]
    assert (summary["locked"], summary["manual_access_until"]) == (False, until.isoformat())
    # The date is the last open day in the business timezone.
    assert not billing_summary(owner, NOW + timedelta(days=10))["locked"]
    late = NOW + timedelta(days=11)
    assert billing_summary(owner, late)["locked"]
    assert "manual_access_until" not in billing_summary(owner, late)
    assert (owner.subscription_status, owner.razorpay_subscription_id) == subscription


async def test_manual_access_stops_trial_emails_and_delays_removal(db, owner):
    assert await db.scalar(candidate_query(NOW)) == owner.id
    owner.manual_access_until = NOW.date() + timedelta(days=80)
    await db.commit()
    assert await db.scalar(candidate_query(NOW)) is None
    assert await db.scalar(candidate_query(NOW + timedelta(days=82))) == owner.id
    assert not qualifies_for_retirement(owner, NOW + timedelta(days=100))
    assert qualifies_for_retirement(owner, NOW + timedelta(days=142))


@pytest.mark.parametrize("change", ["name", "past", "far", "demo"])
async def test_manual_access_refuses_a_wrong_request(db, owner, change):
    slug, until = owner.slug, NOW.date() + timedelta(days=10)
    if change == "name":
        slug = "nobody-here"
    elif change == "past":
        until = NOW.date() - timedelta(days=1)
    elif change == "far":
        until = NOW.date() + timedelta(days=400)
    else:
        owner.is_demo_store, owner.slug = True, "demo-test"
        owner.upi_id = owner.upi_payee_name = owner.trial_ends_at = None
        slug = owner.slug
    report = await manual_access.grant_access(db, slug, until, "Reason", "Founder", NOW)
    assert "refused" in report
    assert await records(db) == 0 and owner.manual_access_until is None


async def test_manual_access_records_go_with_the_business(db, owner):
    until = NOW.date() + timedelta(days=10)
    await manual_access.grant_access(db, owner.slug, until, "Reason", "Founder", NOW)
    await erase_merchant(db, owner, apply=True)
    await db.commit()
    assert await records(db) == 0


# 6.3 ---------------------------------------------------------------------------------


@pytest.fixture
async def open_owner(db, owner):
    owner.manual_access_until = date(2099, 1, 1)
    await db.commit()
    return owner


def new_client(**changes):
    return {"id": str(uuid4()), "name": "  Asha   Rao ", "phone": "98765 43210",
            "people": ["Asha Rao", "Mira", "mira"], "permission": True, **changes}


async def test_add_client_saves_once_with_people_and_permission(v1_client, db, open_owner):
    body = new_client()
    for _ in range(2):
        reply = await v1_client.post(ROOT + "/clients", json=body)
        assert (reply.status_code, reply.json()) == (201, {"id": body["id"]})
    profile = (await v1_client.get(ROOT + "/clients/" + body["id"])).json()
    assert (profile["name"], profile["phone"]) == ("Asha Rao", "+919876543210")
    assert len(profile["people"]) == 2 and profile["message_allowed"]
    assert not profile["offers_allowed"]
    assert await db.scalar(select(func.count()).select_from(Customer)) == 1
    again = await v1_client.post(ROOT + "/clients", json=new_client(name="Other"))
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "PHONE_EXISTS"
    assert again.json()["error"]["details"]["id"] == body["id"]
    for correction in ({"name": "Asha Roy"}, {"people": ["Kiran"]}, {"permission": False}):
        late = await v1_client.post(ROOT + "/clients", json={**body, **correction})
        assert late.json()["error"]["details"]["id"] == body["id"], correction
    changed = await v1_client.post(ROOT + "/clients", json={**body, "phone": "9876543211"})
    assert changed.json()["error"]["code"] == "REQUEST_USED"


async def test_add_client_defaults_and_wrong_values(v1_client, db, open_owner):
    body = new_client(people=[], permission=False)
    await v1_client.post(ROOT + "/clients", json=body)
    profile = (await v1_client.get(ROOT + "/clients/" + body["id"])).json()
    assert [person["name"] for person in profile["people"]] == ["Asha Rao"]
    assert not profile["message_allowed"]
    for wrong, code in (({"phone": "123"}, 400), ({"name": "  "}, 400),
                        ({"people": ["A"] * 11}, 400)):
        reply = await v1_client.post(
            ROOT + "/clients", json=new_client(**{"phone": "9876543212", **wrong}),
        )
        assert reply.status_code == code


async def test_add_client_never_touches_another_business(v1_client, db, open_owner):
    other = await merchant(db, slug="other-shop", email="other-shop@example.com")
    theirs = Customer(merchant_id=other.id, phone_number="+919876543210", full_name="Theirs")
    db.add(theirs)
    await db.commit()
    taken = await v1_client.post(ROOT + "/clients", json=new_client(id=str(theirs.id)))
    assert taken.json()["error"]["code"] == "REQUEST_USED"
    assert (await v1_client.post(ROOT + "/clients", json=new_client())).status_code == 201
    await db.refresh(theirs)
    assert theirs.full_name == "Theirs"


# 6.7 ---------------------------------------------------------------------------------


async def test_plans_load_in_parts_and_can_be_searched(v1_client, db, open_owner):
    other = await merchant(db, slug="other-shop", email="other-shop@example.com")
    for owner_row, amount in ((open_owner, 53), (other, 1)):
        for number in range(amount):
            customer = Customer(
                merchant_id=owner_row.id, phone_number=f"+9198765{number:05}",
                full_name=f"Parent {number:02}",
            )
            db.add(customer)
            await db.flush()
            person = Person(merchant_id=owner_row.id, customer_id=customer.id,
                            name=f"Student {number:02}")
            db.add(person)
            await db.flush()
            db.add(ClientPlan(
                merchant_id=owner_row.id, customer_id=customer.id, person_id=person.id,
                name="100% yoga" if number == 7 else "Monthly", kind="MONTHLY", price=100,
                months=1, status="ACTIVE", starts_on=NOW.date(), source="OWNER",
            ))
    await db.commit()

    async def find(**params):
        reply = await v1_client.get(ROOT + "/plans", params=params)
        assert reply.status_code == 200
        return [row["person"] for row in reply.json()]

    first, second = await find(), await find(offset=50)
    assert (len(first), len(second), len({*first, *second})) == (50, 3, 53)
    assert await find(search="student 07") == ["Student 07"]
    assert await find(search="Parent 09") == ["Student 09"]
    assert await find(search="9876500011") == ["Student 11"]
    assert await find(search="100%") == ["Student 07"]
    assert await find(search="nobody") == []
    assert (await v1_client.get(ROOT + "/plans", params={"offset": -1})).status_code == 400
