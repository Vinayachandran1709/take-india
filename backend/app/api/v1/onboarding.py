"""Four screens including credentials; progress is server-side and resumable."""

import hashlib
import json
from datetime import time, timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import (
    CurrentClock,
    CurrentMerchant,
    DatabaseSession,
    require_billing_access,
)
from app.api.v1.services import (
    apply_merchant_policy,
    lock_merchant_policy,
    service_out,
    validate_staff_ids,
)
from app.core.config import DEFAULT_BILLING_TRIAL_DAYS
from app.core.exceptions import AppError
from app.core.verticals import VERTICAL_TYPES
from app.models import (
    BatchSchedule,
    OperatingHour,
    PlanOffer,
    PlanOfferService,
    Service,
    ServiceStaff,
    StaffMember,
)
from app.schemas.api import BatchScheduleOut, MerchantOut, OperatingHourOut
from app.schemas.billing import BillingSummary
from app.schemas.onboarding import BusinessIdentity, FinishPolicy, FirstService
from app.services.billing_service import billing_summary
from app.services.store_slugs import prepare_slug_change
from app.services.upi import ensure_advance_ready

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


async def state_for(merchant, db, now):
    # SQL-expression updated_at is expired by writes even with expire_on_commit=False.
    # Load it in the async context before Pydantic reads ORM attributes synchronously.
    await db.refresh(merchant)
    first = None
    schedules = []
    if merchant.onboarding_first_service_id is not None:
        service = await db.scalar(
            select(Service).where(
                Service.id == merchant.onboarding_first_service_id,
                Service.merchant_id == merchant.id,
            )
        )
        if service is not None:
            first = await service_out(service, db)
            schedules = [
                BatchScheduleOut.model_validate(item)
                for item in await db.scalars(
                    select(BatchSchedule).where(
                        BatchSchedule.service_id == service.id,
                        BatchSchedule.merchant_id == merchant.id,
                    )
                )
            ]
    hours = [
        OperatingHourOut.model_validate(item)
        for item in await db.scalars(
            select(OperatingHour)
            .where(OperatingHour.merchant_id == merchant.id)
            .order_by(OperatingHour.day_of_week)
        )
    ]
    profile = MerchantOut.model_validate(merchant).model_copy(
        update={"billing": BillingSummary.model_validate(billing_summary(merchant, now))}
    )
    return {"merchant": profile, "first_service": first, "classes": schedules, "hours": hours}


@router.get("")
async def get_onboarding(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    return await state_for(merchant, db, clock())


@router.post("/identity", dependencies=[Depends(require_billing_access)])
async def save_identity(
    payload: BusinessIdentity,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    merchant = await lock_merchant_policy(merchant, db)
    if merchant.onboarding_status == "complete":
        raise AppError("SLUG_LOCKED", "Your published link is locked. Use Business settings.", 409)
    await prepare_slug_change(db, merchant, payload.slug)
    for key, value in payload.model_dump().items():
        setattr(merchant, key, value)
    merchant.business_type = VERTICAL_TYPES[payload.business_vertical]
    merchant.onboarding_status = "policy" if merchant.onboarding_first_service_id else "service"
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError("RESOURCE_CONFLICT", "That link name is unavailable", 409) from exc
    return await state_for(merchant, db, clock())


@router.post("/first-service", dependencies=[Depends(require_billing_access)])
async def save_first_service(
    payload: FirstService,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    merchant = await lock_merchant_policy(merchant, db)
    excluded = {"monthly_fee"} if payload.monthly_fee is None else set()
    snapshot = payload.model_dump(mode="json", exclude=excluded)
    fingerprint = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if merchant.onboarding_first_service_id is not None:
        if merchant.onboarding_service_hash == fingerprint:
            return await state_for(merchant, db, clock())
        raise AppError(
            "SERVICE_EXISTS",
            "Your first service is saved. Finish setup, then edit it.",
            409,
        )
    if merchant.onboarding_status != "service":
        raise AppError("INVALID_STEP", "Complete the business details first", 409)
    if payload.upi_id is not None or payload.upi_payee_name is not None:
        if not payload.upi_id or not payload.upi_payee_name:
            raise AppError("UPI_REQUIRED", "Enter both UPI details.", 400)
        merchant.upi_id = payload.upi_id
        merchant.upi_payee_name = payload.upi_payee_name.strip()
    ensure_advance_ready(merchant, payload.service.advance_token_amount)
    staff_ids = list(payload.service.staff_member_ids)
    if payload.owner_provides_services:
        owner = StaffMember(merchant_id=merchant.id, name=merchant.owner_name, is_active=True)
        db.add(owner)
        await db.flush()
        merchant.owner_staff_id = owner.id
        if payload.service.booking_mode == "APPOINTMENT":
            staff_ids.append(owner.id)
    await validate_staff_ids(staff_ids, merchant.id, db)
    values = payload.service.model_dump(exclude={"staff_member_ids"})
    apply_merchant_policy(merchant, values)
    service = Service(merchant_id=merchant.id, **values)
    db.add(service)
    await db.flush()
    db.add_all(
        [
            ServiceStaff(merchant_id=merchant.id, service_id=service.id, staff_member_id=item)
            for item in staff_ids
        ]
    )
    teacher_id = getattr(merchant, "owner_staff_id", None)
    if payload.teacher_name:
        teacher = StaffMember(merchant_id=merchant.id, name=payload.teacher_name, is_active=True)
        db.add(teacher)
        await db.flush()
        teacher_id = teacher.id
    for item in payload.classes:
        chosen_teacher = teacher_id or item.staff_member_id
        await validate_staff_ids([chosen_teacher] if chosen_teacher else [], merchant.id, db)
        db.add(
            BatchSchedule(
                merchant_id=merchant.id,
                service_id=service.id,
                **{**item.model_dump(), "staff_member_id": chosen_teacher},
            )
        )
    existing_hours = {
        item.day_of_week: item
        for item in await db.scalars(
            select(OperatingHour).where(OperatingHour.merchant_id == merchant.id)
        )
    }
    if payload.hours is not None:
        for value in payload.hours.days:
            item = existing_hours.get(value.day_of_week)
            if item is None:
                item = OperatingHour(merchant_id=merchant.id, day_of_week=value.day_of_week)
                db.add(item)
            existing_hours[value.day_of_week] = item
            item.is_closed, item.open_time, item.close_time = (
                value.is_closed,
                value.open_time,
                value.close_time,
            )
    elif not existing_hours:
        for day in range(7):
            existing_hours[day] = OperatingHour(
                merchant_id=merchant.id,
                day_of_week=day,
                is_closed=False,
                open_time=time(10),
                close_time=time(20),
            )
        db.add_all(list(existing_hours.values()))
    for session in payload.classes:
        day = existing_hours.get(session.day_of_week)
        if day:
            day.is_closed = False
            day.open_time = min(day.open_time or session.start_time, session.start_time)
            day.close_time = max(day.close_time or session.end_time, session.end_time)
    if payload.monthly_fee is not None:
        offer = PlanOffer(merchant_id=merchant.id, name=service.title[:112] + " monthly",
                          kind="MONTHLY", price=payload.monthly_fee, months=1)
        db.add(offer)
        await db.flush()
        db.add(PlanOfferService(
            merchant_id=merchant.id, plan_offer_id=offer.id, service_id=service.id,
        ))
    # Choosing pay at the visit on the first-service screen confirms the payment step.
    if merchant.upi_id is None and not payload.service.advance_token_amount:
        merchant.setup_marks = {**(merchant.setup_marks or {}), "no_advance": clock().isoformat()}
    merchant.onboarding_first_service_id = service.id
    merchant.onboarding_service_hash = fingerprint
    merchant.onboarding_status = "policy"
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            "RESOURCE_CONFLICT",
            "The service setup conflicts with existing data",
            409,
        ) from exc
    return await state_for(merchant, db, clock())


@router.post("/finish", dependencies=[Depends(require_billing_access)])
async def finish_onboarding(
    payload: FinishPolicy,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    merchant = await lock_merchant_policy(merchant, db)
    if merchant.onboarding_status == "complete":
        return await state_for(merchant, db, clock())
    if merchant.onboarding_status != "policy" or merchant.onboarding_first_service_id is None:
        raise AppError("INVALID_STEP", "Save the first service before finishing", 409)
    merchant.change_cutoff_hours = payload.change_cutoff_hours
    merchant.customer_cancellations_allowed = payload.customer_cancellations_allowed
    merchant.show_staff_to_customers = payload.show_staff_to_customers
    await db.execute(
        update(Service)
        .where(Service.merchant_id == merchant.id)
        .values(
            allow_cancellations=True,
            cancel_cutoff_hours=payload.change_cutoff_hours,
            reschedule_cutoff_hours=payload.change_cutoff_hours,
        )
    )
    if merchant.trial_ends_at is None:
        merchant.trial_started_at = clock()
        merchant.trial_ends_at = merchant.trial_started_at + timedelta(
            days=DEFAULT_BILLING_TRIAL_DAYS
        )
    merchant.onboarding_status = "complete"
    await db.commit()
    return await state_for(merchant, db, clock())
