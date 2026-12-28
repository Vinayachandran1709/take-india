"""One queue of work for the owner; customer messages are prepared text only."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel
from sqlalchemy import Date, and_, case, func, literal, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.plans import owned_plan
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    BatchSchedule,
    Booking,
    ClassMark,
    ClientMessage,
    ClientPlan,
    ClientPlanService,
    Customer,
    CustomerMessageTask,
    NextVisit,
    Person,
    PlanUse,
    ScheduleException,
    Service,
)
from app.services.availability_service import local_datetime
from app.services.consents import message_consent
from app.services.customer_messages import task_query
from app.services.display import date_text, first_name, rupee_text, wa_link
from app.services.plans import create_plan_link, plan_capacity
from app.services.quick_add import business_date
from app.services.schedule_exceptions import resolve_session

router = APIRouter(prefix="/merchants/me", tags=["follow up"])
Tab = Literal["messages", "reminders", "next-visits", "fees", "trials", "not-seen"]
TABS = ("messages", "reminders", "next-visits", "fees", "trials", "not-seen")


def opened_on(merchant, kind, reference, now):
    return (
        select(func.timezone(merchant.timezone, func.max(ClientMessage.opened_at)).cast(Date))
        .where(
            ClientMessage.merchant_id == merchant.id,
            ClientMessage.kind == kind,
            ClientMessage.ref_id == reference,
            ClientMessage.opened_at > now - timedelta(days=7),
        )
        .scalar_subquery()
    )


def booking_items(merchant, tab, day, now, keep_opened):
    kind = "REMINDER" if tab == "reminders" else "TRIAL_FOLLOW_UP"
    opened = opened_on(merchant, kind, Booking.id, now)
    query = (
        select(
            Booking.id.label("id"),
            Booking.id.label("booking_id"),
            Booking.customer_id.label("client_id"),
            func.coalesce(Booking.person_id, Booking.customer_id).label("who"),
            Booking.service_id.label("service_id"),
            Booking.staff_member_id.label("staff_id"),
            Customer.phone_number.label("phone"),
            Customer.full_name.label("client_name"),
            func.coalesce(Person.name, Customer.full_name).label("name"),
            Booking.service_title.label("detail"),
            literal(kind).label("kind"),
            Booking.booking_date.label("day"),
            Booking.start_time.label("at"),
            opened.label("opened_on"),
        )
        .join(
            Customer,
            and_(Customer.id == Booking.customer_id, Customer.merchant_id == merchant.id),
        )
        .outerjoin(
            Person, and_(Person.id == Booking.person_id, Person.merchant_id == merchant.id)
        )
        .where(
            Booking.merchant_id == merchant.id,
            *([] if keep_opened and tab == "trials" else [opened.is_(None)]),
        )
    )
    if tab == "reminders":
        return query.where(
            Booking.booking_status == "CONFIRMED",
            Booking.booking_date == day + timedelta(days=1),
        )
    later = Booking.__table__.alias("later_booking")
    return query.where(
        Booking.booking_date >= day - timedelta(days=14),
        Booking.booking_status == "COMPLETED",
        Booking.is_demo.is_(True),
        ~select(ClientPlan.id)
        .where(
            ClientPlan.merchant_id == merchant.id,
            ClientPlan.person_id == Booking.person_id,
            ClientPlan.status.in_(("REQUESTED", "ACTIVE")),
        )
        .exists(),
        ~select(later.c.id)
        .where(
            later.c.merchant_id == merchant.id,
            later.c.person_id == Booking.person_id,
            later.c.booking_date >= Booking.booking_date,
            later.c.amount_paid > 0,
            later.c.booking_status != "CANCELLED",
        )
        .exists(),
        ~select(ClientMessage.id)
        .where(
            ClientMessage.merchant_id == merchant.id,
            ClientMessage.kind == "TRIAL_NOT_INTERESTED",
            ClientMessage.ref_id == Booking.id,
        )
        .exists(),
    )


def fee_items(merchant, day, now, tab, keep_opened, held_services):
    remaining = ClientPlan.sessions_total - func.coalesce(
        select(func.sum(PlanUse.sessions))
        .where(
            PlanUse.merchant_id == merchant.id,
            PlanUse.client_plan_id == ClientPlan.id,
        )
        .correlate(ClientPlan)
        .scalar_subquery(),
        0,
    )
    kind = case((ClientPlan.kind == "MONTHLY", "FEE_DUE"), else_="SESSIONS_LEFT")
    opened = (opened_on(merchant, kind, ClientPlan.id, now)
              if tab == "fees" else literal(None, type_=Date))
    query = (
        select(
            ClientPlan.id.label("id"),
            literal(None).label("booking_id"),
            ClientPlan.customer_id.label("client_id"),
            ClientPlan.person_id.label("who"),
            literal(None).label("service_id"),
            literal(None).label("staff_id"),
            Customer.phone_number.label("phone"),
            Customer.full_name.label("client_name"),
            Person.name.label("name"),
            ClientPlan.name.label("detail"),
            kind.label("kind"),
            func.coalesce(
                ClientPlan.paid_till, ClientPlan.ends_on, ClientPlan.starts_on
            ).label("day"),
            literal(None).label("at"),
            opened.label("opened_on"),
        )
        .join(
            Person, and_(Person.id == ClientPlan.person_id, Person.merchant_id == merchant.id)
        )
        .join(
            Customer,
            and_(Customer.id == ClientPlan.customer_id, Customer.merchant_id == merchant.id),
        )
        .where(ClientPlan.merchant_id == merchant.id, ClientPlan.status == "ACTIVE")
    )
    if tab == "fees":
        return query.where(
            *([] if keep_opened else [opened.is_(None)]),
            or_(
                and_(
                    ClientPlan.kind == "MONTHLY",
                    func.coalesce(ClientPlan.paid_till, ClientPlan.starts_on)
                    <= day + timedelta(days=3),
                ),
                and_(
                    ClientPlan.kind == "SESSIONS",
                    or_(remaining <= 2, ClientPlan.ends_on <= day + timedelta(days=7)),
                ),
            ),
        )
    last_present = (
        select(func.max(ClassMark.class_date))
        .where(
            ClassMark.merchant_id == merchant.id,
            ClassMark.client_plan_id == ClientPlan.id,
            ClassMark.status == "PRESENT",
        )
        .correlate(ClientPlan)
        .scalar_subquery()
    )
    class_held = (
        select(ClassMark.id)
        .where(
            ClassMark.merchant_id == merchant.id,
            ClassMark.client_plan_id == ClientPlan.id,
            ClassMark.class_date >= day - timedelta(days=7),
        )
        .exists()
    )
    covered = select(ClientPlanService.service_id).where(
        ClientPlanService.merchant_id == merchant.id,
        ClientPlanService.client_plan_id == ClientPlan.id,
    ).correlate(ClientPlan)
    last_session = select(func.max(Booking.booking_date)).where(
        Booking.merchant_id == merchant.id,
        Booking.person_id == ClientPlan.person_id, Booking.customer_id == ClientPlan.customer_id,
        Booking.batch_schedule_id.is_not(None), Booking.attendance_marked_at.is_not(None),
        Booking.booking_status == "COMPLETED",
        Booking.service_id.in_(covered),
    ).correlate(ClientPlan).scalar_subquery()
    threshold = day - timedelta(days=7)
    return query.where(or_(
        and_(ClientPlan.kind == "MONTHLY", class_held,
             func.coalesce(last_present, ClientPlan.starts_on) < threshold),
        and_(ClientPlan.kind == "SESSIONS", ClientPlan.ends_on >= day, last_session < threshold,
             covered.where(ClientPlanService.service_id.in_(held_services)).exists()),
    ))


async def recently_held_session_services(db, merchant, now):
    today = business_date(merchant, now)
    week_start = today - timedelta(days=7)
    services = select(ClientPlanService.service_id).join(ClientPlan, and_(
        ClientPlan.id == ClientPlanService.client_plan_id,
        ClientPlan.merchant_id == ClientPlanService.merchant_id,
    )).where(
        ClientPlanService.merchant_id == merchant.id, ClientPlan.kind == "SESSIONS",
        ClientPlan.status == "ACTIVE", ClientPlan.ends_on >= today,
    )
    schedules = list(await db.scalars(select(BatchSchedule).where(
        BatchSchedule.merchant_id == merchant.id, BatchSchedule.is_active.is_(True),
        BatchSchedule.service_id.in_(services),
        or_(BatchSchedule.one_off_date.is_(None),
            BatchSchedule.one_off_date.between(week_start, today)),
    )))
    if not schedules:
        return set()
    exceptions = defaultdict(list)
    for row in await db.scalars(select(ScheduleException).where(
        ScheduleException.merchant_id == merchant.id,
        ScheduleException.booking_date.between(week_start, today),
        ScheduleException.is_active.is_(True),
    )):
        exceptions[row.booking_date].append(row)
    held = set()
    for offset in range(8):
        day = week_start + timedelta(days=offset)
        for batch in schedules:
            if batch.service_id in held:
                continue
            session = resolve_session(batch, day, exceptions[day])
            if session and local_datetime(day, session.start_time, merchant.timezone) <= now:
                held.add(batch.service_id)
    return held


def next_items(merchant, day, now, keep_opened):
    opened = opened_on(merchant, "NEXT_VISIT", NextVisit.id, now)
    return (
        select(
            NextVisit.id.label("id"),
            NextVisit.from_booking_id.label("booking_id"),
            NextVisit.customer_id.label("client_id"),
            NextVisit.person_id.label("who"),
            NextVisit.service_id.label("service_id"),
            NextVisit.staff_member_id.label("staff_id"),
            Customer.phone_number.label("phone"),
            Customer.full_name.label("client_name"),
            Person.name.label("name"),
            Service.title.label("detail"),
            literal("NEXT_VISIT").label("kind"),
            NextVisit.due_on.label("day"),
            literal(None).label("at"),
            opened.label("opened_on"),
        )
        .join(
            Person, and_(Person.id == NextVisit.person_id, Person.merchant_id == merchant.id)
        )
        .join(
            Customer,
            and_(Customer.id == NextVisit.customer_id, Customer.merchant_id == merchant.id),
        )
        .join(
            Service,
            and_(Service.id == NextVisit.service_id, Service.merchant_id == merchant.id),
        )
        .where(
            NextVisit.merchant_id == merchant.id,
            NextVisit.status == "WAITING",
            NextVisit.due_on <= day + timedelta(days=3),
            *([] if keep_opened else [opened.is_(None)]),
        )
    )


def follow_source(merchant, tab, now, keep_opened, held_services):
    day = business_date(merchant, now)
    if tab == "messages":
        base = task_query(merchant, now)
        return base.with_only_columns(
            CustomerMessageTask.id.label("id"),
            Booking.id.label("booking_id"),
            Booking.customer_id.label("client_id"),
            func.coalesce(Booking.person_id, Booking.customer_id).label("who"),
            Booking.service_id.label("service_id"),
            Booking.staff_member_id.label("staff_id"),
            Customer.phone_number.label("phone"),
            Customer.full_name.label("client_name"),
            Customer.full_name.label("name"),
            Booking.service_title.label("detail"),
            CustomerMessageTask.kind.label("kind"),
            Booking.booking_date.label("day"),
            Booking.start_time.label("at"),
            literal(None, type_=Date).label("opened_on"),
        )
    if tab in {"fees", "not-seen"}:
        return fee_items(merchant, day, now, tab, keep_opened, held_services)
    if tab == "next-visits":
        return next_items(merchant, day, now, keep_opened)
    return booking_items(merchant, tab, day, now, keep_opened)


def distinct_items(merchant, tab, now, *, keep_opened=False, held_services=()):
    rows = follow_source(merchant, tab, now, keep_opened, held_services).subquery()
    return (
        select(rows)
        .distinct(rows.c.who)
        .order_by(rows.c.who, rows.c.opened_on.is_not(None), rows.c.day, rows.c.id)
        .subquery()
    )


async def follow_counts(db, merchant, now, *, held_services=None):
    if held_services is None:
        held_services = await recently_held_session_services(db, merchant, now)
    statements = {
        tab: select(func.count())
        .select_from(distinct_items(merchant, tab, now, held_services=held_services))
        .scalar_subquery()
        for tab in TABS
    }
    return dict(
        (await db.execute(select(*(stmt.label(key) for key, stmt in statements.items()))))
        .mappings()
        .one()
    )


@router.get("/follow-up")
async def list_followup(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    tab: Tab = "messages",
    offset: int = Query(default=0, ge=0, le=1_000_000),
):
    response.headers["Cache-Control"] = "no-store"
    now = clock()
    held_services = await recently_held_session_services(db, merchant, now)
    rows = distinct_items(merchant, tab, now, keep_opened=True, held_services=held_services)
    found = (
        (
            await db.execute(
                select(rows)
                .order_by(
                    rows.c.opened_on.is_not(None),
                    rows.c.day,
                    rows.c.at,
                    rows.c.name,
                )
                .offset(offset)
                .limit(31)
            )
        )
        .mappings()
        .all()
    )
    return {
        "counts": await follow_counts(db, merchant, now, held_services=held_services),
        "items": [dict(row) for row in found[:30]],
        "has_more": len(found) > 30,
    }


class VisitUpdate(BaseModel):
    due_on: date | None = None
    close: bool = False


@router.patch("/next-visits/{visit_id}")
async def edit_next_visit(
    visit_id: UUID,
    payload: VisitUpdate,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    visit = await db.scalar(
        select(NextVisit)
        .where(
            NextVisit.merchant_id == merchant.id,
            NextVisit.id == visit_id,
            NextVisit.status == "WAITING",
        )
        .with_for_update()
    )
    if visit is None:
        raise AppError("NOT_FOUND", "Next visit not found", 404)
    if payload.close:
        visit.status, visit.closed_at = "CLOSED", clock()
    elif payload.due_on is None or payload.due_on < business_date(merchant, clock()):
        raise AppError("INVALID_DATE", "Choose today or a later date", 400)
    else:
        visit.due_on = payload.due_on
    await db.commit()
    return {"status": visit.status}


@router.post("/trials/{booking_id}/close")
async def dismiss_trial(
    booking_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    booking = await db.scalar(
        select(Booking)
        .where(
            Booking.merchant_id == merchant.id,
            Booking.id == booking_id,
            Booking.booking_status == "COMPLETED",
            Booking.is_demo.is_(True),
        )
        .with_for_update()
    )
    if booking is None:
        raise AppError("NOT_FOUND", "Trial not found", 404)
    seen = await db.scalar(
        select(ClientMessage.id)
        .where(
            ClientMessage.merchant_id == merchant.id,
            ClientMessage.kind == "TRIAL_NOT_INTERESTED",
            ClientMessage.ref_id == booking.id,
        )
        .limit(1)
    )
    if not seen:
        db.add(
            ClientMessage(
                merchant_id=merchant.id,
                customer_id=booking.customer_id,
                ref_id=booking.id,
                kind="TRIAL_NOT_INTERESTED",
                opened_at=clock(),
            )
        )
    await db.commit()
    return {"closed": True}


class PlanDraft(BaseModel):
    kind: Literal["FEE_DUE", "SESSIONS_LEFT", "PLAN_READY"]


@router.post("/plans/{plan_id}/message-preview")
async def plan_draft(
    plan_id: UUID,
    payload: PlanDraft,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    plan = await owned_plan(db, merchant, plan_id)
    customer = await db.scalar(select(Customer).where(
        Customer.id == plan.customer_id, Customer.merchant_id == merchant.id,
    ))
    if not customer or not message_consent(customer):
        raise AppError("NO_CONSENT", "No permission for this message yet", 409)
    if plan.status != "ACTIVE":
        raise AppError("INVALID_STATE", "This plan is no longer active", 409)
    person = await db.scalar(select(Person).where(
        Person.id == plan.person_id, Person.merchant_id == merchant.id,
        Person.customer_id == plan.customer_id,
    ))
    plan_name = plan.name
    if customer.full_name.casefold() != person.name.casefold():
        plan_name += f" for {person.name}"
    token = create_plan_link(db, plan)
    link = f"{get_settings().public_storefront_url.rstrip('/')}/plan/{token}"
    first = first_name(customer.full_name)
    business = merchant.business_name
    now = clock()
    today = business_date(merchant, now)
    remaining, _ = await plan_capacity(db, plan, merchant, now)
    if payload.kind == "FEE_DUE" and plan.kind == "MONTHLY":
        day = plan.paid_till + timedelta(days=1) if plan.paid_till else plan.starts_on
        when = "was" if day < business_date(merchant, now) else "is"
        text = (
            f"Hi {first}, the fee for {plan_name} at {business} {when} due "
            f"on {date_text(day, today)}: "
            f"{rupee_text(plan.price)}.\n\nSee and pay: {link}"
        )
    elif payload.kind == "SESSIONS_LEFT" and remaining is not None:
        words = "1 session is left" if remaining == 1 else f"{remaining} sessions are left"
        text = f"Hi {first}, {words} in {plan_name} at {business}.\n\nRenew: {link}"
    elif payload.kind == "PLAN_READY":
        duration = "1 session, use it" if remaining == 1 else f"{remaining} sessions, use them"
        summary = (
            f"Paid till {date_text(plan.paid_till, today)}."
            if plan.paid_till
            else (
                f"{duration} by {date_text(plan.ends_on, today)}."
                if plan.ends_on
                else ""
            )
        )
        text = (
            f"Hi {first}, {plan_name} at {business} is active. {summary}\n\nSee your plan: {link}"
        )
    else:
        raise AppError("INVALID_STATE", "This draft does not match the plan", 409)
    db.add(
        ClientMessage(
            merchant_id=merchant.id,
            customer_id=customer.id,
            kind=payload.kind,
            ref_id=plan.id,
            opened_at=now,
        )
    )
    await db.commit()
    return {
        "kind": payload.kind,
        "text": text,
        "whatsapp_url": wa_link(customer.phone_number, text),
        "task_id": None,
    }
