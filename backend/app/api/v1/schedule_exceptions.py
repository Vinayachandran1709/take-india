"""Owner preview/confirmation for one-off scheduling; no automatic booking moves."""

import hashlib
import json
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.schedules import scheduled_students
from app.core.clock import require_aware_utc
from app.core.exceptions import AppError
from app.models import BatchSchedule, Booking, Merchant, ScheduleException, Service, StaffMember
from app.models.enums import BookingMode
from app.schemas.exceptions import ExceptionConfirmation, ExceptionDraft, ExceptionOperation
from app.services.availability_service import class_seat_counts, local_datetime, occupying_booking
from app.services.change_policy import cancel_booking
from app.services.customer_messages import add_message_task
from app.services.next_visits import next_visit_cancelled
from app.services.schedule_exceptions import (
    conflicts,
    daily_sessions,
    exceptions_for,
    interval,
    overlaps,
    teacher_is_free,
)

router = APIRouter(prefix="/merchants/me/schedule-exceptions", tags=["schedule exceptions"])


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def output(item):
    return {
        "id": str(item.id),
        "is_active": item.is_active,
        "draft": ExceptionDraft.model_validate(
            {field: getattr(item, field) for field in ExceptionDraft.model_fields}
        ).model_dump(mode="json"),
    }


async def scoped(db, model, identifier, merchant_id):
    value = await db.scalar(
        select(model).where(model.id == identifier, model.merchant_id == merchant_id)
    )
    if value is None:
        raise AppError("NOT_FOUND", "The selected schedule resource was not found", 404)
    return value


async def plan_operation(db, merchant, operation, now):
    old = None
    if operation.target_id is not None:
        old = await scoped(db, ScheduleException, operation.target_id, merchant.id)
        if not old.is_active:
            raise AppError(
                "STALE_PREVIEW",
                "This exception changed. Refresh the list and preview.",
                409,
            )
    if operation.action == "remove":
        draft = ExceptionDraft.model_validate(
            {field: getattr(old, field) for field in ExceptionDraft.model_fields}
        )
    else:
        draft = operation.draft
    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    if draft.booking_date < today or (old is not None and old.booking_date < today):
        raise AppError("PAST_DATE", "Past exceptions cannot be changed", 400)
    values = draft.model_dump()
    batch = None
    service = None
    resources = []
    intervals = []
    if draft.kind == "BLOCK_DAY":
        resources, intervals = ["business"], [[0, 86400]]
    elif draft.kind == "BLOCK_HOURS":
        resources = ["business"]
        intervals = [interval(draft.start_time, draft.end_time)]
    elif draft.kind == "STAFF_OFF":
        await scoped(db, StaffMember, draft.staff_member_id, merchant.id)
        resources = [f"staff:{draft.staff_member_id}"]
        intervals = [interval(draft.start_time, draft.end_time)]
    else:
        if draft.kind == "EXTRA_SESSION":
            service = await scoped(db, Service, draft.service_id, merchant.id)
            batch_id = (
                old.batch_schedule_id
                if old is not None and old.kind == "EXTRA_SESSION" and old.service_id == service.id
                else operation.request_id
            )
            batch = SimpleNamespace(
                id=batch_id,
                service_id=service.id,
                start_time=draft.start_time,
                end_time=draft.end_time,
                max_capacity=draft.max_capacity,
                staff_member_id=draft.new_staff_member_id,
                one_off_date=draft.booking_date,
                day_of_week=(draft.booking_date.weekday() + 1) % 7,
            )
        else:
            batch = await scoped(db, BatchSchedule, draft.batch_schedule_id, merchant.id)
            service = await scoped(db, Service, batch.service_id, merchant.id)
            if not batch.is_active or (
                batch.one_off_date != draft.booking_date
                if batch.one_off_date is not None
                else batch.day_of_week != (draft.booking_date.weekday() + 1) % 7
            ):
                raise AppError("NO_SESSION", "There is no active class on that date", 400)
        if service.booking_mode != BookingMode.BATCH or not service.is_active:
            raise AppError("INVALID_SERVICE", "Choose an active class service", 400)
        values.update(service_id=service.id, batch_schedule_id=batch.id)
        resources.append(f"batch:{batch.id}")
        if batch.staff_member_id is not None:
            resources.append(f"staff:{batch.staff_member_id}")
        intervals.append(interval(batch.start_time, batch.end_time))
        if draft.kind == "CHANGE_SESSION" and draft.start_time is not None:
            intervals.append(interval(draft.start_time, draft.end_time))
        if draft.replace_teacher or draft.kind == "EXTRA_SESSION":
            if draft.new_staff_member_id is not None:
                teacher = await scoped(db, StaffMember, draft.new_staff_member_id, merchant.id)
                if not teacher.is_active:
                    raise AppError("INVALID_TEACHER", "Choose an active teacher", 400)
                resources.append(f"staff:{teacher.id}")
        start = min(batch.start_time, draft.start_time) if draft.start_time else batch.start_time
        if (
            operation.action != "remove"
            and local_datetime(
                draft.booking_date,
                start,
                merchant.timezone,
            )
            <= now
        ):
            raise AppError("PAST_SESSION", "Only future class sessions can be changed", 400)
    plan = SimpleNamespace(**values, resources=sorted(set(resources)), intervals=intervals)
    if operation.action != "remove":
        existing = await exceptions_for(db, merchant.id, draft.booking_date)
        for other in existing:
            if old is not None and other.id == old.id:
                continue
            if conflicts(plan, other):
                raise AppError(
                    "EXCEPTION_CONFLICT",
                    "An exception overlaps this resource and time. Edit or remove it first.",
                    409,
                    {"exception_id": str(other.id), "kind": other.kind},
                )
        if draft.kind in {"CHANGE_SESSION", "EXTRA_SESSION"}:
            teacher_id = (
                draft.new_staff_member_id
                if draft.replace_teacher or draft.kind == "EXTRA_SESSION"
                else batch.staff_member_id
            )
            session = SimpleNamespace(
                id=batch.id,
                staff_member_id=teacher_id,
                start_time=draft.start_time or batch.start_time,
                end_time=draft.end_time or batch.end_time,
            )
            post_calendar = await daily_sessions(
                db,
                merchant.id,
                draft.booking_date,
                [item for item in existing if old is None or item.id != old.id],
            )
            if (
                old is not None
                and old.kind == "EXTRA_SESSION"
                and old.batch_schedule_id != batch.id
            ):
                post_calendar = [item for item in post_calendar if item.id != old.batch_schedule_id]
            if draft.kind == "EXTRA_SESSION" and any(
                item.id != batch.id
                and item.service_id == service.id
                and item.start_time == session.start_time
                for item in post_calendar
            ):
                raise AppError(
                    "EXCEPTION_CONFLICT",
                    "This service already has a class starting at that time",
                    409,
                )
            cancelled_batches = (
                [old.batch_schedule_id]
                if old is not None
                and old.kind in {"CHANGE_SESSION", "EXTRA_SESSION"}
                and old.booking_date == draft.booking_date
                else []
            )
            if not await teacher_is_free(
                db,
                merchant.id,
                draft.booking_date,
                session,
                now,
                sessions=post_calendar,
                excluded_booking_batches=cancelled_batches,
            ):
                raise AppError(
                    "EXCEPTION_CONFLICT",
                    "That teacher has another class or booking at this time",
                    409,
                )
    return plan, old, batch


async def persist(db, *, commit=False):
    try:
        if commit:
            await db.commit()
        else:
            await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            "SCHEDULE_CONFLICT",
            "The schedule conflicts with existing data. Preview again.",
            409,
        ) from exc


def affects(plan, booking, service):
    if plan.kind == "BLOCK_HOURS":
        return service.booking_mode == BookingMode.APPOINTMENT and any(
            overlaps(interval(booking.start_time, booking.end_time), value)
            for value in plan.intervals
        )
    if plan.kind == "BLOCK_DAY":
        return True
    if plan.kind == "STAFF_OFF":
        return booking.staff_member_id == plan.staff_member_id and any(
            overlaps(interval(booking.start_time, booking.end_time), value)
            for value in plan.intervals
        )
    return plan.batch_schedule_id == booking.batch_schedule_id


async def affected_bookings(db, merchant, plan, old, operation, now, *, lock=False):
    # Removal of a closure opens availability; it never restores cancelled bookings.
    scopes = []
    if operation.action != "remove":
        scopes.append(plan)
    if old is not None and old.kind in {"CHANGE_SESSION", "EXTRA_SESSION"}:
        scopes.append(old)
    if not scopes:
        return []
    query = (
        select(Booking, Service)
        .join(
            Service,
            and_(
                Service.id == Booking.service_id,
                Service.merchant_id == Booking.merchant_id,
            ),
        )
        .where(
            Booking.merchant_id == merchant.id,
            Booking.booking_date.in_({item.booking_date for item in scopes}),
            occupying_booking(now),
        )
    )
    if lock:
        query = query.with_for_update(of=Booking)
    rows = (await db.execute(query.order_by(Booking.id))).all()
    return [
        (booking, service)
        for booking, service in rows
        if local_datetime(booking.booking_date, booking.start_time, merchant.timezone) > now
        and any(
            item.booking_date == booking.booking_date and affects(item, booking, service)
            for item in scopes
        )
    ]


async def keep_session(db, merchant, plan, operation, batch, affected, now):
    if plan.kind == "BLOCK_HOURS":
        return True
    if plan.kind != "CHANGE_SESSION" or batch is None:
        return False
    removing = operation.action == "remove"
    start = batch.start_time if removing else plan.start_time or batch.start_time
    end = batch.end_time if removing else plan.end_time or batch.end_time
    capacity = batch.max_capacity if removing else plan.max_capacity or batch.max_capacity
    counts = await class_seat_counts(
        db, merchant.id, [batch.id], plan.booking_date, now,
    )
    return capacity >= counts[batch.id][0] and all(
        b.booking_date == plan.booking_date
        and b.batch_schedule_id == batch.id
        and b.start_time == start
        and b.end_time == end
        for b, _ in affected
    )


def preview_fingerprint(operation, plan, old, batch, affected, effect):
    return digest(
        {
            "operation": operation.model_dump(mode="json"),
            "effect": effect,
            "plan": vars(plan),
            "old": None
            if old is None
            else {"id": old.id, "active": old.is_active, "hash": old.request_hash},
            "batch": None
            if batch is None
            else {
                field: getattr(batch, field, None)
                for field in (
                    "id",
                    "start_time",
                    "end_time",
                    "max_capacity",
                    "staff_member_id",
                    "one_off_date",
                )
            },
            "bookings": [
                {
                    field: getattr(booking, field, None)
                    for field in (
                        "id",
                        "updated_at",
                        "booking_status",
                        "booking_date",
                        "start_time",
                        "end_time",
                        "advance_status",
                        "refund_due",
                        "staff_member_id",
                    )
                }
                for booking, _ in affected
            ],
        }
    )


async def preview_effect(db, merchant, plan, operation, batch, affected, now):
    """What the owner is told: monthly students, used seats, and whether bookings stay."""
    students = seats = 0
    if batch is not None:
        students = (await scheduled_students(
            db, merchant.id, [batch.id], plan.booking_date,
        )).get(batch.id, 0)
    if batch is not None and plan.kind != "EXTRA_SESSION":
        seats = (await class_seat_counts(
            db, merchant.id, [batch.id], plan.booking_date, now,
        ))[batch.id][0]
    return {
        "students": students,
        "seats": int(seats),
        "keep_bookings": await keep_session(db, merchant, plan, operation, batch, affected, now),
    }


@router.get("")
async def list_exceptions(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    rows = await db.scalars(
        select(ScheduleException)
        .where(
            ScheduleException.merchant_id == merchant.id,
            ScheduleException.is_active.is_(True),
            ScheduleException.booking_date
            >= require_aware_utc(clock()).astimezone(ZoneInfo(merchant.timezone)).date(),
        )
        .order_by(ScheduleException.booking_date, ScheduleException.id)
        .limit(200)
    )
    return [output(item) for item in rows]


@router.post("/preview")
async def preview_exception(
    operation: ExceptionOperation,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    now = require_aware_utc(clock())
    plan, old, batch = await plan_operation(db, merchant, operation, now)
    affected = await affected_bookings(db, merchant, plan, old, operation, now)
    effect = await preview_effect(db, merchant, plan, operation, batch, affected, now)
    return {
        "students": effect["students"],
        "keep_bookings": effect["keep_bookings"],
        "operation": operation.model_dump(mode="json"),
        "change": ExceptionDraft.model_validate(vars(plan)).model_dump(mode="json"),
        "preview_hash": preview_fingerprint(operation, plan, old, batch, affected, effect),
        "affected": [
            {
                "id": str(booking.id),
                "reference": booking.booking_reference,
                "service": (getattr(booking, "service_title", None) or service.title),
                "date": str(booking.booking_date),
                "time": str(booking.start_time),
                "advance_status": booking.advance_status,
            }
            for booking, service in affected
        ],
    }


@router.post("/confirm")
async def confirm_exception(
    payload: ExceptionConfirmation,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    operation = payload.operation
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    request_hash = digest(operation.model_dump(mode="json"))
    prior = await db.scalar(
        select(ScheduleException).where(
            ScheduleException.merchant_id == merchant.id,
            or_(
                ScheduleException.request_id == operation.request_id,
                ScheduleException.last_request_id == operation.request_id,
            ),
        )
    )
    if prior is not None:
        expected = (
            prior.request_hash
            if prior.request_id == operation.request_id
            else prior.last_request_hash
        )
        if expected != request_hash:
            raise AppError("REQUEST_CONFLICT", "This action identifier has already been used", 409)
        return {"exception": output(prior), "idempotent": True}
    now = require_aware_utc(clock())
    plan, old, batch = await plan_operation(db, merchant, operation, now)
    affected = await affected_bookings(db, merchant, plan, old, operation, now, lock=True)
    effect = await preview_effect(db, merchant, plan, operation, batch, affected, now)
    if preview_fingerprint(operation, plan, old, batch, affected, effect) != payload.preview_hash:
        raise AppError(
            "STALE_PREVIEW",
            "Affected bookings or the schedule changed. Preview again.",
            409,
        )
    if old is not None:
        old.is_active = False
        if old.kind == "EXTRA_SESSION" and (
            operation.action == "remove" or old.batch_schedule_id != plan.batch_schedule_id
        ):
            previous = await scoped(db, BatchSchedule, old.batch_schedule_id, merchant.id)
            previous.is_active = False
    if operation.action == "remove":
        old.last_request_id, old.last_request_hash = operation.request_id, request_hash
        result = old
    else:
        if plan.kind == "EXTRA_SESSION":
            if (
                old is not None
                and old.kind == "EXTRA_SESSION"
                and old.batch_schedule_id == plan.batch_schedule_id
            ):
                extra = await scoped(db, BatchSchedule, old.batch_schedule_id, merchant.id)
            else:
                extra = BatchSchedule(
                    id=batch.id, merchant_id=merchant.id, service_id=plan.service_id
                )
                db.add(extra)
            extra.one_off_date = plan.booking_date
            extra.day_of_week = (plan.booking_date.weekday() + 1) % 7
            extra.start_time, extra.end_time = plan.start_time, plan.end_time
            extra.max_capacity, extra.staff_member_id = plan.max_capacity, plan.new_staff_member_id
            extra.is_active = True
            await persist(db)
        result = ScheduleException(
            merchant_id=merchant.id,
            **vars(plan),
            request_id=operation.request_id,
            request_hash=request_hash,
            is_active=True,
        )
        db.add(result)
    kept = effect["keep_bookings"]
    for booking, _ in affected:
        if kept and plan.kind != "BLOCK_HOURS":
            booking.staff_member_id = (
                plan.new_staff_member_id
                if operation.action != "remove" and plan.replace_teacher
                else batch.staff_member_id
            )
        elif not kept:
            cancel_booking(booking, now=now)
            await next_visit_cancelled(db, booking, merchant, now)
            await add_message_task(db, booking, "CANCELLED_BY_BUSINESS", now)
    await persist(db)
    await persist(db, commit=True)
    if kept:
        return {
            "exception": output(result),
            "kept": len(affected),
            "cancelled": 0,
            "idempotent": False,
        }
    return {"exception": output(result), "cancelled": len(affected), "idempotent": False}
