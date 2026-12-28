"""Stage 2 Today route through the real guarded PostgreSQL API."""

from datetime import timedelta

from app.api.dependencies import get_clock, get_current_merchant
from app.models.enums import BookingStatus
from app.v1_main import app
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_finished_visits_stay_in_today_and_are_tenant_scoped(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    other = await merchant(db, slug="other-business", email="other@example.invalid")
    await db.commit()
    clock = NOW + timedelta(hours=6)
    active = owner
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: clock)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: active)
    url = "/api/v1/merchants/me/today"

    response = await v1_client.get(url)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()
    assert data["today_count"] == 1
    assert [row["id"] for row in data["visits"]] == [str(booking.id)]
    booking.booking_status = BookingStatus.COMPLETED
    booking.attendance_marked_at = clock
    await db.commit()

    completed = await v1_client.get(url)
    assert completed.json()["visits"][0]["booking_status"] == "COMPLETED"
    assert (await v1_client.get(url, params={"date": "2030-01-09"})).status_code == 422
    calendar_day = await v1_client.get(
        url, params={"date": "2030-01-09", "calendar_day": "true"},
    )
    assert calendar_day.status_code == 200 and calendar_day.headers["Cache-Control"] == "no-store"
    assert calendar_day.json()["date"] == "2030-01-09"
    assert calendar_day.json()["attention"] == [] and calendar_day.json()["follow_up"] == {}
    assert (await v1_client.get(url, params={"date": "2030-01-08"})).json()["visits"] == []

    active = other
    assert (await v1_client.get(url)).json()["visits"] == []
    active = owner
    booking.booking_status = BookingStatus.CANCELLED
    await db.commit()
    cancelled = (await v1_client.get(url)).json()
    assert cancelled["visits"] == []
    assert cancelled["cancelled"] == 1
    owner.trial_ends_at = NOW - timedelta(days=1)
    await db.commit()
    assert (await v1_client.get(url)).status_code == 403

async def test_calendar_counts_and_closed_hours_stay_inside_the_owner(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    other = await merchant(db, slug="calendar-other", email="calendar-other@example.invalid")
    await db.commit()
    active = owner
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: active)
    url = "/api/v1/merchants/me/calendar"
    result = await v1_client.get(url, params={"from": "2030-01-06", "to": "2030-01-08"})
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    assert [day["visits"] for day in result.json()["days"]] == [0, 1, 0]
    too_wide = await v1_client.get(url, params={"from": "2030-01-01", "to": "2030-03-01"})
    assert too_wide.status_code == 422
    active = other
    other_result = await v1_client.get(url, params={"from": "2030-01-06", "to": "2030-01-08"})
    assert [day["visits"] for day in other_result.json()["days"]] == [0, 0, 0]
    detail = f"/api/v1/merchants/me/bookings/{booking.id}"
    assert (await v1_client.get(detail)).status_code == 404
    active = owner
    found = await v1_client.get(detail)
    assert found.status_code == 200 and found.headers["Cache-Control"] == "no-store"
    assert found.json()["money"] == []
