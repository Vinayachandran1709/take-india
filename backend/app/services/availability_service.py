import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock, require_aware_utc, utc_now
from app.models import (
    Booking,
    BookingGuest,
    ClassMark,
    ClientPlan,
    Merchant,
    OperatingHour,
    PlanBatch,
    PlanDue,
    Service,
    ServiceStaff,
    StaffMember,
)
from app.models.enums import BookingMode, BookingStatus
from app.services.booking_rules import appointments_overlap, booking_rules, booking_window_end
from app.services.schedule_exceptions import (
    appointment_hours_blocked,
    blocked,
    class_schedules,
    daily_sessions,
    exceptions_for,
    interval,
    overlaps,
    resolve_session,
    teacher_is_free,
    teacher_reserved,
)
from app.services.working_hours import business_windows, staff_works, sunday_weekday


def occupying_booking(now_utc: datetime) -> Any:
    return or_(
        Booking.booking_status == BookingStatus.CONFIRMED,
        Booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW,
        and_(
            Booking.booking_status == BookingStatus.PENDING_PAYMENT,
            Booking.hold_expires_at > require_aware_utc(now_utc),
        ),
    )


async def operating_hour_for(
    db: AsyncSession, merchant_id: uuid.UUID, booking_date: date
) -> OperatingHour | None:
    return await db.scalar(
        select(OperatingHour).where(
            OperatingHour.merchant_id == merchant_id,
            OperatingHour.day_of_week == sunday_weekday(booking_date),
        )
    )


def local_datetime(day: date, value: time, timezone: str) -> datetime:
    return datetime.combine(day, value, tzinfo=ZoneInfo(timezone))


async def station_bookings(db, merchant_id, day, now, *, exclude_booking_id=None):
    """Read occupying appointments across all staff under the caller's merchant lock on writes."""
    query = select(Booking).join(Service, and_(
        Service.id == Booking.service_id, Service.merchant_id == Booking.merchant_id,
    )).where(
        Booking.merchant_id == merchant_id, Booking.booking_date == day,
        Service.booking_mode == BookingMode.APPOINTMENT, occupying_booking(now),
    )
    if exclude_booking_id:
        query = query.where(Booking.id != exclude_booking_id)
    return list(await db.scalars(query))


@dataclass
class DayAvailability:
    hours: OperatingHour | None
    exceptions: list
    classes: list
    assignments: dict
    staff: dict
    bookings: list
    appointments: list
    counts: dict
    demos: dict


async def day_availability(db, merchant, day, now, service_ids):
    exceptions = await exceptions_for(db, merchant.id, day)
    sessions = await daily_sessions(db, merchant.id, day, exceptions)
    assignments = defaultdict(list)
    for service_id, staff_id in (await db.execute(select(
        ServiceStaff.service_id, ServiceStaff.staff_member_id,
    ).where(ServiceStaff.merchant_id == merchant.id,
            ServiceStaff.service_id.in_(service_ids)).order_by(ServiceStaff.staff_member_id))).all():
        assignments[service_id].append(staff_id)
    staff = {row.id: row for row in await db.scalars(select(StaffMember).where(
        StaffMember.merchant_id == merchant.id, StaffMember.is_active.is_(True),
    ))}
    rows = (await db.execute(select(Booking, Service.booking_mode).join(Service, and_(
        Service.id == Booking.service_id, Service.merchant_id == Booking.merchant_id,
    )).where(Booking.merchant_id == merchant.id, Booking.booking_date == day,
             occupying_booking(now)))).all()
    bookings, appointments, demos = [], [], defaultdict(int)
    for booking, mode in rows:
        bookings.append(booking)
        if mode == BookingMode.APPOINTMENT:
            appointments.append(booking)
        if booking.is_demo:
            demos[booking.batch_schedule_id] += 1
    counts = await class_seat_counts(db, merchant.id, [item.id for item in sessions], day, now)
    return DayAvailability(await operating_hour_for(db, merchant.id, day), exceptions, sessions,
                           assignments, staff, bookings, appointments, counts, demos)


def station_peak(bookings, start, end, gap=0):
    from app.services.schedule_exceptions import seconds

    first, last = seconds(start), seconds(end) + gap * 60
    boundary = []
    for booking in bookings:
        low = max(first, seconds(booking.start_time))
        high = min(last, seconds(booking.end_time) + (booking.buffer_minutes or 0) * 60)
        if low < high:
            boundary.extend(((low, 1), (high, -1)))
    peak, current = 0, 0
    for _, change in sorted(boundary):
        current += change
        peak = max(peak, current)
    return peak


async def appointment_availability(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    booking_date: date,
    now_utc: datetime,
    *,
    customer: bool,
    duration_minutes: int | None = None,
    buffer_minutes: int | None = None,
    permitted_staff: set[uuid.UUID] | None = None,
    exclude_booking_id: uuid.UUID | None = None,
    prepared: DayAvailability | None = None,
) -> list[dict[str, Any]]:
    rules = booking_rules(merchant)
    if customer and booking_date > booking_window_end(merchant, now_utc):
        return []
    gap = rules.buffer_minutes if buffer_minutes is None else buffer_minutes
    exceptions = (prepared.exceptions if prepared
                  else await exceptions_for(db, merchant.id, booking_date))
    classes = (prepared.classes if prepared
               else await daily_sessions(db, merchant.id, booking_date, exceptions))
    if any(item.kind == "BLOCK_DAY" for item in exceptions):
        return []
    hours = prepared.hours if prepared else await operating_hour_for(db, merchant.id, booking_date)
    windows = business_windows(hours)
    minutes = duration_minutes or service.duration_minutes
    if not windows or not minutes or minutes < 0 or permitted_staff == set():
        return []

    now_local = require_aware_utc(now_utc).astimezone(ZoneInfo(merchant.timezone))
    if booking_date < now_local.date():
        return []

    if prepared:
        assigned_staff_ids = prepared.assignments.get(service.id, [])
        staff = [prepared.staff[key] for key in assigned_staff_ids if key in prepared.staff
                 and (permitted_staff is None or key in permitted_staff)]
        staff_bookings = [row for row in prepared.bookings if row.staff_member_id is not None
                          and row.batch_schedule_id is None] if assigned_staff_ids else []
        merchant_resource_bookings = (
            [row for row in prepared.appointments if row.staff_member_id is None]
            if not assigned_staff_ids else []
        )
    else:
        assigned_staff_ids = list(
            await db.scalars(
                select(ServiceStaff.staff_member_id)
                .where(
                    ServiceStaff.service_id == service.id,
                    ServiceStaff.merchant_id == merchant.id,
                )
                .order_by(ServiceStaff.staff_member_id)
            )
        )
        staff = list(
            await db.scalars(
                select(StaffMember)
                .join(
                    ServiceStaff,
                    and_(
                        ServiceStaff.staff_member_id == StaffMember.id,
                        ServiceStaff.merchant_id == StaffMember.merchant_id,
                    ),
                )
                .where(
                    ServiceStaff.service_id == service.id,
                    ServiceStaff.merchant_id == merchant.id,
                    StaffMember.is_active.is_(True),
                )
                .order_by(StaffMember.id)
            )
        )
        if permitted_staff is not None:
            staff = [member for member in staff if member.id in permitted_staff]

        staff_bookings: list[Booking] = []
        merchant_resource_bookings: list[Booking] = []
        if assigned_staff_ids:
            staff_bookings = list(
                await db.scalars(
                    select(Booking).where(
                        Booking.merchant_id == merchant.id,
                        Booking.booking_date == booking_date,
                        Booking.staff_member_id.in_([member.id for member in staff]),
                        Booking.batch_schedule_id.is_(None),
                        occupying_booking(now_utc),
                    )
                )
            )
        else:
            merchant_resource_bookings = list(
                await db.scalars(
                    select(Booking)
                    .join(
                        Service,
                        and_(
                            Service.id == Booking.service_id,
                            Service.merchant_id == Booking.merchant_id,
                        ),
                    )
                    .where(
                        Booking.merchant_id == merchant.id,
                        Booking.booking_date == booking_date,
                        Booking.staff_member_id.is_(None),
                        Service.booking_mode == BookingMode.APPOINTMENT,
                        occupying_booking(now_utc),
                    )
                )
            )

    if exclude_booking_id is not None:
        staff_bookings = [booking for booking in staff_bookings if booking.id != exclude_booking_id]
        merchant_resource_bookings = [
            booking for booking in merchant_resource_bookings if booking.id != exclude_booking_id
        ]
    slots: list[dict[str, Any]] = []
    duration = timedelta(minutes=minutes)
    station_limit = getattr(merchant, "station_limit", None)
    room_bookings = []
    if station_limit:
        room_bookings = prepared.appointments if prepared else await station_bookings(
            db, merchant.id, booking_date, now_utc, exclude_booking_id=exclude_booking_id,
        )
    starts = []
    notice = now_utc + timedelta(minutes=rules.min_notice_minutes if customer else 0)
    interval = timedelta(minutes=rules.slot_interval_minutes)
    for opening, closing in windows:
        start = local_datetime(booking_date, opening, merchant.timezone)
        end = local_datetime(booking_date, closing, merchant.timezone)
        while start + duration <= end:
            if start > now_utc and start >= notice:
                starts.append(start)
            start += interval
    for slot_start in starts:
        slot_end = slot_start + duration
        if slot_start >= now_local:
            whole_business_closed = appointment_hours_blocked(
                exceptions, slot_start.time(), slot_end.time(),
            )
            room_full = bool(station_limit and station_peak(
                room_bookings, slot_start.time(), slot_end.time(), gap,
            ) >= station_limit)
            if whole_business_closed or room_full:
                available, available_staff = False, []
            elif assigned_staff_ids:
                available_staff = [
                    {"id": str(member.id), "name": member.name}
                    for member in staff
                    if staff_works(member, booking_date, slot_start.time(), slot_end.time())
                    and not blocked(
                        exceptions,
                        slot_start.time(),
                        slot_end.time(),
                        staff_id=member.id,
                    )
                    and not teacher_reserved(classes, member.id, slot_start.time(), slot_end.time())
                    and not any(
                        booking.staff_member_id == member.id
                        and appointments_overlap(booking, slot_start.time(), slot_end.time(), gap)
                        for booking in staff_bookings
                    )
                ]
                available = bool(available_staff)
            else:
                available_staff = []
                available = not blocked(exceptions, slot_start.time(), slot_end.time()) and (
                    bool(station_limit) or not any(
                    appointments_overlap(booking, slot_start.time(), slot_end.time(), gap)
                    for booking in merchant_resource_bookings
                    )
                )
            slots.append(
                {
                    "start_time": slot_start.strftime("%H:%M"),
                    "end_time": slot_end.strftime("%H:%M"),
                    "available": available,
                    "available_staff": available_staff,
                    **({"reason": f"All {station_limit} places are taken at this time."}
                       if room_full else {}),
                }
            )
    return slots


def class_occupying_booking(now):
    return or_(occupying_booking(now), Booking.booking_status.in_(
        (BookingStatus.COMPLETED, BookingStatus.NO_SHOW),
    ))


def monthly_enrolment_active(merchant_id, now, day):
    hold = select(PlanDue.id).where(
        PlanDue.merchant_id == merchant_id, PlanDue.client_plan_id == ClientPlan.id,
        or_(PlanDue.status == "CLAIMED",
            and_(PlanDue.status == "AWAITING", PlanDue.expires_at > now)),
    ).correlate(ClientPlan).exists()
    return or_(
        ClientPlan.status == "ACTIVE",
        and_(ClientPlan.status == "ENDED", ClientPlan.ends_on >= day),
        and_(ClientPlan.status == "REQUESTED", hold),
    )


async def class_capacity_calendar(db, merchant_id, schedules, days, now, *, exclude_plan_id):
    start, end = min(days), max(days)
    rows = await db.execute(select(
        Booking.batch_schedule_id, Booking.booking_date,
        func.coalesce(func.sum(Booking.seats).filter(class_occupying_booking(now)), 0),
    ).where(
        Booking.merchant_id == merchant_id, Booking.batch_schedule_id.in_(schedules),
        Booking.booking_date.between(start, end),
    ).group_by(Booking.batch_schedule_id, Booking.booking_date))
    booked = {(schedule, day): int(seats) for schedule, day, seats in rows}
    rows = await db.execute(select(
        PlanBatch.batch_schedule_id, PlanBatch.from_date, PlanBatch.to_date,
        ClientPlan.id, ClientPlan.status, ClientPlan.ends_on,
    ).join(ClientPlan, and_(
        ClientPlan.id == PlanBatch.client_plan_id, ClientPlan.merchant_id == PlanBatch.merchant_id,
    )).where(
        PlanBatch.merchant_id == merchant_id, PlanBatch.batch_schedule_id.in_(schedules),
        PlanBatch.from_date <= end, or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= start),
        *([ClientPlan.id != exclude_plan_id] if exclude_plan_id is not None else []),
        ClientPlan.kind == "MONTHLY",
        monthly_enrolment_active(merchant_id, now, start),
    ))
    enrolments = defaultdict(list)
    for schedule, begins, ends, plan_id, status, plan_end in rows:
        if status == "ENDED" and plan_end is not None:
            ends = min(ends or plan_end, plan_end)
        enrolments[schedule].append((begins, ends, plan_id))
    return booked, enrolments


async def class_seat_counts(
    db, merchant_id, schedules, day, now, *, exclude_booking_id=None, attendance=False,
    exclude_plan_id=None,
):
    """One definition for occupied class seats, including monthly enrollments."""
    if not schedules:
        return {}
    active = class_occupying_booking(now)
    booking_count = select(Booking.batch_schedule_id, func.sum(Booking.seats))
    unmarked = Booking.attendance_marked_at.is_(None)
    if attendance:
        marked = select(
            BookingGuest.booking_id, func.count().label("marked"),
        ).where(BookingGuest.merchant_id == merchant_id, BookingGuest.attendance.is_not(None)
                ).group_by(BookingGuest.booking_id).subquery()
        booking_count = booking_count.add_columns(func.sum(case(
            (Booking.seats > 1, Booking.seats - func.coalesce(marked.c.marked, 0)),
            (unmarked, 1), else_=0,
        )).filter(Booking.booking_status.in_((
            BookingStatus.CONFIRMED, BookingStatus.PAYMENT_UNDER_REVIEW,
            BookingStatus.COMPLETED, BookingStatus.NO_SHOW,
        )))).outerjoin(marked, marked.c.booking_id == Booking.id)
    booking_count = booking_count.where(
        Booking.merchant_id == merchant_id, Booking.booking_date == day,
        Booking.batch_schedule_id.in_(schedules), active,
    )
    if exclude_booking_id is not None:
        booking_count = booking_count.where(Booking.id != exclude_booking_id)
    bookings = (await db.execute(booking_count.group_by(Booking.batch_schedule_id))).all()

    students = select(
        PlanBatch.batch_schedule_id, func.count(func.distinct(ClientPlan.id)),
    ).join(ClientPlan, and_(
        ClientPlan.id == PlanBatch.client_plan_id, ClientPlan.merchant_id == PlanBatch.merchant_id,
    ))
    if attendance:
        students = students.add_columns(func.count(func.distinct(ClientPlan.id)).filter(
            ClientPlan.status == "ACTIVE", ClassMark.id.is_(None),
        )).outerjoin(ClassMark, and_(
            ClassMark.merchant_id == PlanBatch.merchant_id,
            ClassMark.client_plan_id == ClientPlan.id,
            ClassMark.batch_schedule_id == PlanBatch.batch_schedule_id, ClassMark.class_date == day,
        ))
    students = students.where(
        PlanBatch.merchant_id == merchant_id, PlanBatch.batch_schedule_id.in_(schedules),
        PlanBatch.from_date <= day, or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= day),
        ClientPlan.kind == "MONTHLY",
        monthly_enrolment_active(merchant_id, now, day),
    )
    if exclude_plan_id is not None:
        students = students.where(ClientPlan.id != exclude_plan_id)
    enrollment = (await db.execute(students.group_by(PlanBatch.batch_schedule_id))).all()
    counts = {schedule: (0, 0) for schedule in schedules}
    for row in [*bookings, *enrollment]:
        existing, unchecked = counts[row[0]]
        counts[row[0]] = existing + int(row[1] or 0), unchecked + (
            int(row[2] or 0) if attendance else 0
        )
    return counts


async def batch_availability(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    booking_date: date,
    now_utc: datetime,
    *,
    exclude_booking_id: uuid.UUID | None = None,
    allow_today_started: bool = False,
    prepared: DayAvailability | None = None,
) -> list[dict[str, Any]]:
    now_local = require_aware_utc(now_utc).astimezone(ZoneInfo(merchant.timezone))
    if booking_date < now_local.date():
        return []
    exceptions = (prepared.exceptions if prepared
                  else await exceptions_for(db, merchant.id, booking_date))
    if any(item.kind == "BLOCK_DAY" for item in exceptions):
        return []
    schedules = ([item for item in prepared.classes if item.service_id == service.id]
                 if prepared else [
        session
        for schedule in await class_schedules(
            db,
            merchant.id,
            service.id,
            booking_date,
        )
        if (session := resolve_session(schedule, booking_date, exceptions)) is not None
    ])
    if not schedules:
        return []
    counts = prepared.counts if prepared else await class_seat_counts(
        db, merchant.id, [schedule.id for schedule in schedules], booking_date, now_utc,
        exclude_booking_id=exclude_booking_id,
    )
    slots: list[dict[str, Any]] = []
    for schedule in schedules:
        session_start = local_datetime(booking_date, schedule.start_time, merchant.timezone)
        today_started = allow_today_started and booking_date == now_local.date()
        if session_start <= now_local and not today_started:
            continue
        remaining = max(schedule.max_capacity - counts[schedule.id][0], 0)
        teacher_name = None
        if prepared:
            staff_id = schedule.staff_member_id
            teacher = prepared.staff.get(staff_id)
            teacher_available = staff_id is None or (
                teacher is not None
                and staff_works(teacher, booking_date, schedule.start_time, schedule.end_time)
                and not teacher_reserved(prepared.classes, staff_id, schedule.start_time,
                                         schedule.end_time, exclude_batch_id=schedule.id)
                and not any(
                    row.staff_member_id == staff_id and row.batch_schedule_id != schedule.id
                    and overlaps(interval(row.start_time, row.end_time),
                                 interval(schedule.start_time, schedule.end_time))
                    for row in prepared.bookings
                )
            )
            teacher_name = teacher.name if teacher else None
        else:
            teacher_available = await teacher_is_free(
                db, merchant.id, booking_date, schedule, now_utc,
                exclude_booking_id=exclude_booking_id,
            )
            if schedule.staff_member_id is not None:
                teacher = await db.scalar(
                    select(StaffMember).where(
                        StaffMember.id == schedule.staff_member_id,
                        StaffMember.merchant_id == merchant.id,
                        StaffMember.is_active.is_(True),
                    )
                )
                teacher_available = teacher_available and teacher is not None and staff_works(
                    teacher, booking_date, schedule.start_time, schedule.end_time
                )
                teacher_name = teacher.name if teacher is not None else None
        demo_limit = getattr(service, "demo_seats_per_session", None)
        demo_remaining = 0
        if demo_limit:
            demo_taken = (prepared.demos.get(schedule.id, 0) if prepared
                          else await occupied_demo_seats(
                              db, merchant.id, schedule.id, booking_date, now_utc,
                              exclude_id=exclude_booking_id,
                          ))
            demo_remaining = max(0, min(remaining, demo_limit - demo_taken))
        slots.append(
            {
                "batch_schedule_id": str(schedule.id),
                "start_time": schedule.start_time.strftime("%H:%M"),
                "end_time": schedule.end_time.strftime("%H:%M"),
                "max_capacity": schedule.max_capacity,
                "remaining_capacity": remaining,
                **({"demo_seats_remaining": demo_remaining} if demo_limit else {}),
                "available": remaining > 0 and teacher_available,
                "teacher_name": teacher_name,
            }
        )
    return slots


async def occupied_demo_seats(db, merchant_id, schedule_id, day, now, *, exclude_id=None) -> int:
    query = select(func.count(Booking.id)).where(
        Booking.merchant_id == merchant_id, Booking.batch_schedule_id == schedule_id,
        Booking.booking_date == day, Booking.is_demo.is_(True), occupying_booking(now),
    )
    if exclude_id is not None:
        query = query.where(Booking.id != exclude_id)
    return int(await db.scalar(query) or 0)


async def custom_order_availability(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    booking_date: date,
    now_utc: datetime,
    *, prepared: DayAvailability | None = None,
) -> tuple[list[dict[str, Any]], datetime]:
    hours = prepared.hours if prepared else await operating_hour_for(db, merchant.id, booking_date)
    now_local = require_aware_utc(now_utc).astimezone(ZoneInfo(merchant.timezone))
    earliest = now_local + timedelta(hours=service.prep_lead_time_hours or 0)
    if booking_date < earliest.date():
        return [], earliest
    slots = []
    for opening, closing in business_windows(hours):
        allowed_start = max(local_datetime(booking_date, opening, merchant.timezone), earliest)
        if allowed_start == now_local or allowed_start.second or allowed_start.microsecond:
            allowed_start = allowed_start.replace(second=0, microsecond=0) + timedelta(minutes=1)
        window_end = local_datetime(booking_date, closing, merchant.timezone)
        if allowed_start < window_end:
            slots.append({
                "start_time": allowed_start.strftime("%H:%M"),
                "end_time": window_end.strftime("%H:%M"),
                "business_open_time": opening.strftime("%H:%M"),
                "business_close_time": closing.strftime("%H:%M"),
                "available": True,
            })
    return slots, earliest


async def get_availability(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    booking_date: date,
    clock: Clock = utc_now,
    *,
    customer: bool = True,
) -> tuple[list[dict[str, Any]], datetime | None]:
    now_utc = require_aware_utc(clock())
    if customer and booking_date > booking_window_end(merchant, now_utc):
        return [], None
    day_exceptions = await exceptions_for(db, merchant.id, booking_date)
    if any(item.kind == "BLOCK_DAY" for item in day_exceptions):
        return [], None
    if service.booking_mode == BookingMode.APPOINTMENT:
        return await appointment_availability(
            db, merchant, service, booking_date, now_utc, customer=customer,
        ), None
    if service.booking_mode == BookingMode.BATCH:
        return await batch_availability(
            db, merchant, service, booking_date, now_utc, allow_today_started=not customer,
        ), None
    return await custom_order_availability(db, merchant, service, booking_date, now_utc)

async def booking_move_availability(db, merchant, service, booking, day, now, *, customer):
    from app.services.appointments import saved_appointment_staff

    if customer and day > booking_window_end(merchant, now):
        return []
    if service.booking_mode == BookingMode.BATCH:
        slots = await batch_availability(
            db, merchant, service, day, now, exclude_booking_id=booking.id,
        )
        if getattr(booking, "is_demo", False) and not service.is_free_demo:
            for slot in slots:
                slot["available"] = slot["available"] and bool(slot.get("demo_seats_remaining"))
    elif service.booking_mode == BookingMode.CUSTOM_ORDER:
        windows, _ = await get_availability(
            db, merchant, service, day, lambda: now, customer=customer,
        )
        duration = datetime.combine(booking.booking_date, booking.end_time) - datetime.combine(
            booking.booking_date, booking.start_time,
        )
        slots = []
        for window in windows:
            start = datetime.combine(day, time.fromisoformat(window["start_time"]))
            end = start + duration
            closing = datetime.combine(day, time.fromisoformat(window["end_time"]))
            if duration > timedelta(0) and end <= closing:
                latest_start = (closing - duration).strftime("%H:%M")
                slots.append({**window, "latest_start_time": latest_start})
    else:
        slots = await appointment_availability(
            db, merchant, service, day, now, customer=customer,
            duration_minutes=booking.duration_minutes,
            buffer_minutes=getattr(booking, "buffer_minutes", 0) or 0,
            permitted_staff=await saved_appointment_staff(db, booking),
            exclude_booking_id=booking.id,
        )
        fixed_staff = (
            booking.staff_member_id if getattr(booking, "staff_requested", None) is not False
            else None
        )
        if fixed_staff:
            for slot in slots:
                slot["available"] = any(
                    member["id"] == str(fixed_staff) for member in slot["available_staff"]
                )
    if customer and getattr(merchant, "show_staff_to_customers", True) is False:
        for slot in slots:
            slot["available_staff"] = []
            slot["teacher_name"] = None
    return slots
