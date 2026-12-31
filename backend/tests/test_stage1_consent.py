"""Booking permissions and separate offers preferences on the disposable database."""

from sqlalchemy import select

from app.models import Booking, Customer
from tests.helpers import merchant, monday_hours, service
from tests.test_booking_engine import booking_payload
from tests.test_vertical_workflows import v1_client as v1_client


async def test_offers_choice_survives_unticked_booking_and_can_be_stopped(v1_client, db):
    owner = await merchant(db)
    offering = await service(db, owner.id, advance="0")
    db.add(monday_hours(owner.id))
    await db.commit()
    payload = booking_payload(str(offering.id), whatsapp_consent=True)
    path = "/api/v1/bookings/initiate"
    opted_in = await v1_client.post(path, json={**payload, "offers_consent": True})
    assert opted_in.status_code == 201
    customer = await db.scalar(select(Customer).where(Customer.merchant_id == owner.id))
    first_opt_in = customer.offers_opt_in_at
    assert first_opt_in is not None and customer.offers_opt_in_version == "release-4-a"

    unticked = await v1_client.post(path, json={**payload, "start_time": "11:00"})
    assert unticked.status_code == 201
    await db.refresh(customer)
    assert customer.offers_opt_in_at == first_opt_in and customer.offers_opt_out_at is None
    rows = list(await db.scalars(select(Booking).where(Booking.merchant_id == owner.id)))
    assert len(rows) == 2 and all(row.consent_text_version == "release-4-a" for row in rows)
    url = "/api/v1/manage/" + unticked.json()["management_token"]
    before = (await v1_client.get(url)).json()
    assert before["whatsapp_updates_enabled"] is True and "offers_opted_in" not in before
    assert (await v1_client.post(url + "/whatsapp/stop")).status_code == 200
    await db.refresh(customer)
    assert customer.offers_opt_out_at is not None
    assert (await v1_client.get(url)).json()["whatsapp_updates_enabled"] is False
