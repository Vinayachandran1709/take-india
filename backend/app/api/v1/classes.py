"""Class enrolment and attendance, always limited to the current business."""

from datetime import date, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import Field
from sqlalchemy import and_, func, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.plans import owned_plan, tenant_lock
from app.api.v1.schedule_exceptions import digest as fingerprint
from app.core.exceptions import AppError
from app.models import (
    BatchSchedule,
    Booking,
    BookingGuest,
    ClassMark,
    ClientPlan,
    ClientPlanService,
    Customer,
    Person,
    PlanBatch,
    PlanDue,
    PlanUse,
    ScheduleException,
    Service,
    StaffMember,
)
from app.models.enums import BookingMode, BookingStatus
from app.schemas.api import ApiModel
from app.services.availability_service import local_datetime, occupying_booking
from app.services.display import date_text, rupee_text
from app.services.finish_visit import adjust_booking_session, update_last_visit
from app.services.plans import add_batches, open_due
from app.services.quick_add import business_date
from app.services.schedule_exceptions import exceptions_for, interval, resolve_session
from app.services.upi import ensure_advance_ready

router = APIRouter(prefix="/merchants/me", tags=["class attendance"])


class Mark(ApiModel):
    kind: Literal["student", "guest", "booking"]
    id: UUID
    status: Literal["PRESENT", "ABSENT"]


class Marks(ApiModel):
    changes: list[Mark] = Field(min_length=1, max_length=200)


class MoveStudent(ApiModel):
    from_date: date
    old_batch_ids: list[UUID] = Field(min_length=1, max_length=28)
    batch_ids: list[UUID] = Field(min_length=1, max_length=28)


async def roster_session(db, merchant, schedule_id, day):
    row = (
        await db.execute(
            select(BatchSchedule, Service.title)
            .join(
                Service,
                and_(
                    Service.merchant_id == BatchSchedule.merchant_id,
                    Service.id == BatchSchedule.service_id,
                ),
            )
            .where(BatchSchedule.merchant_id == merchant.id, BatchSchedule.id == schedule_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "Class not found", 404)
    schedule, label = row
    session = (
        resolve_session(
            schedule,
            day,
            await exceptions_for(db, merchant.id, day),
        )
        if schedule.is_active
        else None
    )
    return session, label


async def roster_students(db, merchant, schedule_id, day, now):
    hold = (
        select(PlanDue.id)
        .where(
            PlanDue.merchant_id == merchant.id,
            PlanDue.client_plan_id == ClientPlan.id,
            open_due(now),
        )
        .correlate(ClientPlan)
        .exists()
    )
    return (
        await db.execute(
            select(ClientPlan, Person.name, ClassMark)
            .join(
                PlanBatch,
                and_(
                    PlanBatch.client_plan_id == ClientPlan.id,
                    PlanBatch.merchant_id == ClientPlan.merchant_id,
                ),
            )
            .join(
                Person,
                and_(Person.id == ClientPlan.person_id, Person.merchant_id == merchant.id),
            )
            .outerjoin(
                ClassMark,
                and_(
                    ClassMark.merchant_id == merchant.id,
                    ClassMark.client_plan_id == ClientPlan.id,
                    ClassMark.class_date == day,
                    ClassMark.batch_schedule_id == schedule_id,
                ),
            )
            .where(
                ClientPlan.merchant_id == merchant.id,
                ClientPlan.kind == "MONTHLY",
                PlanBatch.batch_schedule_id == schedule_id,
                PlanBatch.from_date <= day,
                or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= day),
                or_(
                    ClientPlan.status == "ACTIVE",
                    and_(ClientPlan.status == "ENDED", ClientPlan.ends_on >= day),
                    and_(ClientPlan.status == "REQUESTED", hold),
                ),
            )
            .order_by(Person.name)
        )
    ).all()


async def roster_bookings(db, merchant, schedule_id, day, now):
    return (
        await db.execute(
            select(
                Booking,
                Customer.full_name,
                Person.name,
                ClientPlan,
                func.coalesce(
                    select(func.sum(PlanUse.sessions))
                    .where(
                        PlanUse.merchant_id == merchant.id,
                        PlanUse.client_plan_id == ClientPlan.id,
                    )
                    .correlate(ClientPlan)
                    .scalar_subquery(),
                    0,
                ),
            )
            .join(
                Customer,
                and_(Customer.id == Booking.customer_id, Customer.merchant_id == merchant.id),
            )
            .outerjoin(
                Person,
                and_(Person.id == Booking.person_id, Person.merchant_id == merchant.id),
            )
            .outerjoin(
                ClientPlan,
                and_(
                    ClientPlan.id == Booking.client_plan_id,
                    ClientPlan.merchant_id == merchant.id,
                ),
            )
            .where(
                Booking.merchant_id == merchant.id,
                Booking.batch_schedule_id == schedule_id,
                Booking.booking_date == day,
                or_(
                    occupying_booking(now),
                    Booking.booking_status.in_(
                        (
                            BookingStatus.COMPLETED,
                            BookingStatus.NO_SHOW,
                        )
                    ),
                ),
            )
            .order_by(Booking.id)
        )
    ).all()


async def roster_guests(db, merchant_id, booking_ids):
    if not booking_ids:
        return []
    return list(
        await db.scalars(
            select(BookingGuest)
            .where(
                BookingGuest.merchant_id == merchant_id,
                BookingGuest.booking_id.in_(booking_ids),
            )
            .order_by(BookingGuest.sort_order)
        )
    )


def booking_attendance(booking):
    if booking.booking_status == BookingStatus.COMPLETED:
        return "PRESENT"
    if booking.booking_status == BookingStatus.NO_SHOW:
        return "ABSENT"
    return None


def may_mark_time(merchant, day, session, now):
    return (
        local_datetime(day, session.start_time, merchant.timezone) - timedelta(minutes=30)
        <= now
        <= local_datetime(day, session.end_time, merchant.timezone) + timedelta(days=7)
    )


@router.get("/classes/{schedule_id}/{day}")
async def get_class(
    schedule_id: UUID,
    day: date,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    session, label = await roster_session(db, merchant, schedule_id, day)
    if session is None:
        return {"name": label, "day": day, "closed": True, "roster": []}
    now = clock()
    students = await roster_students(db, merchant, schedule_id, day, now)
    bookings = await roster_bookings(db, merchant, schedule_id, day, now)
    students_by_plan = {plan.id: mark for plan, _, mark in students}
    guests = await roster_guests(db, merchant.id, [booking.id for booking, *_ in bookings])
    details = []
    today = business_date(merchant, now)
    for plan, name, mark in students:
        paid_through = plan.paid_till or plan.ends_on
        fee_due = plan.status == "ACTIVE" and (plan.paid_till is None or plan.paid_till < day)
        details.append(
            {
                "kind": "student",
                "id": plan.id,
                "customer_id": plan.customer_id,
                "name": name,
                "detail": (
                    "Payment waiting"
                    if plan.status == "REQUESTED"
                    else "Fee due since "
                    + date_text(
                        plan.paid_till + timedelta(days=1) if plan.paid_till else plan.starts_on,
                        today,
                    )
                    if fee_due
                    else ("Monthly, paid till " + date_text(paid_through, today)
                          if paid_through else "Monthly")
                ),
                "mark": mark.status if mark else None,
                "fee_due": fee_due,
                "editable": plan.status != "REQUESTED",
            }
        )
    for booking, client, person, plan, used in bookings:
        if plan and plan.id in students_by_plan:
            continue
        note = (
            "Free trial"
            if booking.is_demo
            else (
                f"{plan.name}, {plan.sessions_total - int(used)} left"
                if plan and plan.kind == "SESSIONS"
                else (
                    "Payment waiting"
                    if booking.booking_status == "PENDING_PAYMENT"
                    else "One class, " + rupee_text(booking.amount_paid) + " paid"
                )
            )
        )
        shared = {
            "customer_id": booking.customer_id,
            "detail": note,
            "editable": booking.booking_status in ("CONFIRMED", "COMPLETED", "NO_SHOW"),
        }
        group = [guest for guest in guests if guest.booking_id == booking.id]
        if group:
            details.extend(
                {
                    **shared,
                    "kind": "guest",
                    "id": guest.id,
                    "name": guest.name,
                    "mark": guest.attendance,
                }
                for guest in group
            )
        else:
            details.append(
                {
                    **shared,
                    "kind": "booking",
                    "id": booking.id,
                    "name": person or client,
                    "mark": booking_attendance(booking),
                }
            )
    teacher = (
        await db.scalar(
            select(StaffMember.name).where(
                StaffMember.merchant_id == merchant.id,
                StaffMember.id == session.staff_member_id,
            )
        )
        if session.staff_member_id
        else None
    )
    return {
        "name": label,
        "day": day,
        "closed": False,
        "service_id": session.service_id,
        "start_time": session.start_time,
        "end_time": session.end_time,
        "teacher": teacher,
        "capacity": session.max_capacity,
        "seats": len(details),
        "present": sum(row["mark"] == "PRESENT" for row in details),
        "absent": sum(row["mark"] == "ABSENT" for row in details),
        "unmarked": sum(row["mark"] is None and row["editable"] for row in details),
        "fees": sum(bool(row.get("fee_due")) for row in details),
        "editable": may_mark_time(merchant, day, session, now),
        "roster": sorted(details, key=lambda row: (row["name"].casefold(), str(row["id"]))),
    }


@router.post("/classes/{schedule_id}/{day}/marks")
async def mark_class(
    schedule_id: UUID,
    day: date,
    payload: Marks,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    await tenant_lock(db, merchant)
    session, _ = await roster_session(db, merchant, schedule_id, day)
    now = clock()
    if session is None or not may_mark_time(merchant, day, session, now):
        raise AppError("INVALID_STATE", "Attendance is closed for this class", 409)
    students = {
        plan.id: (plan, mark)
        for plan, _, mark in await roster_students(db, merchant, schedule_id, day, now)
    }
    bookings = {
        row[0].id: row[0]
        for row in await roster_bookings(db, merchant, schedule_id, day, now)
        if row[0].booking_status in ("CONFIRMED", "COMPLETED", "NO_SHOW")
    }
    guests = {
        guest.id: guest for guest in await roster_guests(db, merchant.id, list(bookings))
    }
    dirty = set()
    seen = set()
    for change in payload.changes:
        key = (change.kind, change.id)
        if key in seen:
            raise AppError("INVALID_ATTENDANCE", "Mark each person only once", 400)
        seen.add(key)
        if change.kind == "student" and change.id in students:
            plan, mark = students[change.id]
            if plan.status == "REQUESTED":
                raise AppError(
                    "INVALID_STATE", "This membership is still waiting for payment", 409
                )
            if mark is None:
                db.add(
                    ClassMark(
                        merchant_id=merchant.id,
                        client_plan_id=plan.id,
                        batch_schedule_id=schedule_id,
                        class_date=day,
                        status=change.status,
                        marked_at=now,
                    )
                )
            else:
                mark.status, mark.marked_at = change.status, now
        elif change.kind == "guest" and change.id in guests:
            guest = guests[change.id]
            guest.attendance = change.status
            dirty.add(guest.booking_id)
        elif (
            change.kind == "booking"
            and change.id in bookings
            and bookings[change.id].seats == 1
        ):
            booking = bookings[change.id]
            booking.booking_status = (
                BookingStatus.COMPLETED
                if change.status == "PRESENT"
                else BookingStatus.NO_SHOW
            )
            dirty.add(booking.id)
        else:
            raise AppError("NOT_FOUND", "This person is not on the class list", 404)
    for booking_id in dirty:
        booking = bookings[booking_id]
        if booking.seats > 1:
            states = [
                guest.attendance
                for guest in guests.values()
                if guest.booking_id == booking_id
            ]
            booking.booking_status = (
                BookingStatus.COMPLETED
                if "PRESENT" in states
                else BookingStatus.NO_SHOW
                if states and all(state == "ABSENT" for state in states)
                else BookingStatus.CONFIRMED
            )
        booking.attendance_marked_at = (
            now if booking.booking_status != BookingStatus.CONFIRMED else None
        )
        await adjust_booking_session(db, booking, booking.booking_status)
        await update_last_visit(db, booking)
    await db.commit()
    return {"saved": len(seen)}


@router.post("/plans/{plan_id}/move-student")
async def move_student(
    plan_id: UUID,
    payload: MoveStudent,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    await tenant_lock(db, merchant)
    await db.execute(select(BatchSchedule.id).where(
        BatchSchedule.merchant_id == merchant.id,
        BatchSchedule.id.in_(set(payload.old_batch_ids + payload.batch_ids)),
    ).order_by(BatchSchedule.id).with_for_update())
    plan = await owned_plan(db, merchant, plan_id)
    now = clock()
    if (
        plan.kind != "MONTHLY"
        or plan.status != "ACTIVE"
        or payload.from_date < business_date(merchant, now)
    ):
        raise AppError(
            "INVALID_STATE", "Choose a future move for an active monthly student", 409
        )
    old = list(
        await db.scalars(
            select(PlanBatch)
            .where(
                PlanBatch.client_plan_id == plan.id,
                PlanBatch.merchant_id == merchant.id,
                PlanBatch.batch_schedule_id.in_(payload.old_batch_ids),
                or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= payload.from_date),
            )
            .with_for_update()
        )
    )
    old_ids = set(payload.old_batch_ids)
    if {row.batch_schedule_id for row in old} != old_ids or old_ids & set(payload.batch_ids):
        raise AppError("INVALID_BATCH", "Choose the existing and new batches", 400)
    for row in old:
        if row.from_date >= payload.from_date:
            await db.delete(row)
        else:
            row.to_date = payload.from_date - timedelta(days=1)
    await db.flush()
    services = list(
        await db.scalars(
            select(ClientPlanService.service_id).where(
                ClientPlanService.merchant_id == merchant.id,
                ClientPlanService.client_plan_id == plan.id,
            )
        )
    )
    await add_batches(db, merchant, plan, services, payload.batch_ids, payload.from_date, now)
    await db.commit()
    return {"status": plan.status}


class Workshop(ApiModel):
    request_id: UUID
    title: str = Field(min_length=2, max_length=160)
    day: date
    start_time: time
    end_time: time
    capacity: int = Field(ge=1, le=200)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    advance: Decimal = Field(default=Decimal("0"), ge=0, max_digits=10, decimal_places=2)


@router.post("/classes/workshops", status_code=201)
async def add_workshop(
    payload: Workshop,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    await tenant_lock(db, merchant)
    digest = fingerprint(payload.model_dump(mode="json"))
    explicit = await db.scalar(
        select(ScheduleException).where(
            ScheduleException.merchant_id == merchant.id,
            ScheduleException.request_id == payload.request_id,
        )
    )
    if explicit:
        if explicit.request_hash != digest:
            raise AppError("REQUEST_CONFLICT", "Start a new one-day class", 409)
        return {"id": explicit.batch_schedule_id, "date": explicit.booking_date}
    if (
        payload.start_time >= payload.end_time
        or (local_datetime(payload.day, payload.start_time, merchant.timezone) <= clock())
        or payload.advance > payload.price
    ):
        raise AppError("INVALID_CLASS", "Choose a future class and a valid price", 400)
    ensure_advance_ready(merchant, payload.advance)
    offering = Service(
        merchant_id=merchant.id,
        title=payload.title,
        category="Classes",
        booking_mode=BookingMode.BATCH,
        price=payload.price,
        advance_token_amount=payload.advance,
        max_capacity=payload.capacity,
        is_active=True,
        payment_mode="ADVANCE" if payload.advance > 0 else "NONE",
    )
    db.add(offering)
    await db.flush()
    schedule = BatchSchedule(
        merchant_id=merchant.id,
        service_id=offering.id,
        one_off_date=payload.day,
        day_of_week=(payload.day.weekday() + 1) % 7,
        start_time=payload.start_time,
        end_time=payload.end_time,
        max_capacity=payload.capacity,
    )
    db.add(schedule)
    await db.flush()
    db.add(
        ScheduleException(
            merchant_id=merchant.id,
            service_id=offering.id,
            batch_schedule_id=schedule.id,
            kind="EXTRA_SESSION",
            booking_date=payload.day,
            start_time=payload.start_time,
            end_time=payload.end_time,
            max_capacity=payload.capacity,
            resources=[f"batch:{schedule.id}"],
            intervals=[interval(payload.start_time, payload.end_time)],
            request_id=payload.request_id,
            request_hash=digest,
        )
    )
    await db.commit()
    return {"id": schedule.id, "date": payload.day}
