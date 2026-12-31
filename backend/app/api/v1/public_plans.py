"""Public requests and private token access to the business's plans."""

import hashlib
from collections.abc import Callable
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Annotated
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy import func, select

from app.api.dependencies import CurrentClock, DatabaseSession
from app.api.v1.plans import offer_details, plan_view, tenant_lock
from app.api.v1.storefront import public_merchant
from app.core.booking_limits import limit_public_booking
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.management_token import new_management_token, repeatable_management_token
from app.core.waitlist_rate_limit import client_address
from app.models import (
    BatchSchedule,
    Booking,
    ClientPlan,
    Customer,
    Merchant,
    PlanBatch,
    PlanDue,
    PlanLink,
    PlanOffer,
    PlanOfferService,
    ScheduleException,
    Service,
)
from app.schemas.api import BookingInitiateResponse
from app.schemas.manage import PaymentClaimRequest
from app.schemas.plans import PrivatePlanBooking, PublicPlanJoin
from app.schemas.quick_add import OwnerBookingRequest, OwnerPayment
from app.services.availability_service import class_capacity_calendar
from app.services.billing_service import billing_summary
from app.services.booking_rules import booking_window_end
from app.services.booking_service import (
    CONSENT_TEXT_VERSION,
    confirm_booking_without_payment,
    resolve_person,
    upsert_customer,
)
from app.services.consents import allow_offers_from_form
from app.services.customer_messages import add_message_task
from app.services.customer_sends import queue_plan_message
from app.services.demo_stores import (
    accept_demo_plan,
    demo_person,
    is_demo,
    limit_demo_visitor,
    plan_previews,
    visitor_details,
)
from app.services.owner_alerts import (
    NEW,
    deliver_owner_alert,
    queue_booking_alert,
    queue_plan_payment_alert,
    queue_plan_request_alert,
)
from app.services.plans import (
    add_batches,
    check_request_seats,
    class_attendance_history,
    create_plan_link,
    lock_request_batches,
    open_due,
    replace_expired_requests,
    snapshot_plan,
)
from app.services.quick_add import business_date
from app.services.schedule_exceptions import exceptions_for, resolve_session
from app.services.turnstile import get_turnstile_verifier
from app.services.upi import payment_instructions

router = APIRouter(tags=["store plans"])


def private_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"


def payment_info(due, merchant, now):
    if due is None or due.status != "AWAITING" or due.expires_at <= now:
        return None
    return payment_instructions(
        SimpleNamespace(
            advance_status="AWAITING",
            payment_upi_id=due.upi_id,
            payment_payee_name=due.payee_name,
            amount_to_pay=due.amount,
            booking_reference=due.reference,
        ),
        merchant,
    )


async def offer_on_store(db, slug, offer_id=None):
    merchant = await public_merchant(slug, db)
    if offer_id is None:
        return merchant, None
    offer = await db.scalar(
        select(PlanOffer).where(
            PlanOffer.merchant_id == merchant.id,
            PlanOffer.id == offer_id,
            PlanOffer.show_on_store.is_(True),
            PlanOffer.is_active.is_(True),
        )
    )
    if offer is None:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    return merchant, offer


async def open_plan_due(db, plan, merchant, now, *, request_batches=()):
    if not is_demo(merchant) and (not merchant.upi_id or not merchant.upi_payee_name):
        raise AppError("UPI_UNAVAILABLE", "Contact the business to arrange payment", 409)
    found = await db.scalar(
        select(PlanDue)
        .where(
            PlanDue.client_plan_id == plan.id,
            PlanDue.merchant_id == merchant.id,
            open_due(now),
        )
        .order_by(PlanDue.created_at.desc())
        .limit(1)
    )
    if found is not None:
        return found
    if request_batches:
        await check_request_seats(db, merchant, plan, request_batches, now, public=True)
    count = await db.scalar(
        select(func.count(PlanDue.id))
        .join(
            ClientPlan,
            (ClientPlan.merchant_id == PlanDue.merchant_id)
            & (ClientPlan.id == PlanDue.client_plan_id),
        )
        .where(
            PlanDue.merchant_id == merchant.id,
            ClientPlan.customer_id == plan.customer_id,
            open_due(now),
        )
    )
    if count >= 2 and not is_demo(merchant):
        raise AppError(
            "PLAN_PAYMENT_LIMIT",
            "Two plan payments are already open. Contact the business.",
            409,
        )
    due = PlanDue(
        merchant_id=merchant.id,
        client_plan_id=plan.id,
        amount=plan.price,
        status="AWAITING",
        reference="TP-" + uuid4().hex[:22].upper(),
        expires_at=now + timedelta(minutes=15),
        upi_id=merchant.upi_id,
        payee_name=merchant.upi_payee_name,
    )
    db.add(due)
    await db.flush()
    return due


@router.get("/storefront/{slug}/plans")
async def list_store_plans(slug: str, db: DatabaseSession, response: Response):
    private_headers(response)
    merchant, _ = await offer_on_store(db, slug)
    return await offer_details(db, merchant.id, public=True)


@router.get("/storefront/{slug}/plans/{offer_id}/classes")
async def joinable_classes(
    slug: str,
    offer_id: UUID,
    starts_on: date,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    private_headers(response)
    merchant, offer = await offer_on_store(db, slug, offer_id)
    today = business_date(merchant, clock())
    if not today <= starts_on <= today + timedelta(days=14):
        raise AppError("INVALID_DATE", "Choose a start date within the next 14 days", 400)
    return await joinable_days(db, merchant, offer, starts_on, clock())


async def joinable_days(db, merchant, offer, starts_on, now):
    if offer.kind != "MONTHLY":
        return []
    rows = (
        await db.execute(
            select(BatchSchedule, Service.title)
            .join(
                Service,
                (Service.id == BatchSchedule.service_id)
                & (Service.merchant_id == BatchSchedule.merchant_id),
            )
            .join(
                PlanOfferService,
                (PlanOfferService.service_id == Service.id)
                & (PlanOfferService.merchant_id == Service.merchant_id),
            )
            .where(
                BatchSchedule.merchant_id == merchant.id,
                BatchSchedule.is_active.is_(True),
                BatchSchedule.one_off_date.is_(None),
                Service.is_active.is_(True),
                PlanOfferService.plan_offer_id == offer.id,
            )
            .order_by(Service.title, BatchSchedule.day_of_week, BatchSchedule.start_time)
        )
    ).all()
    if not rows:
        return []
    end = booking_window_end(merchant, now)
    if starts_on > end:
        return []
    booked, enrolled = await class_capacity_calendar(
        db, merchant.id, [row.id for row, _ in rows], (starts_on, end), now,
        exclude_plan_id=None,
    )
    exceptions = list(await db.scalars(select(ScheduleException).where(
        ScheduleException.merchant_id == merchant.id,
        ScheduleException.booking_date.between(starts_on, end),
        ScheduleException.is_active.is_(True),
    )))
    result = []
    for row, label in rows:
        day = starts_on + timedelta(days=(row.day_of_week - (starts_on.weekday() + 1)) % 7)
        while day <= end:
            session = resolve_session(
                row, day, [item for item in exceptions if item.booking_date == day],
            )
            if session is not None:
                used = booked.get((row.id, day), 0) + len({
                    plan_id for begins, until, plan_id in enrolled[row.id]
                    if begins <= day and (until is None or day <= until)
                })
                result.append({
                    "id": row.id,
                    "name": label,
                    "day": day,
                    "weekday": row.day_of_week,
                    "start_time": session.start_time,
                    "group_time": row.start_time,
                    "group": ":".join(map(str, (
                        row.service_id, row.start_time, row.end_time, row.staff_member_id,
                    ))),
                    "left": max(session.max_capacity - used, 0),
                })
                break
            day += timedelta(days=7)
    return result


@router.post(
    "/storefront/{slug}/plans/{offer_id}",
    status_code=201,
    dependencies=[Depends(limit_public_booking)],
)
async def join_plan(
    slug: str,
    offer_id: UUID,
    payload: PublicPlanJoin,
    request: Request,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    verify: Annotated[Callable, Depends(get_turnstile_verifier)],
    background_tasks: BackgroundTasks,
):
    private_headers(response)
    now = clock()
    verification = await verify(payload.turnstile_token, client_address(request), now)
    request_id = UUID(hex=verification[:32]) if verification else None
    if request_id:
        key = int(verification[:16], 16) & ((1 << 63) - 1)
        await db.execute(select(func.pg_advisory_xact_lock(key)))
        used = await db.scalar(
            select(ClientPlan.id).where(ClientPlan.request_id == request_id)
        )
        booked = await db.scalar(
            select(Booking.id).where(Booking.captcha_token_hash == verification)
        )
        if used or booked:
            raise AppError(
                "VERIFICATION_REQUIRED", "Refresh the booking verification and try again", 400
            )
    merchant, offer = await offer_on_store(db, slug, offer_id)
    await limit_demo_visitor(request, merchant)
    payload = visitor_details(merchant, payload)
    await tenant_lock(db, merchant)
    if billing_summary(merchant, now)["locked"]:
        raise AppError(
            "subscription_required", "This business is not accepting bookings right now", 403
        )
    today = business_date(merchant, now)
    if not today <= payload.starts_on <= today + timedelta(days=14):
        raise AppError("INVALID_DATE", "Choose a start date within the next 14 days", 400)
    if not payload.batch_ids and merchant.business_vertical != "GYM_FITNESS":
        choices = await joinable_days(db, merchant, offer, payload.starts_on, now)
        if any(choice["left"] > 0 for choice in choices):
            raise AppError("BATCH_REQUIRED", "Choose at least one class.", 400)
    if merchant.business_vertical == "PET_GROOMING" and not payload.for_other_name:
        raise AppError("PET_NAME_REQUIRED", "Enter the pet's name", 400)
    customer = await upsert_customer(
        db, merchant.id, payload.customer_name, payload.customer_phone
    )
    person = await demo_person(db, customer) if is_demo(merchant) else await resolve_person(
        db,
        merchant.id,
        customer,
        name=payload.for_other_name or payload.customer_name,
    )
    await replace_expired_requests(db, merchant.id, person.id, offer.id, now)
    if payload.whatsapp_consent:
        customer.messages_ok_at, customer.messages_ok_version = now, CONSENT_TEXT_VERSION
    if payload.offers_consent:
        allow_offers_from_form(customer, now, CONSENT_TEXT_VERSION)
    plan, service_ids = await snapshot_plan(
        db, offer, person, payload.starts_on, "STORE", request_id
    )
    await add_batches(
        db, merchant, plan, service_ids, payload.batch_ids, payload.starts_on, now
    )
    due = await open_plan_due(db, plan, merchant, now) if (
        merchant.upi_id or is_demo(merchant)
    ) else None
    token = create_plan_link(db, plan)
    alert = await queue_plan_request_alert(db, merchant, plan.id, now)
    await queue_plan_message(db, plan, "RECEIVED", "request", now)
    await db.commit()
    if alert:
        background_tasks.add_task(deliver_owner_alert, alert)
    return {
        "token": token,
        "status": plan.status,
        "payment": payment_info(due, merchant, now),
        "expires_at": due.expires_at if due else None,
        "server_now": now,
    }


async def plan_from_token(db, token, now, *, lock=False, lock_plan=True):
    from re import fullmatch

    if not fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise AppError("NOT_FOUND", "Plan not found", 404)
    key = hashlib.sha256(token.encode("ascii")).hexdigest()
    query = (
        select(ClientPlan, Merchant)
        .join(
            PlanLink,
            (PlanLink.client_plan_id == ClientPlan.id)
            & (PlanLink.merchant_id == ClientPlan.merchant_id),
        )
        .join(
            Merchant,
            Merchant.id == ClientPlan.merchant_id,
        )
        .where(PlanLink.token_hash == key, Merchant.is_active.is_(True))
    )
    row = (await db.execute(query)).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    if lock:
        await tenant_lock(db, row[1])
        if lock_plan:
            query = query.with_for_update(of=ClientPlan)
        row = (await db.execute(query.execution_options(populate_existing=True))).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    plan, merchant = row
    closed = plan.status == "DECLINED" and not await db.scalar(select(PlanDue.id).where(
        PlanDue.merchant_id == merchant.id, PlanDue.client_plan_id == plan.id, open_due(now),
    ).limit(1))
    if closed or (
        plan.ended_at and now > plan.ended_at + timedelta(days=60)
    ):
        raise AppError("NOT_FOUND", "Plan not found", 404)
    return plan, merchant


@router.get("/plans/{token}")
async def show_private_plan(
    token: str, db: DatabaseSession, clock: CurrentClock, response: Response
):
    private_headers(response)
    now = clock()
    plan, merchant = await plan_from_token(db, token, now)
    if await accept_demo_plan(db, plan, merchant, now):
        plan, merchant = await plan_from_token(db, token, now)
    data = await plan_view(db, merchant, plan, now)
    link = f"{get_settings().public_storefront_url.rstrip('/')}/plan/{token}"
    due = data.get("due") or {}
    if is_demo(merchant):
        data["demo_previews"] = plan_previews(
            plan, merchant, link, checking=due.get("status") == "CLAIMED",
        )
    data["today"] = business_date(merchant, now)
    data.pop("client_id")
    data.pop("id")
    data["business_name"] = merchant.business_name
    data["slug"] = merchant.slug
    customer = await db.scalar(select(Customer).where(
        Customer.id == plan.customer_id, Customer.merchant_id == merchant.id,
    ))
    data["customer_name"], data["customer_phone"] = customer.full_name, customer.phone_number
    sessions = await private_class_dates(db, merchant, plan, now)
    for key, count, future in (("upcoming", 5, True), ("history", 10, False)):
        query = select(Booking).where(
            Booking.merchant_id == merchant.id,
            Booking.client_plan_id == plan.id,
            Booking.booking_status.in_(
                ("CONFIRMED",) if future else ("COMPLETED", "NO_SHOW")
            ),
        )
        if future:
            query = query.where(Booking.booking_date >= data["today"])
        found = await db.scalars(
            query.order_by(
                Booking.booking_date.asc() if future else Booking.booking_date.desc(),
                Booking.start_time,
            ).limit(count)
        )
        data[key] = [
            {
                "date": visit.booking_date,
                "start_time": visit.start_time,
                "status": visit.booking_status,
                "service": visit.service_title,
            }
            for visit in found
        ]
    marks = class_attendance_history(merchant.id).where(ClientPlan.id == plan.id).subquery()
    rows = await db.execute(
        select(marks).order_by(marks.c.date.desc(), marks.c.time.desc(), marks.c.id).limit(10)
    )
    data["history"] = sorted(
        data["history"] + [
            {"date": row.date, "start_time": row.time, "status": row.status, "service": row.title}
            for row in rows
        ],
        key=lambda row: (row["date"], row["start_time"]), reverse=True,
    )[:10]
    data["upcoming"] = sorted(
        data["upcoming"] + sessions,
        key=lambda row: (row["date"], row["start_time"]),
    )[:5]
    return data


async def private_class_dates(db, merchant, plan, now):
    today = business_date(merchant, now)
    rows = (
        await db.execute(
            select(PlanBatch, BatchSchedule, Service.title)
            .join(
                BatchSchedule,
                (BatchSchedule.id == PlanBatch.batch_schedule_id)
                & (BatchSchedule.merchant_id == PlanBatch.merchant_id),
            )
            .join(
                Service,
                (Service.id == BatchSchedule.service_id)
                & (Service.merchant_id == BatchSchedule.merchant_id),
            )
            .where(
                PlanBatch.merchant_id == merchant.id,
                PlanBatch.client_plan_id == plan.id,
                BatchSchedule.is_active.is_(True),
                PlanBatch.from_date <= today + timedelta(days=35),
                (PlanBatch.to_date.is_(None) | (PlanBatch.to_date >= today)),
            )
        )
    ).all()
    if not rows or plan.status not in {"ACTIVE", "ENDED"}:
        return []
    found = []
    for offset in range(35):
        day = today + timedelta(days=offset)
        matched = [
            (schedule, title)
            for batch, schedule, title in rows
            if batch.from_date <= day
            and (batch.to_date is None or day <= batch.to_date)
            and schedule.day_of_week == (day.weekday() + 1) % 7
        ]
        if matched:
            exceptions = await exceptions_for(db, merchant.id, day)
            for schedule, title in matched:
                session = resolve_session(schedule, day, exceptions)
                if session:
                    found.append(
                        {
                            "date": day,
                            "start_time": session.start_time,
                            "status": "CONFIRMED",
                            "service": title,
                        }
                    )
        if len(found) >= 5:
            break
    return found


@router.post("/plans/{token}/renew", dependencies=[Depends(limit_public_booking)])
async def renew_plan(
    token: str, db: DatabaseSession, clock: CurrentClock, response: Response
):
    private_headers(response)
    now = clock()
    plan, merchant = await plan_from_token(db, token, now, lock=True, lock_plan=False)
    schedules = (
        await lock_request_batches(db, merchant.id, plan.id) if plan.status == "REQUESTED" else []
    )
    plan = await db.scalar(select(ClientPlan).where(
        ClientPlan.id == plan.id, ClientPlan.merchant_id == merchant.id,
    ).with_for_update())
    if plan.status not in {"ACTIVE", "REQUESTED"}:
        raise AppError("INVALID_STATE", "This plan is no longer accepting payments", 409)
    due = await open_plan_due(db, plan, merchant, now, request_batches=schedules)
    await db.commit()
    return {
        "status": due.status,
        "payment": payment_info(due, merchant, now),
        "expires_at": due.expires_at,
        "server_now": now,
    }


@router.post("/plans/{token}/payment-claim", dependencies=[Depends(limit_public_booking)])
async def claim_plan_payment(
    token: str,
    payload: PaymentClaimRequest,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
):
    private_headers(response)
    now = clock()
    plan, merchant = await plan_from_token(db, token, now, lock=True)
    due = await db.scalar(
        select(PlanDue)
        .where(
            PlanDue.merchant_id == merchant.id,
            PlanDue.client_plan_id == plan.id,
            PlanDue.status.in_(("AWAITING", "CLAIMED")),
        )
        .order_by(PlanDue.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if due is None or (due.status == "AWAITING" and now >= due.expires_at):
        raise AppError(
            "HOLD_EXPIRED", "The hold expired. Contact the business if you paid.", 409
        )
    if due.status == "CLAIMED":
        return {"status": due.status}
    due.status, due.claimed_at = "CLAIMED", now
    due.txn_ref = None if is_demo(merchant) else payload.transaction_reference
    alert = await queue_plan_payment_alert(db, merchant, plan.id, due.id, now)
    await queue_plan_message(db, plan, "RECEIVED", due.id, now)
    await db.commit()
    if alert:
        background_tasks.add_task(deliver_owner_alert, alert)
    return {"status": due.status}


def plan_booking_token(payload):
    if payload.request_id is None:
        return new_management_token()
    return repeatable_management_token(payload.token.get_secret_value(), payload.request_id)


def repeated_plan_booking(booking, payload, link, now):
    same = (
        booking.service_id == payload.service_id
        and booking.booking_date == payload.booking_date
        and booking.batch_schedule_id == payload.batch_schedule_id
        and (payload.start_time is None or booking.start_time == payload.start_time)
    )
    if not same:
        raise AppError("REQUEST_CONFLICT", "This booking was already sent. Refresh the page.", 409)
    token, digest = link
    return BookingInitiateResponse.model_validate(booking).model_copy(update={
        "management_token": token if booking.management_token_hash == digest else None,
        "server_now": now,
    })


@router.post(
    "/plans/book",
    status_code=201,
    response_model=BookingInitiateResponse,
    dependencies=[Depends(limit_public_booking)],
)
async def book_with_plan(
    payload: PrivatePlanBooking,
    request: Request,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
):
    private_headers(response)
    # The booking service locks the schedule before the plan.
    plan, merchant = await plan_from_token(
        db, payload.token.get_secret_value(), clock(), lock=True, lock_plan=False
    )
    await limit_demo_visitor(request, merchant)
    if billing_summary(merchant, clock())["locked"]:
        raise AppError(
            "subscription_required", "This business is not accepting bookings right now", 403
        )
    plan_services = await plan_view(db, merchant, plan, clock())
    if not any(item["id"] == payload.service_id for item in plan_services["services"]):
        raise AppError("PLAN_UNAVAILABLE", "This plan cannot be used for this service", 409)
    customer = await db.scalar(select(Customer).where(
        Customer.id == plan.customer_id, Customer.merchant_id == merchant.id,
    ))
    request_id = uuid5(plan.id, str(payload.request_id)) if payload.request_id else None
    if request_id is not None:
        # The merchant row is locked, so two copies of one request arrive one after another.
        saved = await db.scalar(select(Booking).where(
            Booking.merchant_id == merchant.id, Booking.customer_request_id == request_id,
        ))
        if saved is not None:
            return repeated_plan_booking(saved, payload, plan_booking_token(payload), clock())
    booking = await confirm_booking_without_payment(
        db,
        OwnerBookingRequest(
            **payload.model_dump(exclude={"token", "request_id"}),
            customer_id=customer.id,
            customer_name=customer.full_name,
            customer_phone=customer.phone_number,
            person_id=plan.person_id,
            client_plan_id=plan.id,
            payment=OwnerPayment(mode="VISIT"),
        ),
        clock=clock,
        plan_public=True,
        demo_store=is_demo(merchant),
        public_limit=merchant.public_booking_limit,
    )
    token, booking.management_token_hash = plan_booking_token(payload)
    booking.customer_request_id = request_id
    await add_message_task(db, booking, "CONFIRMED", clock())
    alert = await queue_booking_alert(
        db, booking, NEW, f"new:{booking.id}", clock(), payment=f"Uses plan: {plan.name}",
    )
    await db.commit()
    if alert:
        background_tasks.add_task(deliver_owner_alert, alert)
    return BookingInitiateResponse.model_validate(booking).model_copy(
        update={"management_token": token, "server_now": clock()},
    )
