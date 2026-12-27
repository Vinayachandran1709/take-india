"""Shared one-off availability rules. Weekly templates are never rewritten."""

from types import SimpleNamespace

from sqlalchemy import or_, select

from app.core.exceptions import AppError
from app.models import BatchSchedule, Booking, ScheduleException


def seconds(value):
    return value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1_000_000


def interval(start, end):
    return [seconds(start), seconds(end)] if start is not None else [0, 86400]


def overlaps(first, second):
    return first[0] < second[1] and second[0] < first[1]


def conflicts(first, second):
    if "BLOCK_HOURS" in {first.kind, second.kind}:
        return first.kind == second.kind and any(
            overlaps(left, right) for left in first.intervals for right in second.intervals
        )
    shared = ("business" in first.resources or "business" in second.resources
              or bool(set(first.resources) & set(second.resources)))
    return shared and any(overlaps(a, b) for a in first.intervals for b in second.intervals)


async def exceptions_for(db, merchant_id, day):
    return list(await db.scalars(select(ScheduleException).where(
        ScheduleException.merchant_id == merchant_id, ScheduleException.booking_date == day,
        ScheduleException.is_active.is_(True),
    ).order_by(ScheduleException.id)))


def appointment_hours_blocked(exceptions, start, end):
    window = interval(start, end)
    return any(
        item.kind == "BLOCK_HOURS" and any(overlaps(window, value) for value in item.intervals)
        for item in exceptions
    )


def blocked(exceptions, start, end, *, staff_id=None):
    window = interval(start, end)
    return any(item.kind == "BLOCK_DAY" or (
        item.kind == "STAFF_OFF" and item.staff_member_id == staff_id
        and any(overlaps(window, value) for value in item.intervals)
    ) for item in exceptions)


def resolve_session(schedule, day, exceptions):
    one_off = getattr(schedule, "one_off_date", None)
    if (one_off is not None and one_off != day) or (
        one_off is None and schedule.day_of_week != (day.weekday() + 1) % 7
    ):
        return None
    values = dict(id=schedule.id, service_id=getattr(schedule, "service_id", None),
                  start_time=schedule.start_time, end_time=schedule.end_time,
                  max_capacity=schedule.max_capacity,
                  staff_member_id=getattr(schedule, "staff_member_id", None))
    for item in exceptions:
        if item.batch_schedule_id != schedule.id:
            continue
        if item.kind == "CANCEL_SESSION":
            return None
        if item.kind == "CHANGE_SESSION":
            if item.start_time is not None:
                values.update(start_time=item.start_time, end_time=item.end_time)
            if item.max_capacity is not None:
                values["max_capacity"] = item.max_capacity
            if item.replace_teacher:
                values["staff_member_id"] = item.new_staff_member_id
    if blocked(exceptions, values["start_time"], values["end_time"],
               staff_id=values["staff_member_id"]):
        return None
    return SimpleNamespace(**values)


async def class_schedules(db, merchant_id, service_id, day):
    query = select(BatchSchedule).where(
        BatchSchedule.merchant_id == merchant_id,
        BatchSchedule.is_active.is_(True), or_(
            BatchSchedule.one_off_date == day,
            (BatchSchedule.one_off_date.is_(None)
             & (BatchSchedule.day_of_week == (day.weekday() + 1) % 7)),
        ),
    )
    if service_id is not None:
        query = query.where(BatchSchedule.service_id == service_id)
    return list(await db.scalars(query.order_by(BatchSchedule.start_time, BatchSchedule.id)))


def teacher_reserved(sessions, staff_id, start, end, *, exclude_batch_id=None):
    return staff_id is not None and any(
        item.staff_member_id == staff_id and item.id != exclude_batch_id
        and overlaps(interval(start, end), interval(item.start_time, item.end_time))
        for item in sessions
    )


async def daily_sessions(db, merchant_id, day, exceptions=None):
    if exceptions is None:
        exceptions = await exceptions_for(db, merchant_id, day)
    return [session for item in await class_schedules(db, merchant_id, None, day)
            if (session := resolve_session(item, day, exceptions)) is not None]


async def teacher_is_free(
    db, merchant_id, day, session, now, *, exclude_booking_id=None,
    sessions=None, excluded_booking_batches=(),
):
    if session.staff_member_id is None:
        return True
    if sessions is None:
        sessions = await daily_sessions(db, merchant_id, day)
    if teacher_reserved(sessions, session.staff_member_id,
                        session.start_time, session.end_time, exclude_batch_id=session.id):
        return False
    from app.services.availability_service import occupying_booking

    query = select(Booking.id).where(
        Booking.merchant_id == merchant_id, Booking.booking_date == day,
        Booking.staff_member_id == session.staff_member_id,
        Booking.start_time < session.end_time, Booking.end_time > session.start_time,
        occupying_booking(now), or_(Booking.batch_schedule_id.is_(None),
            Booking.batch_schedule_id.not_in({session.id, *excluded_booking_batches})),
    )
    if exclude_booking_id is not None:
        query = query.where(Booking.id != exclude_booking_id)
    return await db.scalar(query.limit(1)) is None


async def require_open_day(db, merchant_id, day):
    if any(item.kind == "BLOCK_DAY" for item in await exceptions_for(db, merchant_id, day)):
        raise AppError("SLOT_UNAVAILABLE", "The business is closed on this date", 409)
