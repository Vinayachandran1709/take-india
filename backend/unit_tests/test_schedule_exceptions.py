"""One-off policy and transaction contracts with synthetic data, never a database."""

from datetime import date, time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.api.v1 import schedule_exceptions as endpoints
from app.models import BatchSchedule, Booking, NextVisit, ScheduleException, Service, StaffMember
from app.models.enums import BookingMode, BookingStatus
from app.schemas.exceptions import ExceptionDraft, ExceptionOperation
from app.services.availability_service import get_availability
from app.services.schedule_exceptions import blocked, conflicts, resolve_session
from unit_tests.test_owner_operations import NOW, Result, client_for, synthetic

DAY = date(2030, 1, 8)


class ExceptionDatabase:
    def __init__(self):
        self.merchant, self.booking = synthetic()
        self.service = SimpleNamespace(id=self.booking.service_id, title="Synthetic Class",
                                        booking_mode=BookingMode.BATCH, is_active=True)
        self.batch = SimpleNamespace(id=uuid4(), service_id=self.service.id,
            merchant_id=self.merchant.id, day_of_week=2, one_off_date=None,
            start_time=time(11), end_time=time(12), max_capacity=5,
            staff_member_id=None, is_active=True)
        self.batches = [self.batch]
        self.booking.booking_date, self.booking.start_time = DAY, time(11)
        self.booking.end_time = time(12)
        self.booking.staff_member_id = None
        self.booking.batch_schedule_id = self.batch.id
        self.booking.seats = 1
        self.booking.advance_status, self.booking.refund_due = "CLAIMED", False
        self.bookings = [self.booking]
        self.teachers = {
            identifier: SimpleNamespace(id=identifier, is_active=True, name="Synthetic")
            for identifier in (uuid4(), uuid4())
        }
        self.records, self.queries = [], []
        self.commits = 0
        self.appointment_conflict = False

    async def scalar(self, query):
        self.queries.append(query)
        entity = query.column_descriptions[0]["entity"]
        values = query.compile().params.values()
        if entity is ScheduleException:
            return next((item for item in self.records if item.id in values
                         or item.request_id in values or item.last_request_id in values), None)
        if entity is Service:
            return self.service if self.service.id in values else None
        if entity is BatchSchedule:
            return next((item for item in self.batches if item.id in values), None)
        if entity is StaffMember:
            return next((item for key, item in self.teachers.items() if key in values), None)
        if entity is Booking:
            return uuid4() if self.appointment_conflict else None
        if entity is NextVisit:
            assert self.merchant.id in values
            return None
        raise AssertionError("Unmocked scalar query")

    async def scalars(self, query):
        self.queries.append(query)
        entity = query.column_descriptions[0]["entity"]
        if entity is ScheduleException:
            return [item for item in self.records if item.is_active]
        if entity is BatchSchedule:
            return [item for item in self.batches if item.is_active]
        raise AssertionError("Unmocked scalar-list query")

    async def execute(self, query):
        self.queries.append(query)
        if "sum(bookings.seats)" in str(query):
            params = query.compile().params.values()
            assert self.merchant.id in params
            schedules = next(value for value in params if isinstance(value, (set, list, tuple))
                             and any(b.id in value for b in self.batches))
            return Result([(schedule, sum(
                item.seats for item in self.bookings if item.batch_schedule_id == schedule
                and item.booking_status == BookingStatus.CONFIRMED
            )) for schedule in schedules])
        if "FROM plan_batches" in str(query):
            assert self.merchant.id in query.compile().params.values()
            return Result([])
        if query.column_descriptions[0]["entity"] is Booking:
            return Result([
                (item, self.service) for item in sorted(self.bookings, key=lambda x: x.id)
                if item.booking_status == BookingStatus.CONFIRMED
            ])
        return Result([])

    def add(self, item):
        if isinstance(item, ScheduleException):
            item.id = uuid4()
            self.records.append(item)
        elif isinstance(item, BatchSchedule):
            if item.id is None:
                item.id = uuid4()
            self.batches.append(item)
        else:
            raise AssertionError("Unmocked insert")

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1


def operation(db, kind, **changes):
    fields = {"kind": kind, "booking_date": str(DAY)}
    if kind in {"CANCEL_SESSION", "CHANGE_SESSION"}:
        fields["batch_schedule_id"] = str(db.batch.id)
    fields.update(changes)
    return {"request_id": str(uuid4()), "draft": fields}


async def preview(client, body):
    response = await client.post("/api/v1/merchants/me/schedule-exceptions/preview", json=body)
    assert response.status_code == 200
    result = response.json()
    return {"operation": result["operation"], "preview_hash": result["preview_hash"],
            "confirm_cancellations": True}, result


async def test_cancellation_requires_preview_and_attestation_then_creates_one_draft_in_transaction(
    monkeypatch,
):
    db = ExceptionDatabase()
    sent = []

    async def notify(session, booking, kind, now):
        assert session is db and db.commits == 0 and kind == "CANCELLED_BY_BUSINESS"
        assert booking.booking_status == BookingStatus.CANCELLED
        sent.append(booking.id)

    monkeypatch.setattr(endpoints, "add_message_task", notify)
    async with client_for(db) as client:
        confirmation, result = await preview(client, operation(db, "CANCEL_SESSION"))
        assert len(result["affected"]) == 1
        assert db.commits == 0
        incomplete = {key: value for key, value in confirmation.items()
                      if key != "confirm_cancellations"}
        assert (await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                  json=incomplete)).status_code == 400
        for _ in range(2):
            response = await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                         json=confirmation)
            assert response.status_code == 200
    assert db.commits == len(sent) == 1
    assert db.booking.refund_due is True
    locks = [str(query) for query in db.queries if query._for_update_arg is not None]
    assert "FROM merchants" in locks[0]
    assert any("FOR UPDATE" in query and "FROM bookings" in query for query in locks)
    assert all(db.merchant.id in query.compile().params.values() for query in db.queries)


async def test_stale_preview_rejects_changed_payment_review_without_mutation():
    db = ExceptionDatabase()
    async with client_for(db) as client:
        confirmation, _ = await preview(client, operation(db, "CANCEL_SESSION"))
        db.booking.advance_status = "RECEIVED"
        response = await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                     json=confirmation)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "STALE_PREVIEW"
    assert not db.records and db.commits == 0
    assert db.booking.booking_status == BookingStatus.CONFIRMED


async def test_changed_capacity_and_teacher_cancel_existing_bookings_without_moving(monkeypatch):
    db = ExceptionDatabase()
    teacher_id = next(iter(db.teachers))

    async def notify(session, booking, kind, now):
        assert session is db and db.commits == 0 and kind == "CANCELLED_BY_BUSINESS"

    monkeypatch.setattr(endpoints, "add_message_task", notify)
    async with client_for(db) as client:
        confirmation, _ = await preview(client, operation(db, "CHANGE_SESSION",
            start_time="13:00", end_time="14:00", max_capacity=1,
            replace_teacher=True, new_staff_member_id=str(teacher_id)))
        response = await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                     json=confirmation)
    assert response.status_code == 200
    assert db.booking.start_time == time(11)  # Original booking snapshot is never moved.
    assert db.booking.booking_status == BookingStatus.CANCELLED
    assert db.booking.cancelled_at == NOW
    assert db.batch.start_time == time(11)  # Weekly template is never rewritten.
    session = resolve_session(db.batch, DAY, db.records)
    assert (session.start_time, session.max_capacity, session.staff_member_id) == (
        time(13), 1, teacher_id,
    )


async def test_overlap_rejected_with_explanation_but_independent_staff_off_allowed(monkeypatch):
    db = ExceptionDatabase()

    async def notify(*args):
        pytest.fail("An unaffected booking should not create a message task")

    monkeypatch.setattr(endpoints, "add_message_task", notify)
    first, second = db.teachers
    async with client_for(db) as client:
        for teacher in (first, second):
            confirmation, _ = await preview(client, operation(db, "STAFF_OFF",
                staff_member_id=str(teacher), start_time="10:00", end_time="12:00"))
            assert (await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                      json=confirmation)).status_code == 200
        conflict = await client.post("/api/v1/merchants/me/schedule-exceptions/preview",
            json=operation(db, "STAFF_OFF", staff_member_id=str(first),
                           start_time="11:00", end_time="13:00"))
    assert conflict.status_code == 409
    assert "Edit or remove" in conflict.json()["error"]["message"]
    assert len(db.records) == 2


async def test_extra_session_has_distinct_dated_capacity_identity_and_removal_preview(monkeypatch):
    db = ExceptionDatabase()

    async def notify(*args):
        pytest.fail("An unaffected booking should not create a message task")

    monkeypatch.setattr(endpoints, "add_message_task", notify)
    async with client_for(db) as client:
        confirmation, result = await preview(client, operation(db, "EXTRA_SESSION",
            service_id=str(db.service.id), start_time="15:00", end_time="16:00", max_capacity=3))
        assert result["affected"] == []
        response = await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                     json=confirmation)
        assert response.status_code == 200
        extra = db.batches[-1]
        assert extra.id != db.batch.id and extra.one_off_date == DAY
        assert extra.max_capacity == 3
        slots, _ = await get_availability(db, db.merchant, db.service, DAY, lambda: NOW)
        assert any(item["batch_schedule_id"] == str(extra.id)
                   and item["remaining_capacity"] == 3 for item in slots)
        removal, _ = await preview(client, {"request_id": str(uuid4()), "action": "remove",
                                            "target_id": response.json()["exception"]["id"]})
        assert (await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                  json=removal)).status_code == 200
    assert extra.is_active is False
    assert db.booking.booking_status == BookingStatus.CONFIRMED


async def test_new_booking_after_preview_requires_refresh_and_changes_nothing():
    db = ExceptionDatabase()
    async with client_for(db) as client:
        confirmation, _ = await preview(client, operation(db, "CANCEL_SESSION"))
        db.bookings.append(SimpleNamespace(**{**vars(db.booking), "id": uuid4()}))
        result = await client.post("/api/v1/merchants/me/schedule-exceptions/confirm",
                                   json=confirmation)
    assert result.status_code == 409
    assert db.commits == 0 and not db.records
    assert all(item.booking_status == BookingStatus.CONFIRMED for item in db.bookings)


async def test_teacher_conflict_rejects_instead_of_cancelling_unrelated_appointments():
    db = ExceptionDatabase()
    db.appointment_conflict = True
    async with client_for(db) as client:
        result = await client.post("/api/v1/merchants/me/schedule-exceptions/preview",
            json=operation(db, "CHANGE_SESSION", replace_teacher=True,
                           new_staff_member_id=str(next(iter(db.teachers)))))
    assert result.status_code == 409
    assert db.booking.booking_status == BookingStatus.CONFIRMED
    assert not db.records and db.commits == 0


async def test_foreign_session_and_past_date_do_not_mutate():
    db = ExceptionDatabase()
    async with client_for(db) as client:
        foreign = await client.post("/api/v1/merchants/me/schedule-exceptions/preview",
            json=operation(db, "CANCEL_SESSION", batch_schedule_id=str(uuid4())))
        past = await client.post("/api/v1/merchants/me/schedule-exceptions/preview",
            json=operation(db, "BLOCK_DAY", booking_date="2030-01-01"))
    assert foreign.status_code == 404
    assert past.status_code == 400
    assert not db.records and db.commits == 0


async def test_block_day_reaches_shared_availability_entry_point():
    db = ExceptionDatabase()
    plan = ExceptionDraft(kind="BLOCK_DAY", booking_date=DAY)
    db.records = [SimpleNamespace(id=uuid4(), is_active=True, **plan.model_dump(),
                                  resources=["business"], intervals=[[0, 86400]])]
    slots, _ = await get_availability(db, db.merchant, db.service, DAY, lambda: NOW)
    assert slots == []


def test_staff_off_and_cancel_change_the_resolved_class_without_mutating_template():
    db = ExceptionDatabase()
    teacher_id = next(iter(db.teachers))
    db.batch.staff_member_id = teacher_id
    off = SimpleNamespace(kind="STAFF_OFF", batch_schedule_id=None, staff_member_id=teacher_id,
                           intervals=[[10 * 3600, 12 * 3600]])
    assert resolve_session(db.batch, DAY, [off]) is None
    assert blocked([off], time(10), time(11), staff_id=teacher_id)
    assert not blocked([off], time(12), time(13), staff_id=teacher_id)
    cancel = SimpleNamespace(kind="CANCEL_SESSION", batch_schedule_id=db.batch.id)
    assert resolve_session(db.batch, DAY, [cancel]) is None
    assert resolve_session(db.batch, date(2030, 1, 9), []) is None


def test_resource_overlap_is_half_open_and_independent_resources_can_coexist():
    first = SimpleNamespace(
        kind="STAFF_OFF", resources=["staff:synthetic-a"], intervals=[[36000, 39600]],
    )
    adjacent = SimpleNamespace(
        kind="STAFF_OFF", resources=first.resources, intervals=[[39600, 43200]],
    )
    different = SimpleNamespace(
        kind="STAFF_OFF", resources=["staff:synthetic-b"], intervals=first.intervals,
    )
    block = SimpleNamespace(kind="BLOCK_DAY", resources=["business"], intervals=[[0, 86400]])
    assert not conflicts(first, adjacent)
    assert not conflicts(first, different)
    assert conflicts(first, block)
    hours = SimpleNamespace(kind="BLOCK_HOURS", resources=["business"],
                            intervals=first.intervals)
    assert not conflicts(first, hours)
    assert conflicts(hours, hours)


def test_invalid_extra_foreign_resource_fields_and_offset_times_are_rejected():
    with pytest.raises(ValidationError):
        ExceptionDraft(kind="BLOCK_DAY", booking_date=DAY, new_staff_member_id=uuid4())
    with pytest.raises(ValidationError):
        ExceptionDraft(kind="STAFF_OFF", booking_date=DAY, staff_member_id=uuid4(),
                       start_time="10:00+05:30", end_time="11:00+05:30")
    with pytest.raises(ValidationError):
        ExceptionOperation(request_id=uuid4(), action="create", target_id=uuid4(),
                           draft=ExceptionDraft(kind="BLOCK_DAY", booking_date=DAY))
