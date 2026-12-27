"""Household stop removes old prepared messages without changing another shop."""

from datetime import timedelta

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Customer, CustomerMessageTask
from app.services.customer_messages import add_message_task
from app.v1_main import app
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_owner_stop_records_both_stops_and_new_booking_permission_can_resume(
    v1_client, db, monkeypatch,
):
    owner, booking = await fixture(db)
    client = await db.get(Customer, booking.customer_id)
    client.messages_ok_at = NOW
    client.offers_opt_in_at = NOW
    booking.whatsapp_consent_at = NOW
    await add_message_task(db, booking, "CONFIRMED", NOW)
    await db.commit()

    now = NOW + timedelta(minutes=15)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now)
    stopped = await v1_client.post(f"/api/v1/merchant/bookings/{booking.id}/whatsapp/stop")
    assert stopped.status_code == 200
    await db.refresh(client)
    assert client.messages_stopped_at == now and client.offers_opt_out_at == now
    pending = await db.scalar(select(CustomerMessageTask.status))
    assert pending == "SUPERSEDED"
    path = f"/api/v1/merchants/me/bookings/{booking.id}/message-preview"
    denied = await v1_client.post(path, json={"kind": "CONFIRMED"})
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "NO_CONSENT"

    client.messages_ok_at = now + timedelta(minutes=1)
    await db.commit()
    permitted = await v1_client.post(path, json={"kind": "CONFIRMED"})
    assert permitted.status_code == 200
    await db.refresh(client)
    assert client.offers_opt_out_at == now
