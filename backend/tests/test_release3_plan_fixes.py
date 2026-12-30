"""Release 3, section 2: plan payments and requests, on real PostgreSQL."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import (
    BatchSchedule,
    ClientPlan,
    Customer,
    MoneyEntry,
    Person,
    PlanBatch,
    PlanDue,
)
from app.services.plans import create_plan_link
from app.v1_main import app
from tests.helpers import merchant, service
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client

ME = "/api/v1/merchants/me"


async def plan_with(db, monkeypatch, *, status="ACTIVE", due=None, kind="MONTHLY", **terms):
    owner = await merchant(db)
    owner.upi_id, owner.upi_payee_name = "sample@upi", "Sample Payee"
    client = Customer(merchant_id=owner.id, full_name="Plan Client", phone_number="+919000000003")
    db.add(client)
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=client.id, name="Plan Client")
    db.add(person)
    await db.flush()
    values = {"months": 1} if kind == "MONTHLY" else {
        "sessions": 10, "sessions_total": 10, "valid_days": 60, "ends_on": date(2030, 3, 1),
    }
    plan = ClientPlan(
        merchant_id=owner.id, customer_id=client.id, person_id=person.id, name="Sample plan",
        kind=kind, price=Decimal("1200"), source="STORE", status=status,
        starts_on=date(2030, 1, 7), **(values | terms),
    )
    db.add(plan)
    await db.flush()
    token = create_plan_link(db, plan)
    payment = None
    if due:
        payment = PlanDue(
            merchant_id=owner.id, client_plan_id=plan.id, amount=Decimal("1200"), status=due,
            reference="TP-" + uuid4().hex[:20], expires_at=NOW + timedelta(minutes=15),
            claimed_at=NOW if due == "CLAIMED" else None, upi_id="sample@upi",
            payee_name="Sample Payee",
        )
        db.add(payment)
    await db.commit()
    clock = SimpleNamespace(now=NOW)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: clock.now)
    return SimpleNamespace(owner=owner, plan=plan, due=payment, token=token, clock=clock,
                           path=f"{ME}/plans/{plan.id}")


async def entries(db, plan):
    return list(await db.scalars(select(MoneyEntry).where(
        MoneyEntry.client_plan_id == plan.id).order_by(MoneyEntry.created_at)))


# 2.4


async def test_plan_payment_saves_the_amount_the_owner_entered(v1_client, db, monkeypatch):
    case = await plan_with(db, monkeypatch, due="CLAIMED")
    shown = (await v1_client.get(case.path)).json()["due"]
    assert shown["amount"] == "1200.00"
    body = {"action": "RECEIVED", "due_id": str(case.due.id),
            "payment": {"amount": "1000", "method": "UPI", "request_id": str(case.due.id)}}
    for _ in range(2):
        assert (await v1_client.post(case.path + "/decision", json=body)).status_code == 200
    saved = await entries(db, case.plan)
    assert [(row.amount, row.method) for row in saved] == [(Decimal("1000.00"), "UPI")]


async def test_received_from_today_uses_the_requested_amount(v1_client, db, monkeypatch):
    case = await plan_with(db, monkeypatch, due="CLAIMED")
    reply = await v1_client.post(case.path + "/decision", json={
        "action": "RECEIVED", "due_id": str(case.due.id)})
    assert reply.status_code == 200
    assert [row.amount for row in await entries(db, case.plan)] == [Decimal("1200.00")]


# 2.5


async def test_plan_with_a_payment_waiting_cannot_be_ended(v1_client, db, monkeypatch):
    case = await plan_with(db, monkeypatch, due="CLAIMED")
    reply = await v1_client.post(case.path + "/end", json={"last_day": "2030-01-07"})
    assert reply.status_code == 409
    assert reply.json()["error"]["message"] == "Check the payment first."
    await db.refresh(case.plan)
    assert case.plan.status == "ACTIVE"
    await v1_client.post(case.path + "/decision", json={
        "action": "NOT_RECEIVED", "due_id": str(case.due.id)})
    reply = await v1_client.post(case.path + "/end", json={"last_day": "2030-01-07"})
    assert reply.status_code == 200 and reply.json()["status"] == "ENDED"


async def test_payment_reported_after_the_plan_ended_is_recorded_only(
    v1_client, db, monkeypatch,
):
    case = await plan_with(db, monkeypatch, due="AWAITING", paid_till=date(2030, 1, 31))
    assert (await v1_client.post(
        case.path + "/end", json={"last_day": "2030-01-08"})).status_code == 200
    claim = await v1_client.post(f"/api/v1/plans/{case.token}/payment-claim", json={})
    assert claim.status_code == 200, claim.json()
    reply = await v1_client.post(case.path + "/decision", json={
        "action": "RECEIVED", "due_id": str(case.due.id)})
    assert reply.status_code == 200 and reply.json()["status"] == "ENDED"
    await db.refresh(case.plan)
    assert (case.plan.ends_on, case.plan.paid_till) == (date(2030, 1, 8), date(2030, 1, 31))
    assert [row.amount for row in await entries(db, case.plan)] == [Decimal("1200.00")]


# 2.6


@pytest.mark.parametrize("kind", ["MONTHLY", "SESSIONS"])
async def test_entered_by_mistake_keeps_an_ended_plan_ended(v1_client, db, monkeypatch, kind):
    case = await plan_with(db, monkeypatch, kind=kind)
    paid = await v1_client.post(case.path + "/decision", json={"action": "RECEIVED", "payment": {
        "amount": "1200", "method": "CASH", "request_id": str(uuid4())}})
    assert paid.status_code == 200
    ended = await v1_client.post(case.path + "/end", json={"last_day": "2030-01-08"})
    assert ended.status_code == 200
    entry = (await entries(db, case.plan))[0]
    reply = await v1_client.post(f"{case.path}/money/{entry.id}/void")
    assert reply.status_code == 200 and reply.json()["status"] == "ENDED"
    await db.refresh(case.plan)
    await db.refresh(entry)
    assert case.plan.status == "ENDED" and case.plan.ends_on == date(2030, 1, 8)
    assert entry.voided_at is not None
    assert case.plan.paid_till is None
    assert case.plan.sessions_total == (10 if kind == "SESSIONS" else 0)


async def test_entered_by_mistake_keeps_a_declined_plan_declined(v1_client, db, monkeypatch):
    case = await plan_with(db, monkeypatch, status="REQUESTED")
    await v1_client.post(case.path + "/decision", json={"action": "RECEIVED", "payment": {
        "amount": "1200", "method": "CASH", "request_id": str(uuid4())}})
    entry = (await entries(db, case.plan))[0]
    await db.refresh(case.plan)
    case.plan.status = "DECLINED"
    await db.commit()
    reply = await v1_client.post(f"{case.path}/money/{entry.id}/void")
    assert reply.status_code == 200 and reply.json()["status"] == "DECLINED"


# 2.7


async def test_declined_request_can_still_report_an_open_payment(v1_client, db, monkeypatch):
    case = await plan_with(db, monkeypatch, status="REQUESTED", due="AWAITING")
    declined = await v1_client.post(case.path + "/decision", json={"action": "DECLINE"})
    assert declined.json()["status"] == "DECLINED"
    page = await v1_client.get(f"/api/v1/plans/{case.token}")
    assert page.status_code == 200 and page.json()["due"]["status"] == "AWAITING"
    claim = await v1_client.post(f"/api/v1/plans/{case.token}/payment-claim",
                                 json={"transaction_reference": "123456789012"})
    assert claim.status_code == 200, claim.json()
    today = (await v1_client.get(ME + "/today")).json()
    assert [(card["kind"], card["due_id"]) for card in today["attention"]] == [
        ("plan_payment", str(case.due.id))]
    accepted = await v1_client.post(case.path + "/decision", json={
        "action": "RECEIVED", "due_id": str(case.due.id)})
    assert accepted.status_code == 200 and accepted.json()["status"] == "ACTIVE"


async def test_declined_request_closes_when_its_payment_time_is_over(
    v1_client, db, monkeypatch,
):
    case = await plan_with(db, monkeypatch, status="REQUESTED", due="AWAITING")
    await v1_client.post(case.path + "/decision", json={"action": "DECLINE"})
    case.clock.now = NOW + timedelta(minutes=16)
    assert (await v1_client.get(f"/api/v1/plans/{case.token}")).status_code == 404
    late = await v1_client.post(f"/api/v1/plans/{case.token}/payment-claim", json={})
    assert late.status_code == 404


async def test_reported_payment_must_be_checked_before_declining(v1_client, db, monkeypatch):
    case = await plan_with(db, monkeypatch, status="REQUESTED", due="CLAIMED")
    reply = await v1_client.post(case.path + "/decision", json={"action": "DECLINE"})
    assert reply.status_code == 409
    assert reply.json()["error"]["message"] == "Check the payment first."


async def test_paid_declined_request_does_not_take_a_full_class_silently(
    v1_client, db, monkeypatch,
):
    case = await plan_with(db, monkeypatch, status="REQUESTED", due="AWAITING")
    yoga = await service(db, case.owner.id, mode="BATCH", capacity=1, advance="0")
    batch = BatchSchedule(
        merchant_id=case.owner.id, service_id=yoga.id, day_of_week=2,
        start_time=NOW.replace(hour=7).time(), end_time=NOW.replace(hour=8).time(),
        max_capacity=1, is_active=True,
    )
    db.add(batch)
    await db.flush()
    other = ClientPlan(
        merchant_id=case.owner.id, customer_id=case.plan.customer_id,
        person_id=case.plan.person_id, name="Other plan", kind="MONTHLY", months=1,
        price=Decimal("1200"), source="OWNER", status="ACTIVE", starts_on=date(2030, 1, 7),
    )
    db.add(other)
    await db.flush()
    db.add_all([PlanBatch(merchant_id=case.owner.id, client_plan_id=item.id,
                          batch_schedule_id=batch.id, from_date=date(2030, 1, 7))
                for item in (case.plan, other)])
    await db.commit()
    await v1_client.post(case.path + "/decision", json={"action": "DECLINE"})
    await v1_client.post(f"/api/v1/plans/{case.token}/payment-claim", json={})
    body = {"action": "RECEIVED", "due_id": str(case.due.id)}
    full = await v1_client.post(case.path + "/decision", json=body)
    assert full.status_code == 409 and full.json()["error"]["code"] == "BATCH_FULL"
    allowed = await v1_client.post(case.path + "/decision", json={**body, "over_capacity": True})
    assert allowed.status_code == 200 and allowed.json()["status"] == "ACTIVE"
