"""Release 3, section 2: faults reported by the founder, on real PostgreSQL."""

import asyncio
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.api.dependencies import DatabaseSession, get_clock, get_current_merchant
from app.api.v1 import billing
from app.core.exceptions import AppError
from app.jobs import data_deletion
from app.models import Merchant, Service, ServiceStaff
from app.schemas.api import ServiceUpdate
from app.v1_main import app
from tests.helpers import assign, merchant, service, staff
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client

BILLING = SimpleNamespace(
    razorpay_key_id="rzp_test_example", razorpay_plan_id="plan_example",
    billing_plan_amount_paise=199900, billing_total_count=120, environment="test",
)


def sign_in(monkeypatch, owner):
    """Load the owner in the request's own session, as the real sign-in does."""
    identifier = owner.id

    async def current(session: DatabaseSession):
        return await session.get(Merchant, identifier)

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, current)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)


# 2.1 ---------------------------------------------------------------------------------

SERVICE_EDITS = {
    "repeat_after_days": 45,
    "before_visit_note": "Bring a towel",
    "demo_seats_per_session": 3,
    "appointment_options": {
        "variants": [{"id": str(uuid4()), "label": "Long hair", "price": "1900",
                      "minutes": 90}],
        "add_ons": [],
    },
    "is_free_demo": True,
    "title": "Changed title",
    "description": "Changed description",
    "category": "Changed category",
    "price": "1600",
    "payment_mode": "NONE",
    "advance_token_amount": "400",
    "duration_minutes": 75,
    "max_capacity": 12,
    "prep_lead_time_hours": 7,
    "reschedule_cutoff_hours": 9,
    "allow_cancellations": False,
    "cancel_cutoff_hours": 11,
    "is_active": False,
    "staff_member_ids": [],
}
# Some values are defined by another one. Only these may move together.
FOLLOWS = {
    "is_free_demo": {"price", "payment_mode", "advance_token_amount"},
    "payment_mode": {"advance_token_amount"},
}


def test_every_service_field_has_an_edit_case():
    assert set(SERVICE_EDITS) | {"booking_mode"} == set(ServiceUpdate.model_fields)


@pytest.mark.parametrize("field", sorted(SERVICE_EDITS))
async def test_partial_service_save_changes_only_the_sent_field(
    v1_client, db, monkeypatch, field,
):
    owner = await merchant(db)
    owner.upi_id, owner.upi_payee_name = "sample@upi", "Sample Payee"
    # With a business-wide rule the three change limits follow that rule instead.
    owner.change_cutoff_hours = None
    batch = field in {"demo_seats_per_session", "max_capacity"}
    item = await service(db, owner.id, mode="BATCH" if batch else "APPOINTMENT", capacity=10)
    helper = await staff(db, owner.id, "Asha")
    item.repeat_after_days, item.before_visit_note = 30, "Come ten minutes early"
    item.prep_lead_time_hours, item.reschedule_cutoff_hours = 2, 4
    item.allow_cancellations, item.cancel_cutoff_hours = True, 6
    item.demo_seats_per_session = 2 if batch else None
    if not batch:
        item.appointment_options = {"variants": [], "add_ons": [
            {"id": str(uuid4()), "label": "Head massage", "price": "200",
             "minutes": 15}]} if field != "is_free_demo" else None
    db.add(assign(item, helper))
    await db.commit()
    sign_in(monkeypatch, owner)
    path = f"/api/v1/services/{item.id}"
    before = (await v1_client.get(path)).json()
    reply = await v1_client.patch(path, json={field: SERVICE_EDITS[field]})
    assert reply.status_code == 200, reply.json()
    after = (await v1_client.get(path)).json()
    assert reply.json() == after
    changed = {name for name in before if before[name] != after[name]} - {"updated_at"}
    assert field in changed
    assert changed - {field} <= FOLLOWS.get(field, set())


# 2.2 ---------------------------------------------------------------------------------


@pytest.mark.parametrize("trial_over", [False, True])
async def test_two_subscribe_requests_return_the_same_subscription(
    v1_client, db, monkeypatch, trial_over,
):
    owner = await merchant(db)
    if trial_over:
        owner.trial_ends_at, owner.subscription_status = NOW - timedelta(days=1), "expired"
    await db.commit()
    sign_in(monkeypatch, owner)
    created = []
    both_loaded = asyncio.Barrier(2)

    async def provider(_settings, method, path, payload=None):
        if path.startswith("/plans/"):
            return {"id": "plan_example", "period": "monthly", "interval": 1,
                    "item": {"amount": 199900, "currency": "INR"}}
        if method == "POST":
            await asyncio.sleep(0.05)
            created.append(f"sub_{len(created) + 1}")
            return {"id": created[-1], "plan_id": "plan_example"}
        return {"id": path.rsplit("/", 1)[1], "plan_id": "plan_example", "status": "created"}

    def configured(_settings):
        return None

    identifier = owner.id

    async def current(session: DatabaseSession):
        row = await session.get(Merchant, identifier)
        await both_loaded.wait()
        return row

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, current)
    monkeypatch.setattr(billing, "get_settings", lambda: BILLING)
    monkeypatch.setattr(billing, "require_billing_config", configured)
    monkeypatch.setattr(billing, "razorpay_request", provider)
    replies = await asyncio.gather(*(
        v1_client.post("/api/v1/billing/subscribe") for _ in range(2)
    ))
    assert [reply.status_code for reply in replies] == [200, 200]
    assert len(created) == 1
    assert {reply.json()["subscription_id"] for reply in replies} == {"sub_1"}
    await db.refresh(owner)
    assert owner.razorpay_subscription_id == "sub_1"
    assert owner.subscription_status == ("expired" if trial_over else "trialing")
    # Checkout was closed. Subscribe opens the same subscription again.
    both_loaded = asyncio.Barrier(1)
    again = await v1_client.post("/api/v1/billing/subscribe")
    assert (again.json()["subscription_id"], len(created)) == ("sub_1", 1)


@pytest.mark.parametrize("ended", ["cancelled", "completed", "expired"])
async def test_an_ended_subscription_is_replaced_by_one_new_one(
    v1_client, db, monkeypatch, ended,
):
    owner = await merchant(db)
    owner.trial_ends_at, owner.subscription_status = NOW - timedelta(days=90), "expired"
    # An old subscription may have no saved plan.
    owner.razorpay_subscription_id, owner.subscription_plan_id = "sub_old", None
    await db.commit()
    sign_in(monkeypatch, owner)

    async def provider(_settings, method, path, payload=None):
        if path.startswith("/plans/"):
            return {"id": "plan_example", "period": "monthly", "interval": 1,
                    "item": {"amount": 199900, "currency": "INR"}}
        if method == "POST":
            return {"id": "sub_new", "plan_id": "plan_example"}
        return {"id": "sub_old", "plan_id": "plan_old", "status": ended}

    monkeypatch.setattr(billing, "get_settings", lambda: BILLING)
    monkeypatch.setattr(billing, "require_billing_config", lambda _settings: None)
    monkeypatch.setattr(billing, "razorpay_request", provider)
    reply = await v1_client.post("/api/v1/billing/subscribe")
    assert (reply.status_code, reply.json()["subscription_id"]) == (200, "sub_new")


# 2.3 ---------------------------------------------------------------------------------


async def delete_business(owner, session_maker):
    args = data_deletion.arguments([
        "--merchant", "--merchant-slug", owner.slug, "--apply", "--confirm", owner.slug,
    ])
    return await data_deletion.run_operator(args, BILLING, session_maker, NOW)


async def test_deleting_a_business_cancels_its_subscription(db, session_maker, monkeypatch):
    owner = await merchant(db)
    owner.razorpay_subscription_id, owner.subscription_status = "sub_live", "active"
    await db.commit()
    identifier, calls = owner.id, []

    async def provider(_settings, method, path, payload=None):
        calls.append((method, path, payload))
        return {"id": "sub_live", "status": "active" if method == "GET" else "cancelled"}

    monkeypatch.setattr(data_deletion, "provider_request", provider, raising=False)
    status, result = await delete_business(owner, session_maker)
    assert status == 0 and result["mode"] == "applied"
    assert calls == [
        ("GET", "/subscriptions/sub_live", None),
        ("POST", "/subscriptions/sub_live/cancel", {"cancel_at_cycle_end": False}),
    ]
    db.expire_all()
    assert await db.scalar(select(Merchant.id).where(Merchant.id == identifier)) is None


@pytest.mark.parametrize("fault", ["unavailable", "still_active"])
async def test_business_stays_when_its_subscription_cannot_be_cancelled(
    db, session_maker, monkeypatch, fault,
):
    owner = await merchant(db)
    item = await service(db, owner.id)
    owner.razorpay_subscription_id, owner.subscription_status = "sub_live", "active"
    await db.commit()
    kept = owner.id, item.id

    async def provider(_settings, method, path, payload=None):
        if fault == "unavailable":
            raise AppError("BILLING_UNAVAILABLE", "Billing provider is unavailable", 503)
        return {"id": "sub_live", "status": "active"}

    monkeypatch.setattr(data_deletion, "provider_request", provider, raising=False)
    status, result = await delete_business(owner, session_maker)
    assert status == 2 and result["mode"] == "stopped"
    assert "Razorpay" in result["reason"] and "Nothing was deleted" in result["reason"]
    db.expire_all()
    assert await db.scalar(select(Merchant.slug).where(Merchant.id == kept[0])) == "test-studio"
    assert await db.scalar(select(Service.price).where(Service.id == kept[1])) == Decimal("1500")
    assert await db.scalar(select(ServiceStaff.service_id)) is None
