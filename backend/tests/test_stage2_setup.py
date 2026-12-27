from uuid import uuid4

from sqlalchemy import func, select

from app.api.dependencies import DatabaseSession, get_current_merchant
from app.models import Merchant, Service
from app.v1_main import app
from tests.helpers import merchant
from tests.test_vertical_workflows import v1_client as v1_client


async def test_setup_is_derived_and_bulk_service_replays(v1_client, db, monkeypatch):
    owner = await merchant(db)
    owner.city, owner.business_vertical = "Synthetic City", "SALON"
    await db.commit()
    owner_id = owner.id

    async def current(db: DatabaseSession):
        return await db.get(Merchant, owner_id)

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, current)
    base = "/api/v1/merchants/me/setup"
    initial = await v1_client.get(base)
    assert initial.json()["steps"] == [True, True, False, False, False, False, False, False]
    collection = {
        "request_id": str(uuid4()),
        "rows": [
            {
                "title": "Haircut",
                "category": "Services",
                "booking_mode": "APPOINTMENT",
                "price": "500",
                "duration_minutes": 45,
            },
            {
                "title": "Colour",
                "category": "Services",
                "booking_mode": "APPOINTMENT",
                "price": "1000",
                "duration_minutes": 60,
            },
        ],
    }
    response = await v1_client.post(base + "/services", json=collection)
    assert response.status_code == 200, response.json()
    assert response.json() == {"created": 2}
    assert (await v1_client.post(base + "/services", json=collection)).json() == response.json()
    assert (
        await db.scalar(select(func.count(Service.id)).where(Service.merchant_id == owner.id)) == 2
    )
    assert (
        await v1_client.put(
            base + "/mark",
            json={
                "mark": "starting_new",
                "request_id": str(uuid4()),
            },
        )
    ).status_code == 200
    assert (await v1_client.get(base)).json()["steps"][6]
    assert (await v1_client.post(base + f"/test/{uuid4()}/cancel")).status_code == 404
