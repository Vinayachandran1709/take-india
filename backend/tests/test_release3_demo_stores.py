"""Release 3, section 3: typein's own demo stores on real PostgreSQL."""

import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from app.api.dependencies import get_clock
from app.core import booking_limits
from app.core.auth_limits import AuthRateLimiter
from app.models import (
    BatchSchedule,
    Booking,
    ClientPlan,
    Customer,
    Merchant,
    MessageLog,
    MoneyEntry,
    Person,
    PlanDue,
    PlanOffer,
    Service,
    StaffMember,
)
from app.services import demo_stores, demo_upkeep
from app.services.billing_service import billing_summary
from app.services.demo_catalogue import SLUGS, STORES
from app.services.money_reports import queue_monthly_reports
from app.services.owner_alerts import create_morning_alerts, create_payment_reminders
from app.services.trial_reminders import candidate_query
from app.v1_main import app
from sqlalchemy import func, select, update

from tests.conftest import FIXED_NOW
from tests.helpers import assign, merchant, monday_hours, service, staff
from tests.test_booking_engine import booking_payload
from tests.test_vertical_workflows import v1_client as v1_client

API = "/api/v1"
NOW = FIXED_NOW
FORBIDDEN = ("upi://", "upi_id", "qr_image", "wa.me", "@okaxis", "whatsapp.com")


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(demo_stores, "demo_limiter", AuthRateLimiter())


@pytest.fixture
async def stores(db, v1_client, request, monkeypatch):
    # Real password hashing is slow on purpose. One test keeps it.
    if "can_run_again" not in request.node.name:
        monkeypatch.setattr(demo_upkeep, "hash_password", lambda _: "$unusable")
    await demo_upkeep.create_demo_stores(db, NOW)
    await db.commit()
    return v1_client


def at(monkeypatch, moment):
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: moment)


def no_minute_limit(monkeypatch):
    monkeypatch.setattr(booking_limits, "creation_limiter", AuthRateLimiter())


async def open_store(client, slug):
    page = await client.get(f"{API}/storefront/{slug}")
    assert page.status_code == 200, page.text
    return page.json()


async def first_slot(client, slug, item, **params):
    day = NOW.date() + timedelta(days=1)
    for offset in range(25):
        found = await client.get(f"{API}/storefront/{slug}/available-slots", params={
            "service_id": item["id"], "date": (day + timedelta(days=offset)).isoformat(),
            **params,
        })
        assert found.status_code == 200, found.text
        open_slots = [slot for slot in found.json()["available_slots"] if slot["available"]]
        if open_slots:
            return found.json()["date"], open_slots[0]
    raise AssertionError(f"{slug} has no free time for {item['title']}")


async def book(client, slug, item, **changes):
    day, slot = await first_slot(client, slug, item)
    values = {
        "booking_date": day, "start_time": slot["start_time"], "customer_name": "Typed Name",
        "customer_phone": "9876501234", "customer_note": "my private note",
        **({"batch_schedule_id": slot["batch_schedule_id"],
            "start_time": None} if slot.get("batch_schedule_id")
           else {}),
        **changes,
    }
    return await client.post(f"{API}/bookings/initiate",
                             json=booking_payload(item["id"], **values))


def service_named(page, title):
    return next(item for item in page["services"] if item["title"] == title)


async def test_command_creates_nine_stores_and_can_run_again(db, stores):
    async def counts():
        return [await db.scalar(select(func.count()).select_from(model)) for model in (
            Merchant, Service, StaffMember, BatchSchedule, PlanOffer,
        )]

    before = await counts()
    assert before[0] == 9 and len(SLUGS) == 9
    again = await demo_upkeep.create_demo_stores(db, NOW)
    await db.commit()
    assert again == {"created": 0, "updated": 9}
    assert await counts() == before
    for row in await db.scalars(select(Merchant)):
        assert row.is_demo_store and row.upi_id is None and row.owner_alert_phone is None
        assert row.password_hash.startswith("$argon2")
        assert row.phone_number == "" and row.email.endswith("@demo.invalid")


async def test_command_refuses_a_real_business_before_any_change(db, v1_client):
    real = await merchant(db, slug="demo-workshop")
    await db.commit()
    with pytest.raises(demo_upkeep.NotADemoStore):
        await demo_upkeep.create_demo_stores(db, NOW)
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Merchant)) == 1
    await db.refresh(real)
    assert real.business_name == "Test Studio" and not real.is_demo_store


@pytest.mark.parametrize("entry", STORES, ids=SLUGS)
async def test_each_store_takes_its_main_booking_without_visitor_data(
    db, stores, monkeypatch, entry,
):
    page = await open_store(stores, entry["slug"])
    assert page["merchant"]["is_demo_store"] is True
    assert len(page["services"]) == len(entry["services"])
    made = await book(stores, entry["slug"], page["services"][0])
    assert made.status_code == 201, made.text
    token = made.json()["management_token"]
    booking = await db.scalar(select(Booking))
    customer = await db.scalar(select(Customer))
    assert customer.full_name == "Demo Customer" and customer.phone_number == "+910000000000"
    assert booking.customer_note is None
    managed = await stores.get(f"{API}/manage/{token}")
    assert managed.status_code == 200, managed.text
    text = (managed.text + made.text).lower()
    assert not [word for word in FORBIDDEN if word in text]
    assert "typed name" not in text and "9876501234" not in text
    assert managed.json()["demo_previews"]["owner"]["customer"] == "Demo Customer"
    assert await db.scalar(select(func.count()).select_from(MessageLog)) == 0


async def test_advance_shows_both_states_and_is_accepted_by_itself(db, stores, monkeypatch):
    page = await open_store(stores, "demo-nails")
    made = await book(stores, "demo-nails", service_named(page, "Gel polish"))
    body = made.json()
    assert body["booking_status"] == "PENDING_PAYMENT"
    assert body["payment"] == {
        "mode": "DEMO", "amount": "200.00", "reference": body["booking_reference"],
    }
    url = f"{API}/manage/{body['management_token']}"
    waiting = (await stores.get(url)).json()
    assert waiting["demo_previews"]["message"] is None
    claimed = await stores.post(f"{url}/payment-claim", json={})
    assert claimed.status_code == 200, claimed.text
    at(monkeypatch, NOW + timedelta(seconds=2))
    first = (await stores.get(url)).json()
    assert first["booking_status"] == "PAYMENT_UNDER_REVIEW"
    assert first["demo_previews"]["owner"]["status"] == "Payment to check"
    at(monkeypatch, NOW + timedelta(seconds=6))
    for _ in range(2):
        second = (await stores.get(url)).json()
        assert second["booking_status"] == "CONFIRMED"
        assert second["amount_paid"] == "200.00"
        assert second["demo_previews"]["owner"]["status"] == "Confirmed"
        assert "Demo Nail Studio" in second["demo_previews"]["message"]
    entries = list(await db.scalars(select(MoneyEntry)))
    assert [(str(row.amount), row.kind) for row in entries] == [("200.00", "ADVANCE")]


async def test_two_open_pages_both_show_the_accepted_payment(db, stores, monkeypatch):
    services = (await open_store(stores, "demo-nails"))["services"]
    made = await book(stores, "demo-nails", next(
        item for item in services if float(item["advance_token_amount"])))
    offer = (await stores.get(f"{API}/storefront/demo-wellness/plans")).json()[0]
    joined = await stores.post(
        f"{API}/storefront/demo-wellness/plans/{offer['id']}",
        json={"customer_name": "A B", "customer_phone": "9876501234",
              "starts_on": NOW.date().isoformat(), "batch_ids": []})
    links = {f"{API}/manage/{made.json()['management_token']}": ("booking_status", "CONFIRMED"),
             f"{API}/plans/{joined.json()['token']}": ("status", "ACTIVE")}
    lock = demo_stores.lock_demo
    for url, (field, wanted) in links.items():
        at(monkeypatch, NOW)
        # What a visitor types in the reference field is not kept either.
        claimed = await stores.post(f"{url}/payment-claim",
                                    json={"transaction_reference": "TYPED12345"})
        assert claimed.status_code == 200, claimed.text
        both = asyncio.Barrier(2)

        async def together(session, row, both=both):
            await both.wait()
            return await lock(session, row)

        monkeypatch.setattr(demo_stores, "lock_demo", together)
        at(monkeypatch, NOW + timedelta(seconds=6))
        replies = await asyncio.gather(*(stores.get(url) for _ in range(2)))
        assert [reply.status_code for reply in replies] == [200, 200]
        assert [reply.json()[field] for reply in replies] == [wanted, wanted]
    assert await db.scalar(select(Booking.payment_txn_ref)) is None
    assert list(await db.scalars(select(PlanDue.txn_ref))) == [None]
    assert await db.scalar(select(func.count()).select_from(MoneyEntry)) == 2


async def test_one_broken_store_does_not_stop_the_others(stores, session_maker, monkeypatch):
    seen, clean = [], demo_upkeep.remove_old_visits

    async def breaks(session, merchant_id, now):
        seen.append(merchant_id)
        if len(seen) == 1:
            raise RuntimeError("broken store")
        return await clean(session, merchant_id, now)

    monkeypatch.setattr(demo_upkeep, "remove_old_visits", breaks)
    with pytest.raises(RuntimeError, match="broken store"):
        await demo_upkeep.refresh_demo_stores(session_maker, NOW)
    assert len(set(seen)) == 9


async def test_real_claim_is_never_accepted_by_itself(db, v1_client, monkeypatch):
    owner = await merchant(db)
    owner.upi_id, owner.upi_payee_name = "studio@upi", "Test Studio"
    item = await service(db, owner.id)
    db.add_all([assign(item, await staff(db, owner.id, "Asha")), monday_hours(owner.id)])
    await db.commit()
    made = await v1_client.post(f"{API}/bookings/initiate", json=booking_payload(str(item.id)))
    url = f"{API}/manage/{made.json()['management_token']}"
    assert (await v1_client.post(f"{url}/payment-claim", json={})).status_code == 200
    at(monkeypatch, NOW + timedelta(minutes=5))
    seen = (await v1_client.get(url)).json()
    assert seen["booking_status"] == "PAYMENT_UNDER_REVIEW"
    assert "demo_previews" not in seen


async def test_demo_number_is_refused_in_a_real_store(db, v1_client):
    owner = await merchant(db)
    item = await service(db, owner.id, advance="0")
    db.add_all([assign(item, await staff(db, owner.id, "Asha")), monday_hours(owner.id)])
    await db.commit()
    for phone in ("0000000000", "+910000000000"):
        made = await v1_client.post(f"{API}/bookings/initiate", json=booking_payload(
            str(item.id), customer_phone=phone))
        assert made.status_code == 400, made.text
    assert await db.scalar(select(func.count()).select_from(Booking)) == 0


async def test_one_number_never_blocks_visitors_but_an_address_is_limited(
    db, stores, monkeypatch,
):
    page = await open_store(stores, "demo-yoga")
    item = page["services"][0]
    statuses = []
    for number in range(31):
        no_minute_limit(monkeypatch)
        made = await book(stores, "demo-yoga", item, use_demo_seat=number < 3)
        statuses.append(made.status_code)
    assert statuses == [201] * 30 + [429]
    trials = select(func.count()).select_from(Booking).where(Booking.is_demo.is_(True))
    assert await db.scalar(trials) == 3


async def test_several_seats_are_paid_in_full(db, stores, monkeypatch):
    page = await open_store(stores, "demo-workshop")
    made = await book(stores, "demo-workshop", service_named(page, "Film dance workshop"), seat_count=3,
                      attendee_names=["Typed Name", "Real Friend", "Another Friend"])
    assert made.status_code == 201, made.text
    assert made.json()["amount_to_pay"] == "3600.00"
    url = f"{API}/manage/{made.json()['management_token']}"
    await stores.post(f"{url}/payment-claim", json={})
    at(monkeypatch, NOW + timedelta(seconds=6))
    seen = await stores.get(url)
    assert seen.json()["booking_status"] == "CONFIRMED" and seen.json()["seats"] == 3
    assert seen.json()["demo_previews"]["owner"]["customer"] == "Demo Customer and 2 more"
    assert "Friend" not in seen.text


@pytest.mark.parametrize("slug", [item["slug"] for item in STORES if item["plans"]])
async def test_plan_payment_is_accepted_by_itself(db, stores, monkeypatch, slug):
    offer = (await stores.get(f"{API}/storefront/{slug}/plans")).json()[-1]
    classes = (await stores.get(
        f"{API}/storefront/{slug}/plans/{offer['id']}/classes",
        params={"starts_on": NOW.date().isoformat()},
    ))
    batches = classes.json() if classes.status_code == 200 else []
    batches = batches if isinstance(batches, list) else batches.get("classes", [])
    joined = await stores.post(f"{API}/storefront/{slug}/plans/{offer['id']}", json={
        "customer_name": "Typed Name", "customer_phone": "9876501234",
        "starts_on": NOW.date().isoformat(),
        "batch_ids": [batches[0]["id"]] if batches and offer["kind"] == "MONTHLY" else [],
    })
    assert joined.status_code == 201, joined.text
    token = joined.json().get("token") or joined.json()["management_token"]
    url = f"{API}/plans/{token}"
    before = await stores.get(url)
    assert before.json()["person"] == "Demo Customer" and "Typed Name" not in before.text
    assert (await stores.post(f"{url}/payment-claim", json={})).status_code == 200
    at(monkeypatch, NOW + timedelta(seconds=2))
    assert (await stores.get(url)).json()["demo_previews"]["owner"]["status"] == (
        "Payment to check"
    )
    at(monkeypatch, NOW + timedelta(seconds=6))
    for _ in range(2):
        after = await stores.get(url)
        assert after.json()["status"] == "ACTIVE", after.text
        assert after.json()["demo_previews"]["message"].startswith("Hi Demo")
    assert not [word for word in FORBIDDEN if word in (joined.text + after.text).lower()]
    assert await db.scalar(select(func.count()).select_from(MoneyEntry)) == 1
    assert await db.scalar(select(func.count()).select_from(MessageLog)) == 0


async def test_stores_never_lock_and_stay_out_of_everything(db, stores):
    much_later = NOW + timedelta(days=400)
    for row in list(await db.scalars(select(Merchant))):
        summary = billing_summary(row, much_later)
        assert summary["locked"] is False and summary["trial_ends_at"] is None
    # Even with every owner setting switched on, a demo store is skipped.
    await db.execute(update(Merchant).values(
        morning_message_hour=7, monthly_report_email=True, trial_ends_at=NOW,
    ))
    await db.commit()
    for moment in (NOW, NOW + timedelta(days=1), much_later):
        assert not await create_morning_alerts(db, moment, dry_run=True)
        assert not await create_payment_reminders(db, moment, dry_run=True)
        assert not await queue_monthly_reports(db, moment, dry_run=True)
        assert not list(await db.execute(candidate_query(moment)))
    listed = await stores.get(f"{API}/storefront", params={"limit": 500})
    assert listed.json()["slugs"] == []


async def test_nobody_can_register_or_reset_a_demo_store(db, stores, monkeypatch):
    from app.api.v1 import auth_sessions

    sent = []

    async def record(*args, **kwargs):
        sent.append(args)

    monkeypatch.setattr(auth_sessions, "send_reset_email", record)
    for slug in ("demo", "demo-salon", "demo-anything"):
        found = await stores.get(f"{API}/auth/check-slug", params={"slug": slug})
        assert '"available":true' not in found.text.replace(" ", "")
    await stores.post(f"{API}/auth/forgot-password", json={"email": "demo-salon@demo.invalid"})
    assert sent == []


async def test_daily_step_keeps_new_visits_and_never_touches_a_real_business(
    db, stores, session_maker, monkeypatch,
):
    owner = await merchant(db)
    item = await service(db, owner.id, advance="0")
    db.add_all([assign(item, await staff(db, owner.id, "Asha")), monday_hours(owner.id)])
    await db.commit()
    real = await stores.post(f"{API}/bookings/initiate", json=booking_payload(str(item.id)))
    assert real.status_code == 201
    page = await open_store(stores, "demo-workshop")
    old = await book(stores, "demo-workshop", page["services"][0], seat_count=1)
    new = await book(stores, "demo-workshop", page["services"][0], seat_count=1)
    await db.execute(update(Booking).values(created_at=NOW - timedelta(hours=30)))
    await db.execute(update(Person).values(created_at=NOW - timedelta(hours=30)))
    kept = new.json()["booking_reference"]
    await db.execute(update(Booking).where(Booking.booking_reference == kept)
                     .values(created_at=NOW - timedelta(hours=1)))
    await db.commit()
    result = await demo_upkeep.refresh_demo_stores(session_maker, NOW)
    assert result["stores"] == 9 and result["removed"] == 1
    left = set(await db.scalars(select(Booking.booking_reference)))
    assert left == {kept, real.json()["booking_reference"]}
    assert old.json()["booking_reference"] not in left
    for days in (0, 1, 5, 9, 13, 30, 31):
        moment = NOW + timedelta(days=days)
        await demo_upkeep.refresh_demo_stores(session_maker, moment)
        dates = list(await db.scalars(select(BatchSchedule.one_off_date).where(
            BatchSchedule.one_off_date.is_not(None), BatchSchedule.is_active.is_(True))))
        today = moment.date()
        assert len(dates) == 2
        assert all(today + timedelta(days=6) <= day <= today + timedelta(days=22)
                   for day in dates), (today, dates)
    assert set(await db.scalars(select(Booking.booking_reference))) == {
        real.json()["booking_reference"]}
    assert await db.scalar(select(func.count()).select_from(BatchSchedule).where(
        BatchSchedule.one_off_date.is_not(None))) == 2


async def test_daily_step_removes_old_plans(db, stores, session_maker):
    offers = (await stores.get(f"{API}/storefront/demo-wellness/plans")).json()
    joined = await stores.post(
        f"{API}/storefront/demo-wellness/plans/{offers[0]['id']}",
        json={"customer_name": "A B", "customer_phone": "9876501234",
              "starts_on": NOW.date().isoformat(), "batch_ids": []})
    assert joined.status_code == 201, joined.text
    for model in (ClientPlan, Person):
        await db.execute(update(model).values(created_at=NOW - timedelta(hours=25)))
    await db.commit()
    await demo_upkeep.refresh_demo_stores(session_maker, NOW)
    for model in (ClientPlan, Person, Booking, MoneyEntry):
        assert await db.scalar(select(func.count()).select_from(model)) == 0


async def test_database_refuses_payment_details_on_a_demo_store(db, stores):
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        await db.execute(update(Merchant).where(Merchant.slug == "demo-salon")
                         .values(upi_id=f"{uuid4().hex[:6]}@upi"))
    await db.rollback()
