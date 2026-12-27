from datetime import date
from uuid import uuid4

from app.models import ScheduleException
from tests.helpers import merchant, monday_hours, service
from tests.test_vertical_workflows import v1_client as v1_client


async def test_public_openings_use_real_slots_and_hide_closed_days(v1_client, db):
    owner = await merchant(db)
    first = await service(db, owner.id, advance="0")
    second = await service(db, owner.id, title="Synthetic extra", advance="0")
    db.add(monday_hours(owner.id))
    await db.commit()
    root = "/api/v1/storefront/" + owner.slug
    reply = await v1_client.get(root + "/opening-times")
    assert reply.status_code == 200
    assert set(reply.json()) == {str(first.id), str(second.id)}
    for option in (first, second):
        regular = await v1_client.get(
            root + "/available-slots",
            params={
                "date": "2030-01-07",
                "service_id": str(option.id),
            },
        )
        start = next(
            row["start_time"] for row in regular.json()["available_slots"] if row["available"]
        )
        assert reply.json()[str(option.id)] == {"date": "2030-01-07", "time": start}
    db.add(ScheduleException(
        merchant_id=owner.id, booking_date=date(2030, 1, 7), kind="BLOCK_DAY",
        resources=["business"], intervals=[[0, 86400]],
        request_id=uuid4(), request_hash="synthetic-closure",
    ))
    await db.commit()
    assert (await v1_client.get(root + "/opening-times")).json() == {}
