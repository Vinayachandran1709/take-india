"""Terms, payments and eligibility for business-owned plans."""

from calendar import monthrange
from datetime import date, timedelta
from uuid import uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, or_, select

from app.core.exceptions import AppError
from app.core.management_token import new_management_token
from app.models import (
    BatchSchedule,
    Booking,
    ClassMark,
    ClientPlan,
    ClientPlanService,
    MoneyEntry,
    PlanBatch,
    PlanDue,
    PlanLink,
    PlanOfferService,
    PlanUse,
    ScheduleException,
    Service,
)
from app.services.availability_service import class_capacity_calendar
from app.services.booking_rules import booking_window_end
from app.services.schedule_exceptions import resolve_session


def month_end(starts_on, months, paid_till=None):
    first = paid_till + timedelta(days=1) if paid_till else starts_on
    original_day = min(starts_on.day, monthrange(first.year, first.month)[1])
    anchor = starts_on.day if first.day == original_day else first.day
    year, month = divmod(first.year * 12 + first.month - 1 + months, 12)
    month += 1
    return date(year, month, min(anchor, monthrange(year, month)[1])) - timedelta(days=1)


def covers_till(plan):
    return (
        month_end(plan.starts_on, plan.months, plan.paid_till)
        if plan.kind == "MONTHLY"
        else None
    )


async def snapshot_plan(db, offer, person, starts_on, source, request_id=None):
    fields = {
        field: getattr(offer, field)
        for field in (
            "name",
            "kind",
            "price",
            "months",
            "sessions",
            "valid_days",
            "no_show_counts",
        )
    }
    plan = ClientPlan(
        merchant_id=offer.merchant_id,
        customer_id=person.customer_id,
        person_id=person.id,
        plan_offer_id=offer.id,
        starts_on=starts_on,
        source=source,
        request_id=request_id,
        status="REQUESTED" if source == "STORE" else "ACTIVE",
        **fields,
    )
    db.add(plan)
    await db.flush()
    services = list(
        await db.scalars(
            select(PlanOfferService.service_id).where(
                PlanOfferService.merchant_id == offer.merchant_id,
                PlanOfferService.plan_offer_id == offer.id,
            )
        )
    )
    db.add_all(
        ClientPlanService(
            merchant_id=plan.merchant_id,
            client_plan_id=plan.id,
            service_id=service_id,
        )
        for service_id in services
    )
    return plan, services


async def add_batches(
    db, merchant, plan, service_ids, batch_ids, start, now, *, over_capacity=False,
):
    if not batch_ids:
        return
    if len(set(batch_ids)) != len(batch_ids):
        raise AppError("INVALID_BATCH", "Choose each class only once", 400)
    if plan.kind != "MONTHLY":
        raise AppError("INVALID_BATCH", "Monthly plans reserve recurring class seats", 400)
    schedules = list(
        await db.scalars(
            select(BatchSchedule)
            .where(
                BatchSchedule.merchant_id == merchant.id,
                BatchSchedule.service_id.in_(service_ids),
                BatchSchedule.id.in_(batch_ids),
                BatchSchedule.is_active.is_(True),
                BatchSchedule.one_off_date.is_(None),
            )
            .order_by(BatchSchedule.id)
            .with_for_update()
        )
    )
    if len(schedules) != len(batch_ids):
        raise AppError("INVALID_BATCH", "Choose active classes covered by the plan", 400)
    await check_monthly_seats(
        db, merchant, plan, schedules, start, now, over_capacity=over_capacity,
    )
    for item in schedules:
        db.add(
            PlanBatch(
                merchant_id=merchant.id,
                client_plan_id=plan.id,
                batch_schedule_id=item.id,
                from_date=start,
            )
        )


async def lock_request_batches(db, merchant_id, plan_id):
    return list(await db.scalars(
        select(BatchSchedule).where(
            BatchSchedule.merchant_id == merchant_id,
            BatchSchedule.id.in_(select(PlanBatch.batch_schedule_id).where(
                PlanBatch.merchant_id == merchant_id,
                PlanBatch.client_plan_id == plan_id,
                PlanBatch.to_date.is_(None),
            )),
        ).order_by(BatchSchedule.id).with_for_update()
    ))


async def check_request_seats(db, merchant, plan, schedules, now, *, public=False):
    await check_monthly_seats(db, merchant, plan, schedules, plan.starts_on, now, public=public)


async def check_monthly_seats(
    db, merchant, plan, schedules, start, now, *, public=False, over_capacity=False,
):
    from collections import defaultdict

    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    start = max(today, start)
    end = max(booking_window_end(merchant, now), start + timedelta(days=6))
    exceptions = defaultdict(list)
    for row in await db.scalars(select(ScheduleException).where(
        ScheduleException.merchant_id == merchant.id, ScheduleException.is_active.is_(True),
        ScheduleException.booking_date.between(start, end),
    ).order_by(ScheduleException.id)):
        exceptions[row.booking_date].append(row)

    booked, enrolments = await class_capacity_calendar(
        db, merchant.id, [item.id for item in schedules], (start, end), now,
        exclude_plan_id=plan.id,
    )
    full = []
    for item in schedules:
        if not item.is_active:
            raise AppError("INVALID_BATCH", "Please choose another class.", 409)
        day = start + timedelta(days=(item.day_of_week - (start.weekday() + 1) % 7) % 7)
        found = False
        while day <= end:
            session = resolve_session(item, day, exceptions[day])
            key = (item.id, day)
            if session and (not found or key in booked):
                taken = booked.get(key, 0) + len({
                    plan_id for begins, ends, plan_id in enrolments[item.id]
                    if begins <= day and (ends is None or day <= ends)
                })
                if taken >= session.max_capacity:
                    full.append((day, taken, session.max_capacity, not found))
                found = True
            day += timedelta(days=7)
        if not found:
            raise AppError("INVALID_BATCH", "Please choose another class.", 409)
    if not full or over_capacity:
        return
    day, taken, capacity, first = min(full)
    if public:
        message = "This class is full now. Please choose another class."
    elif first:
        message = f"This class is full ({taken} of {capacity}). Add anyway?"
    else:
        label = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[day.weekday()]
        message = f"{label}, {day.day} {day:%b} is full ({taken} of {capacity}). Add anyway?"
    raise AppError("BATCH_FULL", message, 409, {"day": day, "taken": taken, "capacity": capacity})


def activate_without_payment(plan):
    plan.status = "ACTIVE"
    if plan.kind == "SESSIONS" and not plan.sessions_total:
        plan.sessions_total = plan.sessions
        plan.ends_on = plan.starts_on + timedelta(days=plan.valid_days)


async def receive_plan_money(db, plan, merchant, payment, now):
    entry_id = uuid5(merchant.id, str(payment.request_id)) if payment.request_id else None
    if entry_id is not None:
        prior = await db.scalar(select(MoneyEntry).where(
            MoneyEntry.id == entry_id, MoneyEntry.merchant_id == merchant.id,
        ))
        if prior is not None:
            if prior.client_plan_id == plan.id:
                return
            raise AppError("INVALID_PAYMENT", "This payment could not be recorded", 409)
    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    before = {
        "paid_till": plan.paid_till.isoformat() if plan.paid_till else None,
        "ends_on": plan.ends_on.isoformat() if plan.ends_on else None,
        "sessions_total": plan.sessions_total,
        "status": plan.status,
    }
    if plan.status == "ENDED":
        pass  # Money reported after the end is recorded, but the plan stays ended.
    elif plan.kind == "MONTHLY":
        proposed = payment.covers_till or covers_till(plan)
        lower = plan.paid_till + timedelta(days=1) if plan.paid_till else plan.starts_on
        if proposed < lower:
            raise AppError("INVALID_DATE", "Choose a later paid-through date", 400)
        plan.paid_till = proposed
    elif plan.sessions_total == 0:
        plan.sessions_total = plan.sessions
        plan.ends_on = plan.starts_on + timedelta(days=plan.valid_days)
    else:
        plan.sessions_total += plan.sessions
        renewed = today + timedelta(days=plan.valid_days)
        plan.ends_on = max(plan.ends_on or renewed, renewed)
    if plan.status != "ENDED":
        plan.status = "ACTIVE"
    db.add(
        MoneyEntry(
            **({"id": entry_id} if entry_id else {}),
            merchant_id=merchant.id,
            client_plan_id=plan.id,
            amount=payment.amount,
            method=payment.method,
            kind="PLAN",
            received_on=today,
            before=before,
            created_at=now,
        )
    )


async def plan_capacity(db, plan, merchant, now, *, exclude_booking_id=None):
    if plan.kind != "SESSIONS":
        return None, None
    used = await db.scalar(
        select(func.sum(PlanUse.sessions)).where(
            PlanUse.merchant_id == merchant.id,
            PlanUse.client_plan_id == plan.id,
        )
    )
    reservations = select(func.count(Booking.id)).where(
        Booking.merchant_id == merchant.id,
        Booking.client_plan_id == plan.id,
        Booking.booking_status == "CONFIRMED",
        ~select(PlanUse.id).where(
            PlanUse.merchant_id == merchant.id, PlanUse.client_plan_id == plan.id,
            PlanUse.booking_id == Booking.id,
        ).correlate(Booking).exists(),
    )
    if exclude_booking_id is not None:
        reservations = reservations.where(Booking.id != exclude_booking_id)
    reserved = await db.scalar(reservations)
    left = plan.sessions_total - int(used or 0)
    return left, left - int(reserved or 0)


async def require_plan_covers(db, plan, merchant, booking, now, *, exclude_booking_id=None):
    covered = await db.scalar(
        select(ClientPlanService.id).where(
            ClientPlanService.merchant_id == merchant.id,
            ClientPlanService.client_plan_id == plan.id,
            ClientPlanService.service_id == booking.service_id,
        )
    )
    if plan.status != "ACTIVE" or not covered or booking.booking_date < plan.starts_on:
        raise AppError("PLAN_UNAVAILABLE", "This plan cannot be used for this service", 409)
    if plan.kind == "MONTHLY":
        if booking.batch_schedule_id:
            enrolled = await db.scalar(
                select(PlanBatch.id)
                .where(
                    PlanBatch.merchant_id == merchant.id,
                    PlanBatch.client_plan_id == plan.id,
                    PlanBatch.batch_schedule_id == booking.batch_schedule_id,
                    PlanBatch.from_date <= booking.booking_date,
                    or_(
                        PlanBatch.to_date.is_(None), PlanBatch.to_date >= booking.booking_date
                    ),
                )
                .limit(1)
            )
            if enrolled is not None:
                raise AppError(
                    "ALREADY_ENROLLED", "You already have a place in this class", 409
                )
        if plan.paid_till is None or booking.booking_date > plan.paid_till:
            raise AppError("FEE_DUE", "Please pay your fee first.", 409)
    else:
        _, free = await plan_capacity(
            db, plan, merchant, now, exclude_booking_id=exclude_booking_id,
        )
        if not free or free < 1 or not plan.ends_on or booking.booking_date > plan.ends_on:
            raise AppError(
                "NO_SESSIONS", "This plan has no sessions available for that date", 409
            )


def class_attendance_history(merchant_id):
    return select(
        ClassMark.id,
        ClassMark.class_date.label("date"),
        BatchSchedule.start_time.label("time"),
        Service.title.label("title"),
        case((ClassMark.status == "PRESENT", "CAME"), else_="DID_NOT_COME").label("status"),
    ).join(ClientPlan, and_(
        ClientPlan.id == ClassMark.client_plan_id, ClientPlan.merchant_id == ClassMark.merchant_id,
    )).join(BatchSchedule, and_(
        BatchSchedule.id == ClassMark.batch_schedule_id,
        BatchSchedule.merchant_id == ClassMark.merchant_id,
    )).join(Service, and_(
        Service.id == BatchSchedule.service_id, Service.merchant_id == ClassMark.merchant_id,
    )).where(ClassMark.merchant_id == merchant_id, ClientPlan.kind == "MONTHLY")


def create_plan_link(db, plan):
    token, hashed = new_management_token()
    db.add(PlanLink(merchant_id=plan.merchant_id, client_plan_id=plan.id, token_hash=hashed))
    return token


def open_due(now):
    return or_(
        PlanDue.status == "CLAIMED",
        and_(
            PlanDue.status == "AWAITING",
            PlanDue.expires_at > now,
        ),
    )

def request_is_open(now):
    dues = select(PlanDue.id).where(
        PlanDue.merchant_id == ClientPlan.merchant_id,
        PlanDue.client_plan_id == ClientPlan.id,
    ).correlate(ClientPlan)
    return or_(~dues.exists(), dues.where(open_due(now)).exists())


async def replace_expired_requests(db, merchant_id, person_id, offer_id, now):
    from sqlalchemy import update

    requests = (
        ClientPlan.merchant_id == merchant_id,
        ClientPlan.person_id == person_id,
        ClientPlan.plan_offer_id == offer_id,
        ClientPlan.status == "REQUESTED",
    )
    if await db.scalar(select(ClientPlan.id).where(*requests, request_is_open(now)).limit(1)):
        raise AppError("PLAN_REQUEST_EXISTS", "This person already has an open request", 409)
    replaced = select(ClientPlan.id).where(*requests)
    await db.execute(update(PlanDue).where(
        PlanDue.merchant_id == merchant_id,
        PlanDue.client_plan_id.in_(replaced),
        PlanDue.status == "AWAITING",
    ).values(status="EXPIRED", closed_at=now))
    await db.execute(update(ClientPlan).where(*requests).values(status="DECLINED"))
