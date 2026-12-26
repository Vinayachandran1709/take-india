"""Message tasks and preview authorization through the guarded PostgreSQL API."""

import hashlib
from uuid import uuid4

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import BookingManagementLink, CustomerMessageTask
from app.services.customer_messages import add_message_task
from app.v1_main import app
from tests.helpers import merchant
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
