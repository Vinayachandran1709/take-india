"""Run the class seat and attendance flow using the disposable database."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import Booking
from app.v1_main import app
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client


async def test_workshop_and_guest_attendance_happen_once(v1_client, db, monkeypatch):
    owner = await merchant(db)
    await db.commit()
    now = NOW
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now)
    endpoint = "/api/v1/merchants/me/classes"
    payload = {
        "title": "Practice workshop", "day": "2030-01-07", "start_time": "13:00",
        "end_time": "14:00", "capacity": 4, "price": "100.00", "request_id": str(uuid4()),
    }
    created = await v1_client.post(endpoint + "/workshops", json=payload)
    assert created.status_code == 201, created.json()
    assert (await v1_client.post(endpoint + "/workshops", json=payload)).json() == created.json()

    where = endpoint + "/" + created.json()["id"] + "/2030-01-07"
    scheduled = await v1_client.get(where)
    assert scheduled.status_code == 200, scheduled.json()
    guest_booking = await v1_client.post("/api/v1/bookings/manual", json={
        "request_id": str(uuid4()), "booking_date": "2030-01-07",
        "batch_schedule_id": created.json()["id"], "service_id": scheduled.json()["service_id"],
        "customer_name": "Sample Client", "customer_phone": "+919000000032",
        "seats": 2, "guest_names": ["First guest", "Second guest"],
    })
    assert guest_booking.status_code == 201, guest_booking.json()
    now = NOW + timedelta(hours=8)
    roster = (await v1_client.get(where)).json()
    assert roster["seats"] == 2 and roster["unmarked"] == 2
    assert [person["name"] for person in roster["roster"]] == ["First guest", "Second guest"]
    marked = await v1_client.post(where + "/marks", json={"changes": [
        {"kind": "guest", "id": roster["roster"][0]["id"], "status": "PRESENT"},
        {"kind": "guest", "id": roster["roster"][1]["id"], "status": "ABSENT"},
    ]})
    assert marked.status_code == 200, marked.json()
    marked_roster = (await v1_client.get(where)).json()
    assert marked_roster["present"] == marked_roster["absent"] == 1
    assert marked_roster["unmarked"] == 0
    booking = await db.scalar(select(Booking))
    assert booking.booking_status == "COMPLETED"
