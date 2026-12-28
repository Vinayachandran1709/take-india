"""Finishing and undoing a visit keep the offline money ledger intact."""

from datetime import timedelta
from decimal import Decimal
from random import Random

from sqlalchemy import func, select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking, MoneyEntry, NextVisit, Person
from app.models.enums import BookingStatus, PaymentStatus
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



async def test_visit_receipt_cannot_be_voided_after_it_was_refunded(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(
        app.dependency_overrides, get_clock, lambda: lambda: NOW + timedelta(hours=6),
    )
    uri = f"/api/v1/merchants/me/bookings/{booking.id}"
    for path, body in (
        ("/finish", {"received": "50", "method": "CASH"}),
        ("/attendance/undo", {}),
        ("/cancel", {"reason": "BUSINESS"}),
        ("/refund-resolution", {"outcome": "refunded", "owner_attested": True, "method": "CASH"}),
    ):
        reply = await v1_client.post(uri + path, json=body)
        assert reply.status_code == 200, (path, reply.status_code)
    receipt = await db.scalar(select(MoneyEntry).where(
        MoneyEntry.booking_id == booking.id, MoneyEntry.kind == "VISIT",
    ))
    void = await v1_client.post(uri + f"/money/{receipt.id}/void")
    assert void.status_code == 409
    assert void.json()["error"]["message"] == "This payment was already returned."
    await db.refresh(booking)
    await db.refresh(receipt)
    assert booking.amount_paid == Decimal("0.00") and receipt.voided_at is None


async def test_ledger_after_two_hundred_shuffled_owner_operation_orders(
    v1_client, db, monkeypatch,
):
    owner, original = await fixture(db)
    bookings = [Booking(
        booking_reference=f"TI-LOCAL-MONEY-{index}", merchant_id=owner.id,
        service_id=original.service_id, customer_id=original.customer_id,
        booking_date=original.booking_date, start_time=original.start_time,
        end_time=original.end_time,
        booking_status=BookingStatus.CONFIRMED, payment_status=PaymentStatus.PENDING,
        total_amount=Decimal("100"), amount_to_pay=Decimal("0"), advance_status="PAY_AT_VENUE",
    ) for index in range(200)]
    db.add_all(bookings)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    now = [NOW + timedelta(hours=6)]
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now[0])
    rng = Random(20261228)
    paths = {
        "receive": ("/payment/received", {"received": True, "method": "CASH"}),
        "balance": ("/payment/balance", {"received": True, "method": "UPI"}),
        "change": ("/finish", {"total": "120"}),
        "finish": ("/finish", {"received": "30", "method": "CARD"}),
        "undo": ("/attendance/undo", {}),
        "cancel": ("/cancel", {"reason": "BUSINESS"}),
        "refund": ("/refund-resolution", {"outcome": "refunded", "owner_attested": True}),
        "void": None,
    }
    observed = set()
    for index, booking in enumerate(bookings):
        order = list(paths)
        rng.shuffle(order)
        uri = f"/api/v1/merchants/me/bookings/{booking.id}"
        for operation in order:
            now[0] += timedelta(seconds=1)
            step = paths[operation]
            if operation == "void":
                visit = await db.scalar(select(MoneyEntry.id).where(
                    MoneyEntry.booking_id == booking.id,
                    MoneyEntry.kind == "VISIT", MoneyEntry.voided_at.is_(None),
                ).order_by(MoneyEntry.created_at.desc(), MoneyEntry.id.desc()).limit(1))
                step = (f"/money/{visit or booking.id}/void", {})
            path, body = step
            if operation == "change":
                body = {"total": rng.choice(("60.50", "120.25"))}
            response = await v1_client.post(uri + path, json=body)
            assert response.status_code in {200, 400, 404, 409}, (index, operation)
            if response.status_code == 200:
                observed.add(operation)
            await db.refresh(booking)
            ledger_total = await db.scalar(select(func.coalesce(func.sum(MoneyEntry.amount), 0))
                .where(MoneyEntry.booking_id == booking.id, MoneyEntry.merchant_id == owner.id,
                       MoneyEntry.voided_at.is_(None)))
            assert booking.amount_paid == ledger_total, (index, operation)
            assert Decimal("0") <= booking.amount_paid <= booking.total_amount, (index, operation)
    assert observed == set(paths)
