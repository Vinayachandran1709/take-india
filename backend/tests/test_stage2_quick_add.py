"""Owner-only creation, repeat visits and bounded selection through PostgreSQL."""

from uuid import uuid4

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking, MoneyEntry
from app.v1_main import app
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_quick_add_retries_and_keeps_receipts_tenant_scoped(v1_client, db, monkeypatch):
    owner, old = await fixture(db)
    outsider = await merchant(db, slug="other-quick-add", email="quick-add@example.invalid")
    await db.commit()
    active_owner = owner
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: active_owner)
    suggestions = "/api/v1/merchants/me/clients/suggest"
    response = await v1_client.get(suggestions, params={"q": "Sample"})
    assert response.status_code == 200, response.json()
    assert len(response.json()) == 1
    found = response.json()[0]
    assert found["id"] == str(old.customer_id)
    assert found["last_four"] == "0002"
    assert "phone_number" not in found and "customer_phone" not in found
    active_owner = outsider
    assert (await v1_client.get(suggestions, params={"q": "Sample"})).json() == []
    active_owner = owner

    payload = {
        "request_id": str(uuid4()), "customer_id": found["id"], "service_id": str(old.service_id),
        "booking_date": "2030-01-07", "start_time": "12:30", "any_time": True,
        "payment": {"mode": "RECEIVED", "amount": "12.50", "method": "CASH"},
    }
    public = await v1_client.post("/api/v1/bookings/initiate", json={
        **payload, "customer_name": "Sample customer", "customer_phone": "+919000000002",
    })
    assert public.status_code == 400
    assert public.json()["error"]["code"] == "VALIDATION_ERROR"
    response = await v1_client.post("/api/v1/bookings/manual", json=payload)
    assert response.status_code == 201, response.json()
    saved = response.json()
    assert saved["management_token"] is None
    repeat = await v1_client.post("/api/v1/bookings/manual", json=payload)
    assert repeat.status_code == 201
    assert repeat.json()["owner_booking_id"] == saved["owner_booking_id"]
    receipts = list(await db.scalars(select(MoneyEntry).where(MoneyEntry.merchant_id == owner.id)))
    assert len(receipts) == 1 and str(receipts[0].amount) == "12.50"


async def test_repeat_visit_preview_and_saving_have_separate_effects(v1_client, db, monkeypatch):
    owner, old = await fixture(db)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    identifier = uuid4()
    payload = {
        "request_id": str(identifier), "weekdays": [0], "count": 2,
        "booking": {
            "customer_id": str(old.customer_id), "service_id": str(old.service_id),
            "booking_date": "2030-01-07", "start_time": "19:00", "any_time": True,
            "whatsapp_consent": True,
        },
    }
    preview = await v1_client.post("/api/v1/bookings/series/preview", json=payload)
    assert preview.status_code == 200, preview.json()
    assert [(row["date"], row["problem"]) for row in preview.json()] == [
        ("2030-01-07", None), ("2030-01-14", None),
    ]
    assert await db.scalar(select(Booking.id).where(Booking.series_id == identifier)) is None
    response = await v1_client.post("/api/v1/bookings/series", json=payload)
    assert response.status_code == 201, response.json()
    assert len(response.json()) == 2
    retry = await v1_client.post("/api/v1/bookings/series", json=payload)
    assert retry.status_code == 201
    assert [row["owner_booking_id"] for row in retry.json()] == [
        row["owner_booking_id"] for row in response.json()
    ]
    first = response.json()[0]["owner_booking_id"]
    booking_path = f"/api/v1/merchants/me/bookings/{first}"
    result = await v1_client.post(booking_path + "/cancel", json={
        "reason": "BUSINESS", "this_and_later": True,
    })
    assert result.status_code == 200
    statuses = list(await db.scalars(select(Booking.booking_status).where(
        Booking.series_id == identifier,
    )))
    assert statuses == ["CANCELLED", "CANCELLED"]
    message = await v1_client.post(booking_path + "/message-preview", json={
        "kind": "CANCELLED_BY_BUSINESS",
    })
    assert message.status_code == 200, message.json()
    assert "Also cancelled: Mon, 14 Jan" in message.json()["text"]
