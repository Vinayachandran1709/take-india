from datetime import date, time, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import (
    BatchSchedule,
    Booking,
    ClassMark,
    ClientPlan,
    Customer,
    CustomerMessageTask,
    MessageLog,
    MoneyEntry,
    Person,
    PlanUse,
    ScheduleException,
    Service,
)
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.helpers import merchant, monday_hours, service
from tests.test_stage2_closeout_requests import OWNER, join, setup_class
from tests.test_vertical_workflows import v1_client as v1_client


async def session_fixture(v1_client, db, monkeypatch, *, start=FIXED_NOW):
    owner = await merchant(db)
    customer = Customer(
        merchant_id=owner.id, full_name="Local session client", phone_number="+919000000001",
        messages_ok_at=FIXED_NOW, messages_ok_version="stage-1-a",
    )
    offering = await service(db, owner.id, advance="0")
    db.add_all([customer, monday_hours(owner.id)])
    await db.flush()
    person = Person(merchant_id=owner.id, customer_id=customer.id, name=customer.full_name)
    db.add(person)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    now = [start]
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now[0])
    offer = await v1_client.post(OWNER + "/plan-offers", json={
        "name": "Sample sessions", "kind": "SESSIONS", "price": "200",
        "sessions": 1, "valid_days": 30, "service_ids": [str(offering.id)],
    })
    assert offer.status_code == 201
    plan = await v1_client.post(OWNER + "/plans", json={
        "offer_id": offer.json()["id"], "person_id": str(person.id),
        "starts_on": "2030-01-07", "request_id": str(uuid4()),
        "payment": {"amount": "200", "method": "CASH", "request_id": str(uuid4())},
    })
    assert plan.status_code == 201
    path = f"{OWNER}/plans/{plan.json()['id']}"
    link = await v1_client.post(path + "/link")
    assert link.status_code == 200
    token = link.json()["url"].rsplit("/", 1)[-1]
    booking = {
        "token": token, "service_id": str(offering.id), "booking_date": "2030-01-07",
        "start_time": "10:00",
    }
    return owner, customer, now, path, booking


async def test_plan_booking_prepares_consent_only_customer_draft_and_owner_alert(
    v1_client, db, monkeypatch,
):
    async def no_network(*_):
        return None

    monkeypatch.setattr("app.api.v1.public_plans.deliver_owner_alert", no_network)
    owner, customer, _, path, booking = await session_fixture(v1_client, db, monkeypatch)
    created = await v1_client.post("/api/v1/plans/book", json=booking)
    assert created.status_code == 201
    visit = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    row = await db.scalar(select(MessageLog).where(
        MessageLog.merchant_id == owner.id, MessageLog.booking_id == visit.id,
    ))
    draft = await db.scalar(select(CustomerMessageTask).where(
        CustomerMessageTask.merchant_id == owner.id, CustomerMessageTask.booking_id == visit.id,
    ))
    assert row is not None and row.payload["parameters"][3] == "Uses plan: Sample sessions"
    assert draft is not None and draft.kind == "CONFIRMED"
    adjusted = await v1_client.post(path + "/sessions", json={
        "change": 1, "reason": "Local test session", "request_id": str(uuid4()),
    })
    assert adjusted.status_code == 200
    await db.refresh(customer)
    customer.messages_ok_at = None
    await db.commit()
    created = await v1_client.post("/api/v1/plans/book", json={**booking, "start_time": "15:00"})
    assert created.status_code == 201
    second = await db.scalar(select(Booking).where(
        Booking.merchant_id == owner.id, Booking.id != visit.id,
    ))
    assert await db.scalar(select(CustomerMessageTask.id).where(
        CustomerMessageTask.merchant_id == owner.id, CustomerMessageTask.booking_id == second.id,
    )) is None


async def test_monthly_history_is_private_and_shown_in_client_history(v1_client, db, monkeypatch):
    owner, _, batch, _, path = await setup_class(v1_client, db, monkeypatch)
    joined = await join(v1_client, path, batch_ids=[str(batch.id)])
    assert joined.status_code == 201
    plan = await db.scalar(select(ClientPlan).where(ClientPlan.merchant_id == owner.id))
    plan.status = "ACTIVE"
    db.add_all([
        ClassMark(merchant_id=owner.id, client_plan_id=plan.id, batch_schedule_id=batch.id,
                  class_date=day, status=status, marked_at=FIXED_NOW)
        for day, status in [(date(2030, 1, 7), "PRESENT"), (date(2030, 1, 14), "ABSENT")]
    ])
    await db.commit()
    private = await v1_client.get("/api/v1/plans/" + joined.json()["token"])
    profile = await v1_client.get(f"{OWNER}/clients/{plan.customer_id}")
    assert [row["status"] for row in private.json()["history"]] == ["DID_NOT_COME", "CAME"]
    assert [row["status"] for row in profile.json()["past"]] == ["DID_NOT_COME", "CAME"]
    assert profile.json()["past_count"] == 2


async def test_past_unmarked_visit_reserves_session_and_prevents_void(v1_client, db, monkeypatch):
    owner, _, now, path, booking = await session_fixture(
        v1_client, db, monkeypatch, start=FIXED_NOW + timedelta(days=1),
    )
    booked = await v1_client.post("/api/v1/plans/book", json=booking)
    assert booked.status_code == 201
    now[0] += timedelta(hours=6)
    view = await v1_client.get(path)
    assert view.json()["sessions_left"] == 1 and view.json()["free_to_book"] == 0
    receipt = await db.scalar(select(MoneyEntry).where(MoneyEntry.merchant_id == owner.id))
    refused = await v1_client.post(f"{path}/money/{receipt.id}/void")
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == "Some of these sessions are already used."


async def test_repeat_session_adjustment_changes_balance_once(v1_client, db, monkeypatch):
    _, _, _, path, _ = await session_fixture(v1_client, db, monkeypatch)
    input = {"change": 1, "reason": "Local test session", "request_id": str(uuid4())}
    first = await v1_client.post(path + "/sessions", json=input)
    second = await v1_client.post(path + "/sessions", json=input)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() == {"sessions_left": 2}



@pytest.mark.parametrize("allowed", [True, False])
async def test_paid_plan_prepares_a_ready_message_only_with_consent(
    v1_client, db, monkeypatch, allowed,
):
    owner, customer, _, path, _ = await session_fixture(v1_client, db, monkeypatch)
    if not allowed:
        customer.messages_stopped_at = customer.messages_ok_at + timedelta(seconds=1)
        await db.commit()
    paid = await v1_client.post(path + "/decision", json={
        "action": "RECEIVED",
        "payment": {"amount": "200", "method": "CASH", "request_id": str(uuid4())},
    })
    assert paid.status_code == 200
    assert paid.json() == {"status": "ACTIVE", "can_prepare_message": allowed}
    preview = await v1_client.post(path + "/message-preview", json={"kind": "PLAN_READY"})
    if allowed:
        assert preview.status_code == 200
        assert preview.json()["text"].startswith(
            f"Hi Local, Sample sessions at {owner.business_name} is active."
        )
        assert "is active. 2 sessions, use them by" in preview.json()["text"]
    else:
        assert preview.status_code == 409
        assert preview.json()["error"]["code"] == "NO_CONSENT"



async def test_session_student_not_seen_requires_prior_attendance_and_recent_open_class(
    v1_client, db, monkeypatch,
):
    owner, _, now, _, booking = await session_fixture(v1_client, db, monkeypatch)
    from uuid import UUID

    batch = BatchSchedule(
        merchant_id=owner.id, service_id=UUID(booking["service_id"]), day_of_week=1,
        start_time=time(12), end_time=time(13), max_capacity=3,
    )
    db.add(batch)
    await db.commit()
    created = await v1_client.post("/api/v1/plans/book", json=booking)
    assert created.status_code == 201
    row = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    row.batch_schedule_id = batch.id
    row.booking_status = "COMPLETED"
    row.attendance_marked_at = FIXED_NOW + timedelta(days=1, hours=7)
    await db.commit()
    now[0] += timedelta(days=9)
    path = OWNER + "/follow-up?tab=not-seen"
    observed = await v1_client.get(path)
    assert observed.status_code == 200
    assert observed.json()["counts"]["not-seen"] == 1
    assert len(observed.json()["items"]) == 1
    assert (await v1_client.get(OWNER + "/clients?view=not-seen")).json()["total"] == 1
    db.add(ScheduleException(
        merchant_id=owner.id, booking_date=date(2030, 1, 14),
        kind="CANCEL_SESSION", batch_schedule_id=batch.id,
        resources=[], intervals=[], request_id=uuid4(), request_hash="closeout-not-seen",
    ))
    await db.commit()
    assert (await v1_client.get(path)).json()["items"] == []
    assert (await v1_client.get(OWNER + "/clients?view=not-seen")).json()["total"] == 0



async def test_plan_drafts_exact_text_for_one_session_and_another_person(
    v1_client, db, monkeypatch,
):
    owner, customer, _, path, _ = await session_fixture(v1_client, db, monkeypatch)
    household = await db.scalar(select(Person).where(Person.customer_id == customer.id))
    household.name = "Sample child"
    await db.commit()
    drafts = {
        "SESSIONS_LEFT": (
            "Hi Local, 1 session is left in Sample sessions for Sample child "
            f"at {owner.business_name}.",
            "Renew: ",
        ),
        "PLAN_READY": (
            f"Hi Local, Sample sessions for Sample child at {owner.business_name} is active. "
            "1 session, use it by 6 Feb.",
            "See your plan: ",
        ),
    }
    for kind, (opening, label) in drafts.items():
        draft = await v1_client.post(path + "/message-preview", json={"kind": kind})
        assert draft.status_code == 200, kind
        head, tail = draft.json()["text"].split("\n\n")
        assert head == opening
        assert tail.startswith(label) and "/plan/" in tail
        assert len(tail.rsplit("/plan/", 1)[1]) == 43


async def test_monthly_draft_switches_to_late_and_private_link_expires_after_sixty_days(
    v1_client, db, monkeypatch,
):
    from tests.test_stage2_closeout_requests import setup_offer

    owner, now, offer = await setup_offer(v1_client, db, monkeypatch)
    joined = await join(v1_client, offer, whatsapp_consent=True)
    assert joined.status_code == 201
    plan = await db.scalar(select(ClientPlan).where(ClientPlan.merchant_id == owner.id))
    path = f"{OWNER}/plans/{plan.id}"
    paid = await v1_client.post(path + "/decision", json={
        "action": "RECEIVED", "payment": {
            "amount": "500", "method": "CASH", "covers_till": "2030-01-12",
            "request_id": str(uuid4()),
        },
    })
    assert paid.status_code == 200
    for when, instant in (("is", FIXED_NOW), ("was", FIXED_NOW + timedelta(days=8))):
        now[0] = instant
        draft = await v1_client.post(path + "/message-preview", json={"kind": "FEE_DUE"})
        assert draft.status_code == 200
        head, tail = draft.json()["text"].split("\n\n")
        assert head == (
            f"Hi Local, the fee for Local monthly plan at {owner.business_name} "
            f"{when} due on 13 Jan: ₹500."
        )
        assert tail.startswith("See and pay: ") and len(tail.rsplit("/plan/", 1)[1]) == 43
    saved = await v1_client.post(path + "/end", json={
        "last_day": "2030-01-14", "keep": [], "cancel": [],
    })
    assert saved.status_code == 200
    private = "/api/v1/plans/" + joined.json()["token"]
    now[0] += timedelta(days=60)
    assert (await v1_client.get(private)).status_code == 200
    now[0] += timedelta(seconds=1)
    assert (await v1_client.get(private)).status_code == 404



async def test_cancelling_a_class_does_not_use_a_session_or_allow_marking(
    v1_client, db, monkeypatch,
):
    from uuid import UUID

    owner, _, now, path, booking = await session_fixture(v1_client, db, monkeypatch)
    offering_id = UUID(booking["service_id"])
    offering = await db.get(Service, offering_id)
    offering.booking_mode = "BATCH"
    offering.max_capacity = 4
    class_day = BatchSchedule(
        merchant_id=owner.id, service_id=offering_id, day_of_week=1,
        start_time=time(13), end_time=time(14), max_capacity=4,
    )
    db.add(class_day)
    await db.commit()
    reserved = await v1_client.post("/api/v1/plans/book", json={
        **booking, "start_time": None, "batch_schedule_id": str(class_day.id),
    })
    assert reserved.status_code == 201
    visit = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    operation = {"action": "create", "request_id": str(uuid4()), "draft": {
        "kind": "CANCEL_SESSION", "booking_date": "2030-01-07", "service_id": str(offering_id),
        "batch_schedule_id": str(class_day.id),
    }}
    preview = await v1_client.post(OWNER + "/schedule-exceptions/preview", json=operation)
    assert preview.status_code == 200
    closed = await v1_client.post(OWNER + "/schedule-exceptions/confirm", json={
        "operation": operation, "preview_hash": preview.json()["preview_hash"],
        "confirm_cancellations": True,
    })
    assert closed.status_code == 200
    now[0] += timedelta(days=1, hours=8)
    marks = await v1_client.post(f"{OWNER}/classes/{class_day.id}/2030-01-07/marks", json={
        "changes": [{"kind": "booking", "id": str(visit.id), "status": "PRESENT"}],
    })
    assert marks.status_code in {404, 409}
    await db.refresh(visit)
    assert visit.booking_status == "CANCELLED"
    assert (await v1_client.get(path)).json()["sessions_left"] == 1
    assert await db.scalar(select(PlanUse.id).where(PlanUse.booking_id == visit.id)) is None



async def test_ending_a_plan_preserves_the_chosen_visit_and_cancels_the_other(
    v1_client, db, monkeypatch,
):
    owner, _, now, path, booking = await session_fixture(v1_client, db, monkeypatch)
    paid = await v1_client.post(path + "/decision", json={
        "action": "RECEIVED",
        "payment": {"amount": "200", "method": "CASH", "request_id": str(uuid4())},
    })
    assert paid.status_code == 200
    for start in ("10:00", "13:00"):
        booked = await v1_client.post("/api/v1/plans/book", json={**booking, "start_time": start})
        assert booked.status_code == 201
    plan = await db.scalar(select(ClientPlan).where(ClientPlan.merchant_id == owner.id))
    assert plan.sessions_total == 2 and plan.ends_on == date(2030, 2, 6)
    visits = list(await db.scalars(select(Booking).where(
        Booking.client_plan_id == plan.id,
    ).order_by(Booking.start_time)))
    refused = await v1_client.post(path + "/end", json={
        "last_day": "2030-01-06", "keep": [], "cancel": [],
    })
    assert refused.status_code == 409
    ended = await v1_client.post(path + "/end", json={
        "last_day": "2030-01-06", "keep": [str(visits[0].id)], "cancel": [str(visits[1].id)],
    })
    assert ended.status_code == 200
    for row in visits:
        await db.refresh(row)
    assert [row.booking_status for row in visits] == ["CONFIRMED", "CANCELLED"]
    await db.refresh(plan)
    assert plan.status == "ENDED" and plan.ended_at == now[0]


async def test_client_export_includes_people_and_plans_and_escapes_text(v1_client, db, monkeypatch):
    from csv import DictReader
    from io import StringIO

    _, customer, _, _, _ = await session_fixture(v1_client, db, monkeypatch)
    person = await db.scalar(select(Person).where(Person.customer_id == customer.id))
    person.name = "=Synthetic child"
    await db.commit()
    reply = await v1_client.get(OWNER + "/clients/export.csv")
    assert reply.status_code == 200
    rows = list(DictReader(StringIO(reply.text)))
    assert len(rows) == 1
    assert rows[0]["Person"] == "'=Synthetic child"
    assert rows[0]["Plan"] == "Sample sessions"
    assert rows[0]["Sessions left"] == "1" and rows[0]["Paid till"] == ""
