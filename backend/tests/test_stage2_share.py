from uuid import uuid4

from app.api.dependencies import get_clock, get_current_merchant
from app.v1_main import app
from tests.helpers import monday_hours
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_share_shows_real_available_times_without_client_data(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    db.add(monday_hours(owner.id))
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    share = "/api/v1/merchants/me/share"
    times = await v1_client.get(share + "/free-times", params={
        "service_id": str(booking.service_id), "day": "2030-01-07",
    })
    assert times.status_code == 200, times.json()
    text = times.json()["text"]
    assert text.startswith("Free today for ") and "Book here:" in text
    assert "10:00 AM" not in text
    assert len(text.split("Book here:")[0].split(", ")) <= 8
    assert "Sample customer" not in text
    denied = await v1_client.get(share + "/free-times", params={
        "service_id": str(uuid4()), "day": "2030-01-07",
    })
    assert denied.status_code == 404
    group = await v1_client.get(share + "/group", params={"kind": "tomorrow"})
    assert group.status_code == 200
    assert "No classes scheduled." in group.json()["text"]
