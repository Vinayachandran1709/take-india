"""Finishing and undoing a visit keep the offline money ledger intact."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking, MoneyEntry, NextVisit, Person
from app.v1_main import app
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_finish_payment_is_once_and_undo_does_not_void_it(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    person = Person(merchant_id=owner.id, customer_id=booking.customer_id, name="Sample person")
    db.add(person)
    await db.flush()
    booking.person_id = person.id
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    now = NOW + timedelta(hours=6)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now)
    uri = f"/api/v1/merchants/me/bookings/{booking.id}"
    payload = {"total": "111.50", "received": "23.75", "method": "CASH",
               "next_visit_on": "2030-01-21", "offers_consent": True}
    for _ in range(2):
        response = await v1_client.post(uri + "/finish", json=payload)
        assert response.status_code == 200, response.json()
        assert response.json()["booking_status"] == "COMPLETED"
    row = await db.scalar(select(MoneyEntry).where(MoneyEntry.booking_id == booking.id))
    assert row.amount == Decimal("23.75") and row.method == "CASH"
    await db.refresh(booking)
    assert booking.original_total == Decimal("100.00")
    assert booking.total_amount == Decimal("111.50")
    assert booking.amount_paid == row.amount
    visit = await db.scalar(select(NextVisit).where(NextVisit.from_booking_id == booking.id))
    assert visit.status == "WAITING"

    undo = await v1_client.post(uri + "/attendance/undo")
    assert undo.status_code == 200 and undo.json()["booking_status"] == "CONFIRMED"
    await db.refresh(visit)
    await db.refresh(booking)
    assert visit.status == "CLOSED" and booking.amount_paid == Decimal("23.75")

    for _ in range(2):
        corrected = await v1_client.post(uri + f"/money/{row.id}/void")
        assert corrected.status_code == 200, corrected.json()
    await db.refresh(booking)
    await db.refresh(row)
    assert booking.total_amount == Decimal("100.00")
    assert booking.amount_paid == Decimal("0.00") and row.voided_at is not None
    assert await db.scalar(select(func.count(Booking.id))) == 1
