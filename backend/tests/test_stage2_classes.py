"""Run the class seat and attendance flow using the disposable database."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import event, select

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
    visit = f"/api/v1/merchants/me/bookings/{guest_booking.json()['owner_booking_id']}"
    for action, payload in (
        ("attendance", {"attended": True}),
        ("finish", {"attended": True}),
        ("attendance/undo", {}),
    ):
        refused = await v1_client.post(f"{visit}/{action}", json=payload)
        assert refused.status_code == 409 and refused.json()["error"]["code"] == "GROUP_ATTENDANCE"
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

async def test_two_owner_day_views_do_not_add_queries_per_roster_member(
    v1_client, db, session_maker, monkeypatch,
):
    owner = await merchant(db)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    base = "/api/v1/merchants/me"
    workshops = await v1_client.post(base + "/classes/workshops", json={
        "title": "Synthetic capacity test", "day": "2030-01-07", "start_time": "13:00",
        "end_time": "14:00", "capacity": 120, "price": "100", "request_id": str(uuid4()),
    })
    assert workshops.status_code == 201
    identifier = workshops.json()["id"]
    roster_path = f"{base}/classes/{identifier}/2030-01-07"
    offering = (await v1_client.get(roster_path)).json()["service_id"]

    async def add_bookings(count):
        for _ in range(count):
            result = await v1_client.post("/api/v1/bookings/manual", json={
                "request_id": str(uuid4()), "booking_date": "2030-01-07",
                "batch_schedule_id": identifier, "service_id": offering,
                "customer_name": "Synthetic Client", "customer_phone": "9000000032",
            })
            assert result.status_code == 201

    sql_total = 0

    def count_statement(*_):
        nonlocal sql_total
        sql_total += 1

    async def measure(path, **params):
        nonlocal sql_total
        sql_total = 0
        event.listen(engine, "before_cursor_execute", count_statement)
        try:
            response = await v1_client.get(path, params=params)
            assert response.status_code == 200
            return sql_total, response.json()
        finally:
            event.remove(engine, "before_cursor_execute", count_statement)

    engine = session_maker.kw["bind"].sync_engine
    await add_bookings(5)
    day_small, _ = await measure(base + "/today", date="2030-01-07")
    roster_small, initial = await measure(roster_path)
    await add_bookings(95)
    day_large, daily = await measure(base + "/today", date="2030-01-07")
    roster_large, final = await measure(roster_path)
    assert initial["seats"] == 5 and final["seats"] == 100
    assert daily["classes"][0]["seats"] == 100
    assert day_small == day_large and roster_small == roster_large
