"""Read the owner's day without making a database query for each visit or class."""

from datetime import date, time, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.operations import owner_booking, owner_booking_query
from app.core.clock import require_aware_utc
from app.core.exceptions import AppError
from app.models import (
    Booking,
    BookingGuest,
    ClassMark,
    ClientPlan,
    Customer,
    CustomerMessageTask,
    NextVisit,
    Person,
    PlanBatch,
    PlanDue,
    PlanUse,
    Service,
    StaffMember,
)
from app.models.enums import BookingStatus
from app.schemas.operations import OwnerBooking
from app.services.availability_service import local_datetime, occupying_booking
from app.services.schedule_exceptions import daily_sessions, exceptions_for

router = APIRouter(prefix="/merchants/me", tags=["owner today"])
VISIBLE = (
    BookingStatus.CONFIRMED, BookingStatus.PAYMENT_UNDER_REVIEW,
    BookingStatus.COMPLETED, BookingStatus.NO_SHOW,
)
PAGE_SIZE = 50


class TodayClass(BaseModel):
    id: str
    name: str
    teacher: str | None
    start_time: time
    end_time: time
    seats: int
    capacity: int
    unmarked: int | None


class TodayAction(BaseModel):
    id: str
    kind: Literal["payment", "plan_payment", "plan_request", "refund"]
    name: str
    description: str
    amount: Decimal
    day: date | None = None
    at: time | None = None
    reference: str | None = None


class ClosedTime(BaseModel):
    id: str
    start_time: time | None
    end_time: time | None


class TodayResponse(BaseModel):
    date: date
    today: date
    tomorrow: date
    today_count: int
    tomorrow_count: int
    visits: list[OwnerBooking]
    classes: list[TodayClass]
    attention: list[TodayAction]
    attention_count: int
    closed: list[ClosedTime]
    cancelled: int
    show_staff: bool
    follow_up: dict[str, int]
    total: int
    offset: int


def class_occupancy(now):
    return or_(occupying_booking(now), Booking.booking_status.in_(
        (BookingStatus.COMPLETED, BookingStatus.NO_SHOW),
    ))


async def classes_for_day(db, merchant, day, now, exceptions, labels, staff):
    sessions = await daily_sessions(db, merchant.id, day, exceptions)
    if not sessions:
        return []
    ids = [item.id for item in sessions]
    marked_guests = (
        select(BookingGuest.booking_id, func.count().label("marked"))
        .where(BookingGuest.merchant_id == merchant.id, BookingGuest.attendance.is_not(None))
        .group_by(BookingGuest.booking_id).subquery()
    )
    booking_rows = await db.execute(select(
        Booking.batch_schedule_id, func.sum(Booking.seats),
        func.sum(case(
            (Booking.seats > 1, Booking.seats - func.coalesce(marked_guests.c.marked, 0)),
            (Booking.attendance_marked_at.is_(None), 1),
            else_=0,
        )).filter(Booking.booking_status.in_(VISIBLE)),
    ).outerjoin(marked_guests, marked_guests.c.booking_id == Booking.id).where(
        Booking.merchant_id == merchant.id, Booking.booking_date == day,
        Booking.batch_schedule_id.in_(ids), class_occupancy(now),
    ).group_by(Booking.batch_schedule_id))
    booking_counts = {schedule: (seats or 0, unmarked or 0)
                      for schedule, seats, unmarked in booking_rows}
    active_hold = select(PlanDue.id).where(
        PlanDue.merchant_id == merchant.id, PlanDue.client_plan_id == ClientPlan.id,
        or_(PlanDue.status == "CLAIMED",
            and_(PlanDue.status == "AWAITING", PlanDue.expires_at > now)),
    ).correlate(ClientPlan).exists()
    plan_rows = await db.execute(select(
        PlanBatch.batch_schedule_id, func.count(func.distinct(ClientPlan.id)),
        func.count(func.distinct(ClientPlan.id)).filter(
            ClientPlan.status == "ACTIVE", ClassMark.id.is_(None),
        ),
    ).join(ClientPlan, and_(
        ClientPlan.id == PlanBatch.client_plan_id, ClientPlan.merchant_id == PlanBatch.merchant_id,
    )).outerjoin(ClassMark, and_(
        ClassMark.merchant_id == PlanBatch.merchant_id, ClassMark.client_plan_id == ClientPlan.id,
        ClassMark.batch_schedule_id == PlanBatch.batch_schedule_id, ClassMark.class_date == day,
    )).where(
        PlanBatch.merchant_id == merchant.id, PlanBatch.batch_schedule_id.in_(ids),
        PlanBatch.from_date <= day, or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= day),
        ClientPlan.kind == "MONTHLY",
        or_(ClientPlan.status == "ACTIVE", and_(ClientPlan.status == "REQUESTED", active_hold)),
    ).group_by(PlanBatch.batch_schedule_id))
    plan_counts = {schedule: (seats, unmarked) for schedule, seats, unmarked in plan_rows}
    items = []
    for item in sessions:
        if item.service_id not in labels:
            continue
        booked, unchecked = booking_counts.get(item.id, (0, 0))
        enrolled, unmarked = plan_counts.get(item.id, (0, 0))
        started = local_datetime(day, item.start_time, merchant.timezone) <= now
        items.append(TodayClass(
            id=str(item.id), name=labels[item.service_id], teacher=staff.get(item.staff_member_id),
            start_time=item.start_time, end_time=item.end_time, seats=int(booked + enrolled),
            capacity=item.max_capacity, unmarked=int(unchecked + unmarked) if started else None,
        ))
    return items


async def attention_for_owner(db, merchant):
    booking_filter = or_(Booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW,
                         Booking.refund_due.is_(True))
    booking_time = func.coalesce(
        Booking.payment_claimed_at, Booking.cancelled_at, Booking.created_at,
    )
    booking_rows = (await db.execute(select(
        Booking, Customer.full_name, Service.title, booking_time,
        func.count().over().label("total"),
    ).join(Customer, and_(
        Customer.id == Booking.customer_id, Customer.merchant_id == Booking.merchant_id,
    )).join(Service, and_(
        Service.id == Booking.service_id, Service.merchant_id == Booking.merchant_id,
    )).where(Booking.merchant_id == merchant.id, booking_filter)
        .order_by(booking_time, Booking.id).limit(3))).all()
    latest = select(PlanDue.id).where(
        PlanDue.merchant_id == ClientPlan.merchant_id, PlanDue.client_plan_id == ClientPlan.id,
        PlanDue.status == "CLAIMED",
    ).order_by(PlanDue.claimed_at, PlanDue.id).limit(1).correlate(ClientPlan).scalar_subquery()
    plan_time = func.coalesce(PlanDue.claimed_at, ClientPlan.created_at)
    plan_rows = (await db.execute(select(
        ClientPlan, Customer.full_name, Person.name, PlanDue, plan_time,
        func.count().over().label("total"),
    ).join(Customer, and_(
        Customer.id == ClientPlan.customer_id, Customer.merchant_id == ClientPlan.merchant_id,
    )).join(Person, and_(
        Person.id == ClientPlan.person_id, Person.merchant_id == ClientPlan.merchant_id,
    )).outerjoin(PlanDue, and_(
        PlanDue.id == latest, PlanDue.merchant_id == ClientPlan.merchant_id,
    )).where(ClientPlan.merchant_id == merchant.id, or_(
        ClientPlan.status == "REQUESTED", PlanDue.id.is_not(None),
    )).order_by(plan_time, ClientPlan.id).limit(3))).all()
    cards = []
    for item, name, title, when, _ in booking_rows:
        refund = item.refund_due and item.booking_status != BookingStatus.PAYMENT_UNDER_REVIEW
        cards.append((when, TodayAction(
            kind="refund" if refund else "payment", id=str(item.id),
            name=item.customer_display_name or name, description=item.service_title or title,
            amount=item.amount_paid if refund else item.amount_to_pay, day=item.booking_date,
            at=item.start_time, reference=item.payment_txn_ref,
        )))
    for plan, name, person, due, when, _ in plan_rows:
        cards.append((when, TodayAction(
            kind="plan_payment" if due is not None else "plan_request",
            id=str(plan.id), name=name if name == person else f"{name} · for {person}",
            description=plan.name, amount=due.amount if due is not None else plan.price,
            reference=due.txn_ref if due is not None else None,
        )))
    cards.sort(key=lambda item: (item[0], item[1].id))
    total = (booking_rows[0][-1] if booking_rows else 0) + (plan_rows[0][-1] if plan_rows else 0)
    return [card for _, card in cards[:3]], total


async def follow_up_totals(db, merchant_id, today, tomorrow):
    plan_uses = select(func.coalesce(func.sum(PlanUse.sessions), 0)).where(
        PlanUse.merchant_id == merchant_id, PlanUse.client_plan_id == ClientPlan.id,
    ).correlate(ClientPlan).scalar_subquery()
    filters = {
        "messages": select(func.count(CustomerMessageTask.id)).where(
            CustomerMessageTask.merchant_id == merchant_id, CustomerMessageTask.status == "PENDING",
        ),
        "reminders": select(func.count(func.distinct(Booking.customer_id))).where(
            Booking.merchant_id == merchant_id, Booking.booking_date == tomorrow,
            Booking.booking_status == BookingStatus.CONFIRMED,
            Booking.whatsapp_consent_at.is_not(None),
        ),
        "next_visits": select(func.count(func.distinct(NextVisit.person_id))).where(
            NextVisit.merchant_id == merchant_id, NextVisit.status == "WAITING",
            NextVisit.due_on <= today + timedelta(days=3),
        ),
        "fees": select(func.count(func.distinct(ClientPlan.person_id))).where(
            ClientPlan.merchant_id == merchant_id, ClientPlan.status == "ACTIVE", or_(
                and_(ClientPlan.kind == "MONTHLY",
                     or_(ClientPlan.paid_till.is_(None),
                         ClientPlan.paid_till <= today + timedelta(days=3))),
                and_(ClientPlan.kind == "SESSIONS", or_(
                    ClientPlan.sessions_total - plan_uses <= 2,
                    ClientPlan.ends_on <= today + timedelta(days=7),
                )),
            ),
        ),
    }
    return dict((await db.execute(select(
        *(v.scalar_subquery().label(k) for k, v in filters.items()),
    ))).mappings().one())


@router.get("/today", response_model=TodayResponse)
async def owner_today(
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock, response: Response,
    day: Annotated[date | None, Query(alias="date")] = None,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    now = require_aware_utc(clock())
    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    tomorrow = today + timedelta(days=1)
    day = day or today
    if day not in (today, tomorrow):
        raise AppError("INVALID_DATE", "Choose today or tomorrow", 422)
    count_rows = await db.execute(select(
        Booking.booking_date, func.count(Booking.id),
    ).where(
        Booking.merchant_id == merchant.id, Booking.booking_date.in_((today, tomorrow)),
        Booking.booking_status.in_(VISIBLE),
    ).group_by(Booking.booking_date))
    booking_counts = dict(count_rows.all())
    visits = [owner_booking(row, now, merchant) for row in await db.execute(
        owner_booking_query(merchant.id).where(
            Booking.booking_date == day, Booking.booking_status.in_(VISIBLE),
            Booking.batch_schedule_id.is_(None),
        ).order_by(Booking.start_time, Booking.id).limit(offset + PAGE_SIZE)
    )]
    appointments = await db.execute(select(
        func.count().filter(
            Booking.booking_status.in_(VISIBLE), Booking.batch_schedule_id.is_(None),
        ),
        func.count().filter(Booking.booking_status == BookingStatus.CANCELLED),
    ).where(Booking.merchant_id == merchant.id, Booking.booking_date == day))
    visit_total, cancelled = appointments.one()
    services = dict((await db.execute(select(Service.id, Service.title).where(
        Service.merchant_id == merchant.id, Service.is_active.is_(True),
    ))).all())
    staff_rows = (await db.execute(select(
        StaffMember.id, StaffMember.name, StaffMember.is_active,
    ).where(StaffMember.merchant_id == merchant.id))).all()
    staff = {staff_id: name for staff_id, name, _ in staff_rows}
    exceptions = await exceptions_for(db, merchant.id, day)
    classes = await classes_for_day(db, merchant, day, now, exceptions, services, staff)
    timeline = sorted(
        [(v.start_time, str(v.id), v) for v in visits] + [(c.start_time, c.id, c) for c in classes],
        key=lambda item: (item[0], item[1]),
    )[offset:offset + PAGE_SIZE]
    attention, attention_count = await attention_for_owner(db, merchant)
    return TodayResponse(
        date=day, today=today, tomorrow=tomorrow, today_count=booking_counts.get(today, 0),
        tomorrow_count=booking_counts.get(tomorrow, 0),
        visits=[v for _, _, v in timeline if isinstance(v, OwnerBooking)],
        classes=[v for _, _, v in timeline if isinstance(v, TodayClass)],
        total=visit_total + len(classes), offset=offset,
        attention=attention, attention_count=attention_count, cancelled=cancelled,
        closed=[ClosedTime(id=str(x.id), start_time=x.start_time, end_time=x.end_time)
                for x in exceptions if x.kind in {"BLOCK_DAY", "BLOCK_HOURS"}],
        show_staff=sum(active for _, _, active in staff_rows) > 1,
        follow_up=await follow_up_totals(db, merchant.id, today, tomorrow),
    )
