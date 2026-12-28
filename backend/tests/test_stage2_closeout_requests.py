from datetime import date, time, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.models import BatchSchedule, Booking, ClientPlan, PlanBatch, PlanDue, ScheduleException
from app.models.enums import BookingMode
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.helpers import merchant, monday_hours, service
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

async def setup_class(v1_client, db, monkeypatch):
    owner = await merchant(db)
    owner.upi_id, owner.upi_payee_name = "localfixture@upi", "Local fixture"
    offering = await service(db, owner.id, mode=BookingMode.BATCH, capacity=1, advance="0")
    batch = BatchSchedule(
        merchant_id=owner.id, service_id=offering.id, day_of_week=1,
        start_time=time(13), end_time=time(14), max_capacity=1,
    )
    db.add_all([batch, monday_hours(owner.id)])
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    now = [FIXED_NOW]
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: now[0])
    offer = await v1_client.post(OWNER + "/plan-offers", json={
        "name": "Local class plan", "kind": "MONTHLY", "price": "500", "months": 1,
        "service_ids": [str(offering.id)],
    })
    assert offer.status_code == 201
    path = f"/api/v1/storefront/{owner.slug}/plans/{offer.json()['id']}"
    return owner, offering, batch, now, path


async def book_class(v1_client, offering, batch, *, day="2030-01-07", phone="9000000002"):
    return await v1_client.post("/api/v1/bookings/initiate", json={
        "service_id": str(offering.id), "booking_date": day, "batch_schedule_id": str(batch.id),
        "customer_name": "Local class client", "customer_phone": phone,
    })


async def test_expired_request_cannot_hold_an_already_filled_class(v1_client, db, monkeypatch):
    owner, offering, batch, now, path = await setup_class(v1_client, db, monkeypatch)
    first = await join(v1_client, path, batch_ids=[str(batch.id)])
    assert first.status_code == 201
    now[0] += timedelta(minutes=15)
    assert (await book_class(v1_client, offering, batch)).status_code == 201
    private = "/api/v1/plans/" + first.json()["token"]
    renewed = await v1_client.post(private + "/renew")
    assert renewed.status_code == 409
    assert renewed.json()["error"]["message"] == (
        "This class is full now. Please choose another class."
    )
    dues = list(await db.scalars(select(PlanDue).where(PlanDue.merchant_id == owner.id)))
    assert len(dues) == 1


async def test_owner_accepts_full_expired_class_only_with_override(v1_client, db, monkeypatch):
    owner, offering, batch, now, path = await setup_class(v1_client, db, monkeypatch)
    assert (await join(v1_client, path, batch_ids=[str(batch.id)])).status_code == 201
    now[0] += timedelta(minutes=15)
    assert (await book_class(v1_client, offering, batch)).status_code == 201
    plan = await db.scalar(select(ClientPlan).where(ClientPlan.merchant_id == owner.id))
    decision = f"{OWNER}/plans/{plan.id}/decision"
    receipt = {
        "action": "RECEIVED",
        "payment": {"amount": "500", "method": "CASH", "request_id": str(uuid4())},
    }
    refused = await v1_client.post(decision, json=receipt)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "BATCH_FULL"
    assert refused.json()["error"]["details"]["taken"] == 1
    assert refused.json()["error"]["details"]["capacity"] == 1
    accepted = await v1_client.post(decision, json={**receipt, "over_capacity": True})
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "ACTIVE"


async def test_marked_class_booking_still_counts_as_occupied(v1_client, db, monkeypatch):
    owner, offering, batch, now, _ = await setup_class(v1_client, db, monkeypatch)
    assert (await book_class(v1_client, offering, batch)).status_code == 201
    now[0] += timedelta(days=1, hours=7)
    roster = f"{OWNER}/classes/{batch.id}/2030-01-07"
    data = (await v1_client.get(roster)).json()
    row = data["roster"][0]
    saved = await v1_client.post(roster + "/marks", json={
        "changes": [{"kind": row["kind"], "id": row["id"], "status": "ABSENT"}],
    })
    assert saved.status_code == 200
    booking = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    assert booking.booking_status == "NO_SHOW"
    # The class has not begun, and a marked absence must not make a seat available.
    from app.services.availability_service import class_seat_counts
    assert (await class_seat_counts(db, owner.id, [batch.id], date(2030, 1, 7), now[0]))[
        batch.id
    ][0] == 1


async def test_monthly_request_uses_next_running_class(v1_client, db, monkeypatch):
    owner, _, batch, _, path = await setup_class(v1_client, db, monkeypatch)
    db.add(ScheduleException(
        merchant_id=owner.id, booking_date=date(2030, 1, 7),
        kind="CANCEL_SESSION", batch_schedule_id=batch.id,
        resources=[], intervals=[], request_id=uuid4(), request_hash="closeout-fixture",
    ))
    await db.commit()
    requested = await join(v1_client, path, batch_ids=[str(batch.id)])
    assert requested.status_code == 201


async def test_later_booked_occurrence_blocks_monthly_enrolment(v1_client, db, monkeypatch):
    _, offering, batch, _, path = await setup_class(v1_client, db, monkeypatch)
    assert (await book_class(v1_client, offering, batch, day="2030-01-14")).status_code == 201
    requested = await join(v1_client, path, batch_ids=[str(batch.id)])
    assert requested.status_code == 409
    assert requested.json()["error"]["code"] == "BATCH_FULL"
    assert requested.json()["error"]["details"]["day"] == "2030-01-14"



async def test_store_groups_three_weekdays_and_requires_one_available_day(
    v1_client, db, monkeypatch,
):
    owner, offering, monday, _, path = await setup_class(v1_client, db, monkeypatch)
    wednesday, friday = [BatchSchedule(
        merchant_id=owner.id, service_id=offering.id, day_of_week=weekday,
        start_time=time(13), end_time=time(14), max_capacity=capacity,
    ) for weekday, capacity in [(3, 3), (5, 4)]]
    db.add_all([wednesday, friday])
    await db.commit()
    reply = await v1_client.get(path + "/classes", params={"starts_on": "2030-01-07"})
    assert reply.status_code == 200
    days = reply.json()
    assert [day["weekday"] for day in days] == [1, 3, 5]
    assert len({day["group"] for day in days}) == 1
    assert min(day["left"] for day in days) == 1
    required = await join(v1_client, path)
    assert required.status_code == 400
    assert required.json()["error"]["code"] == "BATCH_REQUIRED"
    request = await join(v1_client, path, batch_ids=[str(monday.id), str(friday.id)])
    assert request.status_code == 201



async def test_group_edit_changes_all_days_and_one_day_can_still_be_edited(
    v1_client, db, monkeypatch,
):
    owner, service_row, monday, _, _ = await setup_class(v1_client, db, monkeypatch)
    wednesday, friday = [BatchSchedule(
        merchant_id=owner.id, service_id=service_row.id, day_of_week=weekday,
        start_time=time(13), end_time=time(14), max_capacity=3,
    ) for weekday in (3, 5)]
    db.add_all([wednesday, friday])
    await db.commit()
    base = f"/api/v1/services/{service_row.id}/batch-schedules"
    payload = {"start_time": "16:00", "end_time": "17:00", "max_capacity": 5}
    stale = await v1_client.patch(f"{base}/{monday.id}", json={
        **payload, "group_ids": [str(monday.id), str(wednesday.id)],
    })
    assert stale.status_code == 409
    ids = [str(day.id) for day in (monday, wednesday, friday)]
    saved = await v1_client.patch(f"{base}/{monday.id}", json={**payload, "group_ids": ids})
    assert saved.status_code == 200
    rows = (await v1_client.get(base)).json()
    assert [(row["day_of_week"], row["start_time"], row["max_capacity"]) for row in rows] == [
        (1, "16:00:00", 5), (3, "16:00:00", 5), (5, "16:00:00", 5),
    ]
    saved = await v1_client.patch(f"{base}/{friday.id}", json={"max_capacity": 6})
    assert saved.status_code == 200
    assert [row["max_capacity"] for row in (await v1_client.get(base)).json()] == [5, 5, 6]



async def test_moving_into_full_class_leaves_student_in_current_class(
    v1_client, db, monkeypatch,
):
    owner, offering, monday, _, path = await setup_class(v1_client, db, monkeypatch)
    full = BatchSchedule(
        merchant_id=owner.id, service_id=offering.id, day_of_week=1,
        start_time=time(15), end_time=time(16), max_capacity=1,
    )
    db.add(full)
    await db.commit()
    assert (await join(v1_client, path, batch_ids=[str(monday.id)])).status_code == 201
    plan = await db.scalar(select(ClientPlan).where(ClientPlan.merchant_id == owner.id))
    base = f"{OWNER}/plans/{plan.id}"
    activated = await v1_client.post(base + "/decision", json={"action": "ACTIVATE"})
    assert activated.status_code == 200
    assert (await book_class(v1_client, offering, full)).status_code == 201
    move = await v1_client.post(base + "/move-student", json={
        "from_date": "2030-01-07", "old_batch_ids": [str(monday.id)], "batch_ids": [str(full.id)],
    })
    assert move.status_code == 409
    assert move.json()["error"]["code"] == "BATCH_FULL"
    choices = (await v1_client.get(base)).json()["batch_choices"]
    assert len({day["group"] for day in choices}) == 2
    assert {day["id"] for day in choices if day["dates"]} == {str(monday.id)}



async def test_group_update_uses_real_date_old_time_and_new_time(v1_client, db, monkeypatch):
    owner, offering, class_day, _, _ = await setup_class(v1_client, db, monkeypatch)
    offering.title = "Beginner yoga"
    entries = [
        ("CHANGE_SESSION", class_day.id, time(19), time(20),
         "Beginner yoga on Mon, 7 Jan moves from 1:00 PM to 7:00 PM."),
        ("CANCEL_SESSION", class_day.id, None, None,
         "Beginner yoga on Mon, 7 Jan, 1:00 PM is cancelled."),
        ("BLOCK_DAY", None, None, None, f"{owner.business_name} is closed on Mon, 7 Jan."),
        ("BLOCK_HOURS", None, time(14), time(16),
         f"{owner.business_name} is closed on Mon, 7 Jan from 2:00 PM to 4:00 PM."),
    ]
    for kind, schedule, starts, ends, text in entries:
        row = ScheduleException(
            merchant_id=owner.id, booking_date=date(2030, 1, 7), kind=kind,
            batch_schedule_id=schedule, start_time=starts, end_time=ends,
            resources=[], intervals=[], request_id=uuid4(), request_hash="closeout-group",
        )
        db.add(row)
        await db.commit()
        response = await v1_client.get(OWNER + "/share/group", params={
            "kind": kind, "exception_id": str(row.id),
        })
        assert response.status_code == 200
        assert response.json() == {"text": text}



async def test_only_owner_can_confirm_a_full_class_override(v1_client, db, monkeypatch):
    _, offering, schedule, _, offer = await setup_class(v1_client, db, monkeypatch)
    assert (await book_class(v1_client, offering, schedule)).status_code == 201
    payload = {
        "service_id": str(offering.id), "batch_schedule_id": str(schedule.id),
        "booking_date": "2030-01-07", "customer_name": "Synthetic visitor",
        "customer_phone": "9000000008",
    }
    for field in ("any_time", "over_capacity"):
        public = await v1_client.post("/api/v1/bookings/initiate", json={**payload, field: True})
        assert public.status_code == 400
        request = await join(v1_client, offer, batch_ids=[str(schedule.id)], **{field: True})
        assert request.status_code == 400 and request.json()["error"]["code"] == "VALIDATION_ERROR"
    first = await v1_client.post("/api/v1/bookings/manual", json=payload)
    assert first.status_code == 409
    assert first.json()["error"]["message"] == "This class is full (1 of 1). Add anyway?"
    saved = await v1_client.post("/api/v1/bookings/manual", json={**payload, "over_capacity": True})
    assert saved.status_code == 201


async def test_concurrent_class_seat_types_and_capacity_changes(v1_client, db, monkeypatch):
    owner, service_row, schedule, now, offer = await setup_class(v1_client, db, monkeypatch)
    schedule.max_capacity = 9
    service_row.max_capacity = 9
    service_row.demo_seats_per_session = 2
    await db.commit()
    claimed = await join(v1_client, offer, batch_ids=[str(schedule.id)])
    assert claimed.status_code == 201
    token = claimed.json()["token"]
    checked = await v1_client.post(f"/api/v1/plans/{token}/payment-claim", json={})
    assert checked.status_code == 200
    enrolled = await join(v1_client, offer, batch_ids=[str(schedule.id)],
                          customer_phone="9000000007")
    assert enrolled.status_code == 201
    plans = list(await db.scalars(select(ClientPlan).where(ClientPlan.merchant_id == owner.id)
                                 .order_by(ClientPlan.created_at, ClientPlan.id)))
    due_rows = list(await db.scalars(select(PlanDue).where(
        PlanDue.merchant_id == owner.id, PlanDue.status == "AWAITING",
    )))
    monthly = next(plan for plan in plans if plan.id == due_rows[0].client_plan_id)
    response = await v1_client.post(f"{OWNER}/plans/{monthly.id}/decision",
                                    json={"action": "ACTIVATE"})
    assert response.status_code == 200

    async def available():
        response = await v1_client.get(f"/api/v1/storefront/{owner.slug}/available-slots",
                                       params={"service_id": str(service_row.id),
                                               "date": "2030-01-07"})
        assert response.status_code == 200
        options = response.json()["available_slots"]
        return next(row["remaining_capacity"] for row in options
                    if row["batch_schedule_id"] == str(schedule.id))

    assert await available() == 7
    offering = {
        "service_id": str(service_row.id), "booking_date": "2030-01-07",
        "batch_schedule_id": str(schedule.id), "customer_name": "Synthetic visitor",
    }
    group = await v1_client.post("/api/v1/bookings/initiate", json={
        **offering, "customer_phone": "9000000003", "seat_count": 3,
        "attendee_names": ["Guest one", "Guest two", "Guest three"],
    })
    assert group.status_code == 201
    assert (await book_class(v1_client, service_row, schedule)).status_code == 201
    demo = await v1_client.post("/api/v1/bookings/initiate", json={
        **offering, "customer_phone": "9000000004", "use_demo_seat": True,
    })
    assert demo.status_code == 201
    assert await available() == 2
    service_row.advance_token_amount = 10
    service_row.payment_mode = "ADVANCE"
    await db.commit()
    waiting = await v1_client.post("/api/v1/bookings/initiate", json={
        **offering, "customer_phone": "9000000005",
    })
    assert waiting.status_code == 201 and waiting.json()["booking_status"] == "PENDING_PAYMENT"
    assert await available() == 1
    now[0] += timedelta(minutes=15, seconds=1)
    assert await available() == 2
    operation = {"action": "create", "request_id": str(uuid4()), "draft": {
        "kind": "CHANGE_SESSION", "booking_date": "2030-01-07",
        "service_id": str(service_row.id), "batch_schedule_id": str(schedule.id),
        "max_capacity": 10,
    }}
    preview = await v1_client.post(OWNER + "/schedule-exceptions/preview", json=operation)
    assert preview.status_code == 200
    changed = await v1_client.post(OWNER + "/schedule-exceptions/confirm", json={
        "operation": operation, "preview_hash": preview.json()["preview_hash"],
        "confirm_cancellations": True,
    })
    assert changed.status_code == 200
    assert await available() == 3



async def test_two_open_plan_payments_per_household(
    v1_client, db, monkeypatch,
):
    _, _, path = await setup_offer(v1_client, db, monkeypatch)
    first = await join(v1_client, path)
    assert first.status_code == 201 and first.json()["payment"]["reference"].startswith("TP-")
    second = await join(v1_client, path, for_other_name="Second local student")
    assert second.status_code == 201
    limited = await join(v1_client, path, for_other_name="Third local student")
    assert limited.status_code == 409
    assert limited.json()["error"]["code"] == "PLAN_PAYMENT_LIMIT"
    assert len(list(await db.scalars(select(PlanDue.id)))) == 2



async def test_group_csv_import_validates_every_day_and_names_invalid_rows(
    v1_client, db, monkeypatch,
):
    owner, offering, monday, _, _ = await setup_class(v1_client, db, monkeypatch)
    other_days = [BatchSchedule(
        merchant_id=owner.id, service_id=offering.id, day_of_week=weekday,
        start_time=time(13), end_time=time(14), max_capacity=2,
    ) for weekday in (3, 5)]
    db.add_all(other_days)
    await db.commit()
    base = OWNER + "/clients"
    label = f"{offering.title} · Mon, Wed, Fri · 1:00 PM"
    data = (
        "Name,Phone,Person,Plan,Batch,Sessions left\n"
        f'Local Parent,9000000001,Local Child,Local class plan,"{label}",\n'
        f'Local Parent,9000000002,Second Child,Local class plan,"{label}",\n'
        "Local Parent,9000000003,Third Child,,,abc\n"
    )
    preview = await v1_client.post(base + "/import/preview", params={"format": "csv"}, content=data)
    assert preview.status_code == 200
    assert preview.json()["ready_count"] == 1
    assert preview.json()["errors"] == [
        {"row": 3, "message": "This class is full. Choose another batch."},
        {"row": 4, "message": "sessions left must be a number."},
    ]
    saved = await v1_client.post(base + "/import", params={
        "format": "csv", "request_id": str(uuid4()),
    }, content=data)
    assert saved.status_code == 200 and saved.json()["created"] == 1
    found = set(await db.scalars(select(PlanBatch.batch_schedule_id).where(
        PlanBatch.merchant_id == owner.id,
    )))
    assert found == {row.id for row in [monday, *other_days]}


async def test_class_marking_window_and_walk_in_after_start(v1_client, db, monkeypatch):
    from datetime import UTC, datetime

    owner, service_row, schedule, now, _ = await setup_class(v1_client, db, monkeypatch)
    schedule.max_capacity = 3
    await db.commit()
    assert (await book_class(v1_client, service_row, schedule)).status_code == 201
    row = await db.scalar(select(Booking).where(Booking.merchant_id == owner.id))
    roster = f"{OWNER}/classes/{schedule.id}/2030-01-07"
    payload = {"changes": [{"kind": "booking", "id": str(row.id), "status": "PRESENT"}]}
    now[0] = datetime(2030, 1, 7, 6, 59, 59, tzinfo=UTC)
    assert (await v1_client.post(roster + "/marks", json=payload)).status_code == 409
    now[0] += timedelta(seconds=1)
    assert (await v1_client.post(roster + "/marks", json=payload)).status_code == 200
    now[0] += timedelta(minutes=40)
    walk_in = await v1_client.post("/api/v1/bookings/manual", json={
        "service_id": str(service_row.id), "batch_schedule_id": str(schedule.id),
        "booking_date": "2030-01-07", "customer_name": "Local walk-in",
        "customer_phone": "9000000008",
    })
    assert walk_in.status_code == 201
    view = (await v1_client.get(roster)).json()
    assert view["present"] == 2 and view["unmarked"] == 0
    now[0] += timedelta(days=8)
    assert (await v1_client.post(roster + "/marks", json=payload)).status_code == 409
