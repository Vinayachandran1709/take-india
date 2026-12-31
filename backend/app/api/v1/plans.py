"""Owner plan offers and decisions, scoped to the current business."""

from datetime import timedelta
from typing import Annotated
from uuid import UUID, uuid5

from fastapi import APIRouter, Query, Response
from sqlalchemy import delete, func, or_, select, update

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    BatchSchedule,
    Booking,
    ClientPlan,
    ClientPlanService,
    Customer,
    Merchant,
    MoneyEntry,
    Person,
    PlanBatch,
    PlanDue,
    PlanOffer,
    PlanOfferService,
    PlanUse,
    Service,
    StaffMember,
)
from app.schemas.plans import (
    PlanAssignment,
    PlanDecision,
    PlanEnd,
    PlanOfferCreate,
    PlanOfferInput,
    PlanReceipt,
    SessionAdjustment,
)
from app.services.change_policy import cancel_booking
from app.services.consents import message_permission
from app.services.customer_messages import add_message_task
from app.services.customer_sends import queue_plan_message
from app.services.next_visits import next_visit_cancelled
from app.services.plans import (
    activate_without_payment,
    add_batches,
    check_request_seats,
    covers_till,
    create_plan_link,
    lock_request_batches,
    open_due,
    plan_capacity,
    receive_plan_money,
    snapshot_plan,
)
from app.services.quick_add import business_date

router = APIRouter(prefix="/merchants/me", tags=["owner plans"])


async def tenant_lock(db, merchant):
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())


async def owned_plan(db, merchant, plan_id):
    await tenant_lock(db, merchant)
    item = await db.scalar(
        select(ClientPlan)
        .where(
            ClientPlan.merchant_id == merchant.id,
            ClientPlan.id == plan_id,
        )
        .with_for_update()
    )
    if item is None:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    return item


def payment_waiting():
    return AppError("PAYMENT_WAITING", "Check the payment first.", 409)


async def offer_details(db, owner_id, *, public=False):
    query = select(PlanOffer).where(PlanOffer.merchant_id == owner_id)
    if public:
        query = query.where(PlanOffer.show_on_store.is_(True), PlanOffer.is_active.is_(True))
    offers = list(await db.scalars(query.order_by(PlanOffer.sort_order, PlanOffer.id)))
    linked = (
        await db.execute(
            select(
                PlanOfferService.plan_offer_id,
                Service.id,
                Service.title,
            )
            .join(
                Service,
                (Service.id == PlanOfferService.service_id)
                & (Service.merchant_id == PlanOfferService.merchant_id),
            )
            .where(
                PlanOfferService.merchant_id == owner_id,
                *([Service.is_active.is_(True)] if public else []),
            )
            .order_by(Service.title, Service.id)
        )
    ).all()
    return [
        {
            **{
                name: getattr(offer, name)
                for name in (
                    "id",
                    "name",
                    "kind",
                    "months",
                    "sessions",
                    "valid_days",
                    "show_on_store",
                    "is_active",
                    "no_show_counts",
                )
            },
            "price": str(offer.price),
            "services": [
                {"id": item, "title": title} for key, item, title in linked if key == offer.id
            ],
        }
        for offer in offers
    ]


@router.get("/plan-offers")
async def list_offers(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await offer_details(db, merchant.id)


async def save_offer(db, merchant, payload, *, offer_id=None, request_id=None):
    await tenant_lock(db, merchant)
    new_id = uuid5(merchant.id, str(request_id)) if request_id else None
    if new_id is not None:
        prior = await db.scalar(select(PlanOffer.id).where(
            PlanOffer.merchant_id == merchant.id, PlanOffer.id == new_id,
        ))
        if prior is not None:
            return {"id": prior}
    services = list(
        await db.scalars(
            select(Service.id).where(
                Service.merchant_id == merchant.id,
                Service.id.in_(payload.service_ids),
                Service.is_active.is_(True),
            )
        )
    )
    if len(services) != len(payload.service_ids):
        raise AppError("INVALID_SERVICE", "Choose active services from this business", 400)
    values = payload.model_dump(exclude={"service_ids", "request_id"})
    if offer_id:
        offer = await db.scalar(
            select(PlanOffer).where(
                PlanOffer.merchant_id == merchant.id,
                PlanOffer.id == offer_id,
            )
        )
        if offer is None:
            raise AppError("NOT_FOUND", "Plan offer not found", 404)
        for field, value in values.items():
            setattr(offer, field, value)
        await db.execute(
            delete(PlanOfferService).where(
                PlanOfferService.merchant_id == merchant.id,
                PlanOfferService.plan_offer_id == offer.id,
            )
        )
    else:
        order = await db.scalar(
            select(func.max(PlanOffer.sort_order)).where(
                PlanOffer.merchant_id == merchant.id,
            )
        )
        if new_id is not None:
            values["id"] = new_id
        offer = PlanOffer(merchant_id=merchant.id, sort_order=(order or 0) + 1, **values)
        db.add(offer)
        await db.flush()
    db.add_all(
        PlanOfferService(
            merchant_id=merchant.id,
            plan_offer_id=offer.id,
            service_id=service_id,
        )
        for service_id in services
    )
    await db.commit()
    return {"id": offer.id}


@router.post("/plan-offers", status_code=201)
async def create_offer(
    payload: PlanOfferCreate, merchant: CurrentMerchant, db: DatabaseSession
):
    return await save_offer(db, merchant, payload, request_id=payload.request_id)


@router.put("/plan-offers/{offer_id}")
async def change_offer(
    offer_id: UUID,
    payload: PlanOfferInput,
    merchant: CurrentMerchant,
    db: DatabaseSession,
):
    return await save_offer(db, merchant, payload, offer_id=offer_id)


@router.post("/plans", status_code=201)
async def assign_plan(
    payload: PlanAssignment,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    await tenant_lock(db, merchant)
    previous = await db.scalar(
        select(ClientPlan.id).where(
            ClientPlan.merchant_id == merchant.id,
            ClientPlan.request_id == payload.request_id,
        )
    )
    if previous:
        return {"id": previous}
    offer = await db.scalar(
        select(PlanOffer).where(
            PlanOffer.merchant_id == merchant.id,
            PlanOffer.id == payload.offer_id,
            PlanOffer.is_active.is_(True),
        )
    )
    person = await db.scalar(
        select(Person).where(
            Person.merchant_id == merchant.id,
            Person.id == payload.person_id,
            Person.is_active.is_(True),
        )
    )
    if offer is None or person is None:
        raise AppError("NOT_FOUND", "Choose a person and an active plan offer", 404)
    plan, services = await snapshot_plan(
        db,
        offer,
        person,
        payload.starts_on,
        "OWNER",
        request_id=payload.request_id,
    )
    await add_batches(
        db, merchant, plan, services, payload.batch_ids, payload.starts_on, clock(),
        over_capacity=payload.over_capacity,
    )
    if payload.payment:
        await receive_plan_money(db, plan, merchant, payload.payment, clock())
    else:
        activate_without_payment(plan)
    await queue_plan_message(db, plan, "CONFIRMED", "start", clock())
    await db.commit()
    return {"id": plan.id}


async def plan_view(db, merchant, plan, now):
    remaining, free = await plan_capacity(db, plan, merchant, now)
    services = (
        await db.execute(
            select(Service.id, Service.title)
            .join(
                ClientPlanService,
                (ClientPlanService.service_id == Service.id)
                & (ClientPlanService.merchant_id == Service.merchant_id),
            )
            .where(
                ClientPlanService.client_plan_id == plan.id,
                ClientPlanService.merchant_id == merchant.id,
                Service.is_active.is_(True),
            )
            .order_by(Service.title)
        )
    ).all()
    person = await db.scalar(select(Person).where(
        Person.id == plan.person_id, Person.merchant_id == merchant.id,
        Person.customer_id == plan.customer_id,
    ))
    due = await db.scalar(
        select(PlanDue)
        .where(
            PlanDue.merchant_id == merchant.id,
            PlanDue.client_plan_id == plan.id,
            open_due(now),
        )
        .order_by(PlanDue.created_at.desc())
        .limit(1)
    )
    return {
        "id": plan.id,
        "person": person.name,
        "client_id": plan.customer_id,
        "name": plan.name,
        "kind": plan.kind,
        "status": plan.status,
        "price": str(plan.price),
        "paid_till": plan.paid_till,
        "starts_on": plan.starts_on,
        "ends_on": plan.ends_on,
        "sessions_left": remaining,
        "free_to_book": free,
        "covers_till": covers_till(plan),
        "services": [{"id": service_id, "title": title} for service_id, title in services],
        "due": {
            "id": due.id,
            "amount": str(due.amount),
            "status": due.status,
            "reference": due.reference,
        }
        if due
        else None,
    }


def matching_plans(merchant, text):
    clients = select(Customer.id).where(
        Customer.merchant_id == merchant.id,
        or_(
            Customer.full_name.icontains(text, autoescape=True),
            Customer.phone_number.contains(text, autoescape=True),
        ),
    )
    return or_(
        Person.name.icontains(text, autoescape=True),
        ClientPlan.name.icontains(text, autoescape=True),
        ClientPlan.customer_id.in_(clients),
    )


@router.get("/plans")
async def list_plans(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    customer_id: UUID | None = None,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    search: Annotated[str, Query(max_length=160)] = "",
):
    """Newest first, 50 at a time. A full page means there may be more."""
    response.headers["Cache-Control"] = "no-store"
    rows = (
        await db.execute(
            select(ClientPlan, Person.name)
            .join(
                Person,
                (Person.id == ClientPlan.person_id)
                & (Person.merchant_id == ClientPlan.merchant_id),
            )
            .where(
                ClientPlan.merchant_id == merchant.id,
                *([ClientPlan.customer_id == customer_id] if customer_id else []),
                *([matching_plans(merchant, text)] if (text := search.strip()) else []),
            )
            .order_by(ClientPlan.created_at.desc(), ClientPlan.id)
            .offset(offset)
            .limit(50)
        )
    ).all()
    return [
        {
            "id": plan.id,
            "person": person,
            "name": plan.name,
            "status": plan.status,
            "paid_till": plan.paid_till,
            "price": str(plan.price),
        }
        for plan, person in rows
    ]


@router.get("/plans/{plan_id}")
async def get_plan(
    plan_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    plan = await db.scalar(
        select(ClientPlan).where(
            ClientPlan.id == plan_id,
            ClientPlan.merchant_id == merchant.id,
        )
    )
    if plan is None:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    data = await plan_view(db, merchant, plan, clock())
    entries = list(
        await db.scalars(
            select(MoneyEntry)
            .where(
                MoneyEntry.merchant_id == merchant.id,
                MoneyEntry.client_plan_id == plan.id,
                MoneyEntry.voided_at.is_(None),
            )
            .order_by(MoneyEntry.created_at.desc())
            .limit(50)
        )
    )
    data["entries"] = [
        {
            "id": entry.id,
            "amount": str(entry.amount),
            "method": entry.method,
            "received_on": entry.received_on,
            "can_void": bool(entry.before)
            and clock() - entry.created_at <= timedelta(hours=24),
        }
        for entry in entries
    ]
    if plan.kind == "MONTHLY" and plan.status == "ACTIVE":
        data["batch_choices"] = await plan_batch_choices(db, merchant, plan, clock())
    data["bookings"] = [
        {
            "id": booking.id,
            "date": booking.booking_date,
            "at": booking.start_time,
            "service": booking.service_title,
        }
        for booking in await future_plan_visits(db, merchant, plan, clock())
    ]
    return data


async def plan_batch_choices(db, merchant, plan, now):
    today = business_date(merchant, now)
    current = await db.execute(
        select(PlanBatch.batch_schedule_id, PlanBatch.from_date, PlanBatch.to_date).where(
            PlanBatch.merchant_id == merchant.id,
            PlanBatch.client_plan_id == plan.id,
            or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= today),
        )
    )
    dates = {}
    for batch_id, from_date, to_date in current:
        dates.setdefault(batch_id, []).append({"from": from_date, "to": to_date})
    if not dates:
        return []

    rows = await db.execute(
        select(BatchSchedule, Service.title, StaffMember.name, Service.is_active)
        .join(Service, (Service.id == BatchSchedule.service_id)
              & (Service.merchant_id == BatchSchedule.merchant_id))
        .join(ClientPlanService, (ClientPlanService.service_id == BatchSchedule.service_id)
              & (ClientPlanService.merchant_id == BatchSchedule.merchant_id))
        .outerjoin(StaffMember, (StaffMember.id == BatchSchedule.staff_member_id)
                   & (StaffMember.merchant_id == BatchSchedule.merchant_id))
        .where(
            BatchSchedule.merchant_id == merchant.id,
            ClientPlanService.client_plan_id == plan.id,
            BatchSchedule.one_off_date.is_(None),
            or_((BatchSchedule.is_active.is_(True) & Service.is_active.is_(True)),
                BatchSchedule.id.in_(dates)),
        )
        .order_by(Service.title, BatchSchedule.day_of_week, BatchSchedule.start_time)
    )
    return [
        {"id": item.id, "service": service, "day": item.day_of_week,
         "time": item.start_time, "end_time": item.end_time, "teacher": teacher,
         "group": ":".join(map(str, (
             item.service_id, item.start_time, item.end_time, item.staff_member_id,
         ))),
         "active": item.is_active and service_active, "dates": dates.get(item.id, [])}
        for item, service, teacher, service_active in rows
    ]


async def future_plan_visits(db, merchant, plan, now, *, after=None):
    query = (
        select(Booking)
        .where(
            Booking.merchant_id == merchant.id,
            Booking.client_plan_id == plan.id,
            Booking.booking_status == "CONFIRMED",
            func.timezone(merchant.timezone, Booking.booking_date + Booking.start_time)
            >= now,
        )
        .order_by(Booking.booking_date, Booking.start_time)
    )
    if after:
        query = query.where(Booking.booking_date > after).with_for_update()
    return list(await db.scalars(query.limit(101)))


@router.post("/plans/{plan_id}/decision")
async def decide_plan(
    plan_id: UUID,
    payload: PlanDecision,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    accepts_request = payload.action in {"ACTIVATE", "RECEIVED"}
    if accepts_request:
        await tenant_lock(db, merchant)
        schedules = await lock_request_batches(db, merchant.id, plan_id)
    plan = await owned_plan(db, merchant, plan_id)
    dues = select(PlanDue).where(
        PlanDue.client_plan_id == plan.id, PlanDue.merchant_id == merchant.id,
    )
    if (accepts_request and plan.status in {"REQUESTED", "DECLINED"} and schedules
            and not payload.over_capacity):
        live_payment = dues.with_only_columns(PlanDue.id).where(open_due(clock())).limit(1)
        # An open payment holds the seats of a request, but not of a declined one.
        if plan.status == "DECLINED" or not await db.scalar(live_payment):
            await check_request_seats(db, merchant, plan, schedules, clock())
    if payload.due_id:
        if payload.action not in {"RECEIVED", "NOT_RECEIVED"}:
            raise AppError("INVALID_STATE", "Choose how to record this payment", 400)
        due = await db.scalar(dues.where(PlanDue.id == payload.due_id).with_for_update())
        if due is None:
            raise AppError("NOT_FOUND", "Payment not found", 404)
        if due.status == payload.action:
            return {"status": plan.status}
        if due.status != "CLAIMED":
            raise AppError("INVALID_STATE", "This payment is no longer waiting for a check", 409)
    else:
        due = await db.scalar(dues.where(PlanDue.status == "CLAIMED")
                              .order_by(PlanDue.created_at.desc()).limit(1).with_for_update())
    if payload.action == "DECLINE" and due:
        raise payment_waiting()
    if payload.action in {"NOT_RECEIVED", "DECLINE"}:
        # Declining leaves an unexpired payment open, so a customer who paid can still say so.
        if due:
            due.status, due.closed_at = "NOT_RECEIVED", clock()
        if plan.status == "REQUESTED":
            plan.status = "DECLINED"
        elif not due:
            raise AppError("INVALID_STATE", "There is no payment to reject", 409)
        if due:
            await queue_plan_message(db, plan, "NOT_CONFIRMED", due.id, clock())
        else:
            await queue_plan_message(db, plan, "CANCELLED", "declined", clock())
    elif payload.action == "ACTIVATE":
        if plan.status != "REQUESTED" or due:
            raise AppError("INVALID_STATE", "Record the verified decision for this plan", 409)
        activate_without_payment(plan)
        await queue_plan_message(db, plan, "CONFIRMED", "start", clock())
    elif plan.status in {"ACTIVE", "REQUESTED"} or due:
        if due:
            payment = PlanReceipt(
                amount=payload.payment.amount if payload.payment else due.amount,
                method=payload.payment.method if payload.payment else "UPI",
                request_id=due.id,
                covers_till=payload.payment.covers_till if payload.payment else None,
            )
            due.status, due.closed_at = "RECEIVED", clock()
        elif payload.payment:
            payment = payload.payment
        else:
            raise AppError("PAYMENT_REQUIRED", "Enter the amount received", 400)
        await receive_plan_money(db, plan, merchant, payment, clock())
        automatic = await queue_plan_message(
            db, plan, "CONFIRMED", payment.request_id or clock().isoformat(), clock())
    else:
        raise AppError("INVALID_STATE", "This plan cannot receive a payment", 409)
    result = {"status": plan.status}
    # Without an automatic message the owner gets the draft.
    if payload.action == "RECEIVED" and automatic is None:
        consent = await db.scalar(select(Customer.id).where(
            Customer.merchant_id == merchant.id, Customer.id == plan.customer_id,
            message_permission(),
        ))
        result["can_prepare_message"] = consent is not None
    await db.commit()
    return result


@router.post("/plans/{plan_id}/money/{entry_id}/void")
async def void_plan_payment(
    plan_id: UUID,
    entry_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    from datetime import date

    plan = await owned_plan(db, merchant, plan_id)
    rows = list(
        await db.scalars(
            select(MoneyEntry)
            .where(
                MoneyEntry.merchant_id == merchant.id,
                MoneyEntry.client_plan_id == plan.id,
                MoneyEntry.voided_at.is_(None),
                MoneyEntry.kind == "PLAN",
            )
            .order_by(MoneyEntry.created_at.desc(), MoneyEntry.id.desc())
            .limit(2)
        )
    )
    entry = rows[0] if rows and rows[0].id == entry_id else None
    if entry is None or not entry.before or clock() - entry.created_at > timedelta(hours=24):
        raise AppError(
            "INVALID_STATE", "Only the latest payment can be corrected within 24 hours", 409
        )
    if plan.kind == "SESSIONS":
        _, free = await plan_capacity(db, plan, merchant, clock())
        if entry.before["sessions_total"] < plan.sessions_total - free:
            raise AppError("INVALID_STATE", "Some of these sessions are already used.", 409)
    entry.voided_at = clock()
    plan.paid_till = (
        date.fromisoformat(entry.before["paid_till"]) if entry.before["paid_till"] else None
    )
    plan.sessions_total = entry.before["sessions_total"]
    if plan.status not in {"ENDED", "DECLINED"}:
        # A closed plan keeps its status and last day: only the payment was a mistake.
        plan.ends_on = (
            date.fromisoformat(entry.before["ends_on"]) if entry.before["ends_on"] else None
        )
        plan.status = entry.before["status"]
    await db.commit()
    return {"status": plan.status}


@router.post("/plans/{plan_id}/sessions")
async def change_sessions(
    plan_id: UUID,
    payload: SessionAdjustment,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    plan = await owned_plan(db, merchant, plan_id)
    adjustment_id = uuid5(plan.id, f"session-adjustment:{payload.request_id}")
    prior = await db.scalar(select(PlanUse.id).where(
        PlanUse.merchant_id == merchant.id, PlanUse.client_plan_id == plan.id,
        PlanUse.id == adjustment_id,
    ))
    left, free = await plan_capacity(db, plan, merchant, clock())
    if prior is not None:
        return {"sessions_left": left}
    if plan.status != "ACTIVE" or left is None or (payload.change < 0 and (free or 0) <= 0):
        raise AppError(
            "INVALID_STATE", "This change would take an already booked session", 409
        )
    db.add(
        PlanUse(
            id=adjustment_id,
            merchant_id=merchant.id,
            client_plan_id=plan.id,
            sessions=-payload.change,
            used_on=business_date(merchant, clock()),
            note=payload.reason,
        )
    )
    await db.commit()
    return {"sessions_left": left + payload.change}


@router.post("/plans/{plan_id}/end")
async def end_plan(
    plan_id: UUID,
    payload: PlanEnd,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    plan = await owned_plan(db, merchant, plan_id)
    if plan.status == "ENDED":
        return {"status": plan.status}
    now = clock()
    if plan.status != "ACTIVE" or payload.last_day < business_date(merchant, now):
        raise AppError(
            "INVALID_DATE", "Choose today or a later last day for an active plan", 400
        )
    if await db.scalar(select(PlanDue.id).where(
        PlanDue.merchant_id == merchant.id, PlanDue.client_plan_id == plan.id,
        PlanDue.status == "CLAIMED",
    ).limit(1)):
        raise payment_waiting()
    affected = await future_plan_visits(db, merchant, plan, now, after=payload.last_day)
    ids = {item.id for item in affected}
    keep, cancel = set(payload.keep), set(payload.cancel)
    if keep & cancel or keep | cancel != ids:
        raise AppError("BOOKINGS_CHANGED", "Choose keep or cancel for every later visit", 409)
    told = 0
    for booking in affected:
        if booking.id in cancel:
            cancel_booking(booking, now=now)
            await next_visit_cancelled(db, booking, merchant, now)
            # One automatic message for all of them, and a draft for each as before.
            await add_message_task(
                db, booking, "CANCELLED_BY_BUSINESS", now, visits=0 if told else len(cancel))
            told += 1
    await db.execute(
        update(PlanBatch)
        .where(
            PlanBatch.merchant_id == merchant.id,
            PlanBatch.client_plan_id == plan.id,
            PlanBatch.from_date <= payload.last_day,
            (PlanBatch.to_date.is_(None) | (PlanBatch.to_date > payload.last_day)),
        )
        .values(to_date=payload.last_day)
    )
    await db.execute(
        delete(PlanBatch).where(
            PlanBatch.merchant_id == merchant.id,
            PlanBatch.client_plan_id == plan.id,
            PlanBatch.from_date > payload.last_day,
        )
    )
    plan.ends_on, plan.ended_at, plan.status = payload.last_day, now, "ENDED"
    await db.commit()
    return {"status": plan.status}


@router.post("/plans/{plan_id}/link")
async def plan_link(
    plan_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    clock: CurrentClock,
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    plan = await owned_plan(db, merchant, plan_id)
    if plan.status == "DECLINED" or (
        plan.ended_at and clock() > plan.ended_at + timedelta(days=60)
    ):
        raise AppError("INVALID_STATE", "This plan link is no longer available", 409)
    token = create_plan_link(db, plan)
    await db.commit()
    return {"url": f"{get_settings().public_storefront_url.rstrip('/')}/plan/{token}"}
