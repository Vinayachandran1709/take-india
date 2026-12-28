"""Reports only prepared follow-up work and never sends a customer message."""

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.core.config import get_settings
from app.models import ClientMessage, Customer, NextVisit, Person, Service
from app.v1_main import app
from tests.helpers import service as new_service
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_followup_draft_counts_and_permission_are_tenant_scoped(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    customer = await db.get(Customer, booking.customer_id)
    customer.messages_ok_at = NOW
    booking.booking_date = NOW.date() + timedelta(days=1)
    person = Person(merchant_id=owner.id, customer_id=customer.id, name="Family Member")
    service = await db.get(Service, booking.service_id)
    service.before_visit_note = "Bring your booking reference."
    db.add(person)
    await db.flush()
    booking.person_id = person.id
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    base = "/api/v1/merchants/me"
    before = await v1_client.get(base + "/follow-up", params={"tab": "reminders"})
    assert before.status_code == 200, before.json()
    assert before.json()["counts"]["reminders"] == 1
    assert before.json()["items"][0]["booking_id"] == str(booking.id)
    drafted = await v1_client.post(base + f"/bookings/{booking.id}/message-preview", json={
        "kind": "REMINDER",
    })
    assert drafted.status_code == 200
    assert "for Family Member" in drafted.json()["text"]
    assert "Bring your booking reference." in drafted.json()["text"]
    row = await db.scalar(select(ClientMessage).where(ClientMessage.ref_id == booking.id))
    assert row.kind == "REMINDER"
    after = await v1_client.get(base + "/follow-up", params={"tab": "reminders"})
    assert after.json()["counts"]["reminders"] == 0 and after.json()["items"] == []
    day = await v1_client.get(base + "/today")
    assert day.json()["follow_up"]["reminders"] == 0


async def test_draft_opened_date_stays_visible_without_counting_the_item(
    v1_client, db, monkeypatch,
):
    owner, booking = await fixture(db)
    person = Person(merchant_id=owner.id, customer_id=booking.customer_id, name="Visitor")
    db.add(person)
    await db.flush()
    visit = NextVisit(
        merchant_id=owner.id, customer_id=booking.customer_id, person_id=person.id,
        service_id=booking.service_id, due_on=NOW.date() + timedelta(days=2), status="WAITING",
        from_booking_id=booking.id,
    )
    db.add(visit)
    await db.flush()
    db.add(ClientMessage(
        merchant_id=owner.id, customer_id=booking.customer_id, kind="NEXT_VISIT",
        ref_id=visit.id, opened_at=NOW - timedelta(hours=2),
    ))
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    base = "/api/v1/merchants/me"
    response = await v1_client.get(base + "/follow-up", params={"tab": "next-visits"})
    assert response.status_code == 200
    detail = response.json()
    assert detail["counts"]["next-visits"] == 0
    assert detail["has_more"] is False
    expected = (NOW - timedelta(hours=2)).astimezone(ZoneInfo(owner.timezone)).date()
    assert [item["opened_on"] for item in detail["items"]] == [expected.isoformat()]
    assert (await v1_client.get(base + "/today")).json()["follow_up"]["next-visits"] == 0



async def test_comeback_drafts_exact_text_and_repeat_options(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    owner.review_url = "https://example.test/reviews"
    service = await db.get(Service, booking.service_id)
    service.title = "Synthetic haircut"
    customer = await db.get(Customer, booking.customer_id)
    customer.offers_opt_in_at = NOW
    person = Person(merchant_id=owner.id, customer_id=booking.customer_id, name="Sample child")
    db.add(person)
    await db.flush()
    booking.person_id = person.id
    booking.booking_status = "COMPLETED"
    booking.is_demo = True
    booking.total_amount = 0
    variant, addon = str(uuid4()), str(uuid4())
    booking.appointment_items = [
        {"kind": "service", "option_id": variant},
        {"kind": "add_on", "option_id": addon},
    ]
    visit = NextVisit(
        merchant_id=owner.id, customer_id=customer.id, person_id=person.id,
        service_id=service.id, from_booking_id=booking.id,
        due_on=NOW.date() + timedelta(days=2), status="WAITING",
    )
    db.add(visit)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    path = f"/api/v1/merchants/me/bookings/{booking.id}/message-preview"
    store = f"{get_settings().public_storefront_url.rstrip('/')}/{owner.slug}"
    prefix = f"Hi Sample, it is time for your next Synthetic haircut at {owner.business_name}."
    next_url = f"{store}/services/{service.id}?again=1&variant={variant}&addon={addon}"
    cases = {
        "NEXT_VISIT": (
            f"{prefix}\n\nChoose a time: {next_url}\n\n"
            "Reply STOP if you do not want these reminders."
        ),
        "TRIAL_FOLLOW_UP": (
            f"Hi Sample, thank you for coming to the trial at {owner.business_name}.\n\n"
            f"See plans and join: {store}#plans\n\nReply STOP if you do not want these messages."
        ),
        "REVIEW": (
            f"Hi Sample, thank you for visiting {owner.business_name}. "
            f"Would you share a quick Google review?\n\n{owner.review_url}"
        ),
    }
    for kind, expected in cases.items():
        draft = await v1_client.post(path, json={"kind": kind})
        assert draft.status_code == 200, kind
        assert draft.json()["text"] == expected
        assert parse_qs(urlsplit(draft.json()["whatsapp_url"]).query)["text"] == [expected]
    review_view = await v1_client.get("/api/v1/merchants/me/follow-up?tab=next-visits")
    assert review_view.json()["counts"]["next-visits"] == 0
    assert len(review_view.json()["items"]) == 1
    assert review_view.json()["items"][0]["opened_on"] == NOW.date().isoformat()
    owner.business_vertical = "BEAUTY_CLINIC"
    await db.commit()
    clinic = await v1_client.post(path, json={"kind": "NEXT_VISIT"})
    assert clinic.status_code == 200
    assert clinic.json()["text"] == (
        f"Hi Sample, your follow-up visit at {owner.business_name} is due around 9 Jan.\n\n"
        f"Choose a time: {store}\n\nReply STOP if you do not want these reminders."
    )



async def test_next_visit_checks_due_dates_and_only_lists_one_row_per_person(
    v1_client, db, monkeypatch,
):
    owner, booking = await fixture(db)
    second_service = await new_service(db, owner.id, advance="0")
    future_service = await new_service(db, owner.id, advance="0")
    person = Person(merchant_id=owner.id, customer_id=booking.customer_id, name="Local student")
    db.add(person)
    await db.flush()
    rows = [NextVisit(
        merchant_id=owner.id, customer_id=booking.customer_id, person_id=person.id,
        service_id=service_id, from_booking_id=booking.id,
        due_on=NOW.date() + timedelta(days=offset), status="WAITING",
    ) for service_id, offset in [(booking.service_id, -1), (second_service.id, 3),
                                 (future_service.id, 4)]]
    db.add_all(rows)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    base = "/api/v1/merchants/me"
    listing = (await v1_client.get(base + "/follow-up?tab=next-visits")).json()
    assert listing["counts"]["next-visits"] == 1
    assert [row["id"] for row in listing["items"]] == [str(rows[0].id)]
    closed = await v1_client.patch(base + f"/next-visits/{rows[0].id}", json={"close": True})
    assert closed.status_code == 200
    listing = (await v1_client.get(base + "/follow-up?tab=next-visits")).json()
    assert [row["id"] for row in listing["items"]] == [str(rows[1].id)]
    rescheduled = await v1_client.patch(base + f"/next-visits/{rows[1].id}",
                                        json={"due_on": "2030-01-12"})
    assert rescheduled.status_code == 200
    listing = (await v1_client.get(base + "/follow-up?tab=next-visits")).json()
    assert listing["counts"]["next-visits"] == 0 and listing["items"] == []



async def test_completed_recent_trial_is_listed_once_and_can_be_dismissed(
    v1_client, db, monkeypatch,
):
    owner, booking = await fixture(db)
    person = Person(
        merchant_id=owner.id, customer_id=booking.customer_id, name="Local trial student",
    )
    db.add(person)
    await db.flush()
    booking.person_id = person.id
    booking.booking_status = "COMPLETED"
    booking.is_demo = True
    booking.total_amount = 0
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    base = "/api/v1/merchants/me"
    before = (await v1_client.get(base + "/follow-up?tab=trials")).json()
    assert before["counts"]["trials"] == 1
    assert [row["booking_id"] for row in before["items"]] == [str(booking.id)]
    for _ in range(2):
        reply = await v1_client.post(base + f"/trials/{booking.id}/close")
        assert reply.status_code == 200
    listing = (await v1_client.get(base + "/follow-up?tab=trials")).json()
    assert listing["counts"]["trials"] == 0 and listing["items"] == []
