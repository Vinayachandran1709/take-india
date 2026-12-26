from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import (
    CurrentClock,
    CurrentMerchant,
    DatabaseSession,
    require_billing_access,
)
from app.core.exceptions import AppError
from app.core.slugs import is_reserved_slug
from app.core.verticals import VERTICAL_TYPES
from app.models import Booking, Merchant, Service
from app.schemas.api import MerchantOut, MerchantUpdate
from app.schemas.billing import BillingSummary
from app.services.billing_service import billing_summary
from app.services.customer_messages import supersede_message_tasks
from app.services.media import delete_objects, detach_replaced_profile_media
from app.services.payment_policy import effective_advance_rule
from app.services.upi import validate_upi_id

router = APIRouter(prefix="/merchant", tags=["merchant"])


@router.post("/bookings/{booking_id}/whatsapp/stop")
async def stop_booking_whatsapp(
    booking_id: UUID, merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock
):
    # Consent withdrawal remains available without a paid subscription.
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    booking = await db.scalar(
        select(Booking)
        .where(
            Booking.id == booking_id,
            Booking.merchant_id == merchant.id,
        )
        .with_for_update()
    )
    if booking is None:
        raise AppError("NOT_FOUND", "Booking not found", 404)
    booking.whatsapp_consent_at = None
    await supersede_message_tasks(db, booking, clock())
    await db.commit()
    return {"whatsapp_updates_enabled": False}


@router.get("/me", response_model=MerchantOut)
async def get_merchant(merchant: CurrentMerchant, clock: CurrentClock) -> MerchantOut:
    return MerchantOut.model_validate(merchant).model_copy(
        update={"billing": BillingSummary.model_validate(billing_summary(merchant, clock()))}
    )


@router.patch("/me", response_model=MerchantOut, dependencies=[Depends(require_billing_access)])
async def update_merchant(
    payload: MerchantUpdate, merchant: CurrentMerchant, db: DatabaseSession
) -> Merchant:
    values = payload.model_dump(exclude_unset=True)
    upi_changed = {"upi_id", "upi_payee_name"} & payload.model_fields_set
    if upi_changed or {
        "change_cutoff_hours",
        "customer_cancellations_allowed",
        "show_staff_to_customers",
        "logo_url", "cover_image_url",
        "upi_button_enabled",
        "slug",
        "retain_advance",
        "advance_rule",
        "advance_refund_hours",
        "slot_interval_minutes", "min_notice_minutes", "buffer_minutes", "booking_window_days",
    } & payload.model_fields_set:
        from app.api.v1.services import lock_merchant_policy

        merchant = await lock_merchant_policy(merchant, db)
    if values.get("upi_button_enabled"):
        try:
            valid_vpa = validate_upi_id(values.get("upi_id", merchant.upi_id))
        except ValueError:
            valid_vpa = None
        if not valid_vpa:
            raise AppError("UPI_REQUIRED", "Save a valid UPI ID first.", 400)
    if upi_changed:
        if (
            not values.get("upi_id", merchant.upi_id)
            or len((values.get("upi_payee_name", merchant.upi_payee_name) or "").strip()) < 2
        ):
            blocking = list(
                await db.scalars(
                    select(Service.title)
                    .where(
                        Service.merchant_id == merchant.id,
                        Service.is_active.is_(True),
                        Service.advance_token_amount > 0,
                    )
                    .order_by(Service.title)
                )
            )
            if blocking:
                raise AppError(
                    "UPI_REQUIRED", "Remove advances first from: " + ", ".join(blocking), 409
                )
    if payload.slug and payload.slug != merchant.slug:
        if is_reserved_slug(payload.slug):
            raise AppError("RESOURCE_CONFLICT", "That link name is unavailable.", 409)
        if await db.scalar(select(Booking.id).where(Booking.merchant_id == merchant.id).limit(1)):
            raise AppError("SLUG_LOCKED", "Your link is locked after the first booking.", 409)
    if values.get("upi_id", merchant.upi_id) != merchant.upi_id:
        values["upi_button_enabled"] = False
    if {"advance_rule", "advance_refund_hours", "retain_advance"} & values.keys():
        rule, refund_hours = effective_advance_rule(merchant)
        if {"advance_rule", "advance_refund_hours"} & values.keys():
            rule = values.get("advance_rule") or rule
            refund_hours = values.get("advance_refund_hours", refund_hours)
        else:
            rule = "KEEP" if values["retain_advance"] else "REFUND_UNTIL"
            refund_hours = 0
        if rule == "KEEP":
            refund_hours = 0
        values.update(
            advance_rule=rule, advance_refund_hours=refund_hours,
            retain_advance=rule == "KEEP" or refund_hours > 0,
        )
    photo_cleanup = await detach_replaced_profile_media(db, merchant, values)
    for field, value in values.items():
        setattr(merchant, field, value)
    if "business_vertical" in payload.model_fields_set:
        merchant.business_type = VERTICAL_TYPES[payload.business_vertical]
    if bool(merchant.upi_id) != bool(merchant.upi_payee_name):
        raise AppError("VALIDATION_ERROR", "Set both the UPI ID and payee name, or clear both", 400)
    if "change_cutoff_hours" in payload.model_fields_set:
        # Explicit owner choice activates one rule across every existing service.
        await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
        await db.execute(
            update(Service)
            .where(Service.merchant_id == merchant.id)
            .values(
                allow_cancellations=True,
                cancel_cutoff_hours=payload.change_cutoff_hours,
                reschedule_cutoff_hours=payload.change_cutoff_hours,
            )
        )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError("RESOURCE_CONFLICT", "Those profile details are unavailable.", 409) from exc
    await db.refresh(merchant)
    await run_in_threadpool(delete_objects, photo_cleanup)
    return merchant


@router.get("/me/change-policy", dependencies=[Depends(require_billing_access)])
async def change_policy(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    services = await db.scalars(
        select(Service)
        .where(Service.merchant_id == merchant.id)
        .order_by(Service.title, Service.id)
    )
    legacy = [
        {
            "service_id": str(service.id),
            "title": service.title,
            "allow_cancellations": service.allow_cancellations,
            "cancel_cutoff_hours": service.cancel_cutoff_hours,
            "reschedule_cutoff_hours": service.reschedule_cutoff_hours,
        }
        for service in services
    ]
    return {
        "change_cutoff_hours": merchant.change_cutoff_hours,
        "customer_cancellations_allowed": merchant.customer_cancellations_allowed,
        "show_staff_to_customers": merchant.show_staff_to_customers,
        "requires_owner_choice": merchant.change_cutoff_hours is None,
        "legacy_service_policies": legacy,
    }
