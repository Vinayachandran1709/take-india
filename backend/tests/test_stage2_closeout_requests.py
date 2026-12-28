from datetime import timedelta

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import ClientPlan, PlanDue
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.helpers import merchant, service
from tests.test_vertical_workflows import v1_client as v1_client

OWNER = "/api/v1/merchants/me"


async def setup_offer(v1_client, db, monkeypatch, *, upi=True):
    owner = await merchant(db)
    if upi:
        owner.upi_id, owner.upi_payee_name = "localfixture@upi", "Local fixture"
    offering = await service(db, owner.id, advance="0")
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    now = [FIXED_NOW]
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now[0])
    offer = await v1_client.post(OWNER + "/plan-offers", json={
        "name": "Local monthly plan", "kind": "MONTHLY", "price": "500", "months": 1,
        "service_ids": [str(offering.id)],
    })
    assert offer.status_code == 201
    return owner, now, f"/api/v1/storefront/{owner.slug}/plans/{offer.json()['id']}"


async def join(v1_client, path, **extra):
    return await v1_client.post(path, json={
        "customer_name": "Local plan client", "customer_phone": "9000000001",
        "starts_on": "2030-01-07", "turnstile_token": "local-fixture", **extra,
    })


async def test_expired_upi_request_is_hidden_and_replaced_atomically(v1_client, db, monkeypatch):
    owner, now, path = await setup_offer(v1_client, db, monkeypatch)
    before = await join(v1_client, path)
    assert before.status_code == 201
    expired = await db.scalar(select(ClientPlan).where(ClientPlan.merchant_id == owner.id))
    await db.refresh(expired)
    now[0] += timedelta(minutes=15)
    today = await v1_client.get(OWNER + "/today")
    assert today.json()["attention_count"] == 0
    again = await join(v1_client, path)
    assert again.status_code == 201
    assert expired.id is not None
    await db.refresh(expired)
    old_due = await db.scalar(select(PlanDue).where(PlanDue.client_plan_id == expired.id))
    assert expired.status == "DECLINED"
    assert old_due.status == "EXPIRED" and old_due.closed_at == now[0]


async def test_owner_request_without_upi_stays_open(v1_client, db, monkeypatch):
    _, now, path = await setup_offer(v1_client, db, monkeypatch, upi=False)
    before = await join(v1_client, path)
    assert before.status_code == 201 and before.json()["payment"] is None
    now[0] += timedelta(minutes=20)
    assert (await v1_client.get(OWNER + "/today")).json()["attention_count"] == 1
    again = await join(v1_client, path)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "PLAN_REQUEST_EXISTS"
