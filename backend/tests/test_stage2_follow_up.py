"""Reports only prepared follow-up work and never sends a customer message."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import ClientMessage, Customer, NextVisit, Person, Service
from app.v1_main import app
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
