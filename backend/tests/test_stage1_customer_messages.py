"""Message tasks and preview authorization through the guarded PostgreSQL API."""

import asyncio
import hashlib
from datetime import time
from uuid import uuid4

from sqlalchemy import select

from app.api.dependencies import DatabaseSession, get_clock, get_current_merchant
from app.api.v1.operations import owner_booking_query
from app.models import Booking, BookingManagementLink, Customer, CustomerMessageTask, Merchant
from app.services.customer_messages import add_message_task
from app.v1_main import app
from tests.helpers import merchant, monday_hours, service
from tests.test_booking_engine import booking_payload
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_only_one_pending_task_and_preview_never_crosses_tenants(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    identifier = booking.id
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    current = owner
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: current)
    path = f"/api/v1/merchants/me/bookings/{identifier}/message-preview"

    await add_message_task(db, booking, "CONFIRMED", NOW)
    await db.commit()
    denied = await v1_client.post(path, json={"kind": "CONFIRMED"})
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "NO_CONSENT"
    assert await db.scalar(select(CustomerMessageTask.id)) is None

    booking.whatsapp_consent_at = NOW
    await add_message_task(db, booking, "CONFIRMED", NOW)
    await add_message_task(db, booking, "MOVED", NOW)
    await db.commit()

    tasks = list(await db.scalars(select(CustomerMessageTask)))
    assert {(task.kind, task.status) for task in tasks} == {
        ("CONFIRMED", "SUPERSEDED"), ("MOVED", "PENDING"),
    }
    pending = next(task for task in tasks if task.status == "PENDING")
    collection = "/api/v1/merchants/me/message-tasks"
    status = f"{collection}/{pending.id}/status"
    invalid = await v1_client.post(path, json={"kind": "PAYMENT_LINK"})
    assert invalid.status_code == 409 and invalid.json()["error"]["code"] == "INVALID_STATE"

    outsider = await merchant(db, slug="other-studio", email="outsider@example.com")
    await db.commit()
    current = outsider
    assert (await v1_client.get(collection)).json() == {"items": [], "total": 0}
    assert (await v1_client.post(path, json={"kind": "MOVED"})).status_code == 404
    assert (await v1_client.post(status, json={"status": "OPENED"})).status_code == 404
    assert (await v1_client.post(f"{collection}/{uuid4()}/status",
                                 json={"status": "OPENED"})).status_code == 404

    current = owner
    listing = await v1_client.get(collection)
    assert listing.status_code == 200 and listing.headers["cache-control"] == "no-store"
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["kind"] == "MOVED"
    preview = await v1_client.post(path, json={"kind": "MOVED"})
    assert preview.status_code == 200 and preview.headers["cache-control"] == "no-store"
    assert preview.json()["task_id"] == str(pending.id)
    url = preview.json()["text"].split("View or change your booking: ", 1)[1]
    raw = url.rsplit("/", 1)[1]
    digest = (await db.scalar(select(BookingManagementLink))).token_hash
    assert digest == hashlib.sha256(raw.encode("ascii")).hexdigest() and digest != raw
    assert (await v1_client.get(f"/api/v1/manage/{raw}")).status_code == 200
    for _ in range(2):
        response = await v1_client.post(status, json={"status": "OPENED"})
        assert response.status_code == 200 and response.json()["status"] == "OPENED"
    assert (await v1_client.get(collection)).json() == {"items": [], "total": 0}


async def test_owner_move_slots_are_tenant_scoped(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    path = f"/api/v1/merchants/me/bookings/{booking.id}/available-slots?date=2030-01-07"
    outsider = await merchant(db, slug="lookout", email="lookout@example.test")
    await db.commit()
    current = outsider
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: current)
    assert (await v1_client.get(path)).status_code == 404
    current = owner
    response = await v1_client.get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["service_id"] == str(booking.service_id)

async def test_upi_button_requires_saved_vpa_and_resets_after_change(v1_client, db, monkeypatch):
    owner, _ = await fixture(db)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    path = "/api/v1/merchant/me"

    assert (await v1_client.get(path)).json()["upi_button_enabled"] is False
    assert (await v1_client.patch(path, json={"upi_button_enabled": True})).status_code == 400
    saved = await v1_client.patch(path, json={
        "upi_id": "first@upi", "upi_payee_name": "Example Studio",
    })
    assert saved.status_code == 200 and saved.json()["upi_button_enabled"] is False
    on = await v1_client.patch(path, json={"upi_button_enabled": True})
    assert on.status_code == 200 and on.json()["upi_button_enabled"] is True
    changed = await v1_client.patch(path, json={"upi_id": "second@upi"})
    assert changed.status_code == 200 and changed.json()["upi_button_enabled"] is False


async def test_upi_reference_flag_only_counts_bookings_inside_tenant(db):
    owner, booking = await fixture(db)
    other = await merchant(db, slug="other-reference", email="other-reference@example.test")
    other_service = await service(db, other.id, advance="0")
    other_customer = Customer(merchant_id=other.id, full_name="Example", phone_number="+919000000008")
    db.add(other_customer)
    await db.flush()
    booking.payment_txn_ref = "ABC123"
    duplicate = {
        "booking_date": booking.booking_date, "start_time": time(12), "end_time": time(13),
        "booking_status": booking.booking_status, "payment_status": booking.payment_status,
        "total_amount": booking.total_amount, "amount_to_pay": booking.amount_to_pay,
        "payment_txn_ref": "abc 123",
    }
    db.add(Booking(merchant_id=other.id, customer_id=other_customer.id, service_id=other_service.id,
                   booking_reference="TI-OTHER-REFERENCE", **duplicate))
    await db.flush()
    assert (await db.execute(owner_booking_query(owner.id))).one()[-1] is False

    db.add(Booking(merchant_id=owner.id, customer_id=booking.customer_id, service_id=booking.service_id,
                   booking_reference="TI-MATCHING-REFERENCE", **duplicate))
    await db.flush()
    assert [row[-1] for row in (await db.execute(owner_booking_query(owner.id))).all()] == [True, True]
    assert (await db.execute(owner_booking_query(other.id))).one()[-1] is False

async def test_booking_keeps_agreed_payment_rule_after_owner_changes_it(v1_client, db, monkeypatch):
    owner = await merchant(db)
    owner.upi_id = "studio@upi"
    owner.upi_payee_name = "Example Studio"
    owner.advance_rule = "REFUND_UNTIL"
    owner.advance_refund_hours = 12
    owner.retain_advance = True
    offering = await service(db, owner.id, price="100", advance="100")
    db.add(monday_hours(owner.id))
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)

    payload = booking_payload(str(offering.id), turnstile_token="synthetic")
    path = "/api/v1/bookings/initiate"
    declined = await v1_client.post(path, json=payload)
    assert declined.status_code == 400 and declined.json()["error"]["code"] == "POLICY_REQUIRED"
    booked = await v1_client.post(path, json={**payload, "retention_acknowledged": True})
    assert booked.status_code == 201
    token = booked.json()["management_token"]

    changed = await v1_client.patch("/api/v1/merchant/me", json={"retain_advance": False})
    assert changed.status_code == 200
    assert changed.json()["advance_refund_hours"] == 0
    data = (await v1_client.get(f"/api/v1/manage/{token}")).json()
    assert data["advance_rule"] == "REFUND_UNTIL" and data["advance_refund_hours"] == 12
    assert data["amount_to_pay"] == "100.00"

async def test_cancel_and_payment_claim_race_can_record_late_verified_receipt(
    v1_client, db, monkeypatch,
):
    owner = await merchant(db)
    owner.upi_id = "studio@upi"
    owner.upi_payee_name = "Example Studio"
    offering = await service(db, owner.id, price="100", advance="25")
    db.add(monday_hours(owner.id))
    await db.commit()
    identifier = owner.id

    async def current(session: DatabaseSession):
        return await session.get(Merchant, identifier)

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, current)
    held = await v1_client.post(
        "/api/v1/bookings/initiate", json=booking_payload(str(offering.id)),
    )
    assert held.status_code == 201
    token = held.json()["management_token"]
    booking = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    private = f"/api/v1/manage/{token}"
    owned = f"/api/v1/merchants/me/bookings/{booking.id}"
    cancelled, claimed = await asyncio.gather(
        v1_client.post(owned + "/cancel", json={"reason": "BUSINESS"}),
        v1_client.post(private + "/payment-claim", json={"transaction_reference": "REF7654321"}),
    )
    assert cancelled.status_code == 200
    assert claimed.status_code in {200, 409}
    assert (await v1_client.post(owned + "/payment/not-received")).status_code == 200
    late = await v1_client.post(owned + "/payment/received", json={"received": True})
    assert late.status_code == 200 and late.json()["refund_due"] is True
    reread = (await v1_client.get(private)).json()
    assert reread["booking_status"] == "CANCELLED" and reread["amount_paid"] == "25.00"
    assert reread["refund_message"] == "We will return your ₹25."
