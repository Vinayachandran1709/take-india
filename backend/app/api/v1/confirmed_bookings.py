"""V1 booking submission without the payment checkout flow."""

import logging
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    CurrentClock,
    CurrentMerchant,
    DatabaseSession,
    require_billing_access,
)
from app.core.booking_limits import limit_public_booking
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.management_token import new_management_token
from app.models import Booking, Customer, Merchant, Service
from app.schemas.api import BookingInitiateRequest, BookingInitiateResponse
from app.services.billing_service import billing_summary
from app.services.booking_service import confirm_booking_without_payment
from app.services.turnstile import verify_public_booking
from app.services.upi import payment_instructions
from app.services.whatsapp_service import dispatch_booking_message

router = APIRouter(prefix="/bookings", tags=["bookings"])
logger = logging.getLogger(__name__)


@router.post(
    "/manual",
    response_model=BookingInitiateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_owner_booking(
    payload: BookingInitiateRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
) -> BookingInitiateResponse:
    """An authenticated owner can override the public per-phone limit."""
    response.headers["Cache-Control"] = "no-store"
    await require_billing_access(merchant, clock)
    service_id = await db.scalar(
        select(Service.id).where(
            Service.id == payload.service_id,
            Service.merchant_id == merchant.id,
            Service.is_active.is_(True),
        )
    )
    if service_id is None:
        raise AppError("NOT_FOUND", "Service not found", 404)
    booking = await confirm_booking_without_payment(db, payload, clock=clock, owner_override=True)
    token, booking.management_token_hash = new_management_token()
    await db.commit()
    await enqueue_confirmation(db, booking, token, background_tasks, owner_alert=False)
    return BookingInitiateResponse.model_validate(booking).model_copy(
        update={
            "management_token": None,
            "owner_booking_id": getattr(booking, "id", None),
            "payment": payment_instructions(booking),
            "server_now": clock(),
        }
    )


async def require_booking_access(db: AsyncSession, service_id: UUID, now: datetime) -> None:
    merchant = await db.scalar(
        select(Merchant)
        .join(Service, Service.merchant_id == Merchant.id)
        .where(Service.id == service_id)
    )
    if merchant is not None and billing_summary(merchant, now)["locked"]:
        raise AppError(
            "subscription_required", "This business is not accepting bookings right now", 403
        )


async def get_notification_details(
    db: AsyncSession, service_id: UUID, merchant_id: UUID, customer_id: UUID
) -> tuple[str, str, str, str, str, str] | None:
    """Fetch the service, merchant, and customer from the same tenant."""
    result = await db.execute(
        select(
            Service.title,
            Merchant.business_name,
            Customer.phone_number,
            Customer.full_name,
            func.coalesce(Merchant.owner_alert_phone, Merchant.phone_number),
            Merchant.email,
        )
        .select_from(Service)
        .join(Merchant, Merchant.id == Service.merchant_id)
        .join(
            Customer,
            and_(Customer.id == customer_id, Customer.merchant_id == Merchant.id),
        )
        .where(Service.id == service_id, Service.merchant_id == merchant_id)
    )
    row = result.one_or_none()
    return tuple(row) if row is not None else None


@router.post(
    "/initiate",
    dependencies=[Depends(limit_public_booking)],
    response_model=BookingInitiateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_confirmed_booking(
    payload: BookingInitiateRequest,
    verification: Annotated[str | None, Depends(verify_public_booking)],
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
) -> BookingInitiateResponse:
    response.headers["Cache-Control"] = "no-store"
    async with db.begin():
        if verification is not None:
            # Siteverify reuse detection is eventually consistent. Serialize the
            # hash across all tenants, then persist it in the booking transaction.
            lock_key = int(verification[:16], 16) & ((1 << 63) - 1)
            await db.execute(select(func.pg_advisory_xact_lock(lock_key)))
            redeemed = await db.scalar(
                select(Booking.id).where(Booking.captcha_token_hash == verification)
            )
            if redeemed:
                raise AppError(
                    "VERIFICATION_REQUIRED",
                    "Refresh the booking verification and try again",
                    400,
                )
        await require_booking_access(db, payload.service_id, clock())
        booking = await confirm_booking_without_payment(db, payload, clock=clock)
        booking.captcha_token_hash = verification
        token, booking.management_token_hash = new_management_token()
    booking_response = BookingInitiateResponse.model_validate(booking).model_copy(
        update={
            "management_token": token,
            "payment": payment_instructions(booking),
            "server_now": clock(),
        }
    )
    await enqueue_confirmation(db, booking, token, background_tasks)
    return booking_response


async def enqueue_confirmation(db, booking, token, background_tasks, *, owner_alert=True):
    reviewing = booking.booking_status == "PAYMENT_UNDER_REVIEW"
    if not reviewing and booking.booking_status != "CONFIRMED":
        return
    try:
        details = await get_notification_details(
            db, booking.service_id, booking.merchant_id, booking.customer_id
        )
    except SQLAlchemyError:
        logger.warning("WhatsApp confirmation details unavailable after booking commit")
        details = None

    if details is not None:
        service_title, business_name, phone_number, customer_name, owner_phone, owner_email = (
            details
        )
        customer_name = getattr(booking, "customer_display_name", None) or customer_name
        service_title = getattr(booking, "service_title", None) or service_title
        datetime_str = datetime.combine(booking.booking_date, booking.start_time).strftime(
            "%d %b %Y, %I:%M %p"
        )
        settings = get_settings()
        manage_url = f"{settings.public_storefront_url.rstrip('/')}/manage/{token}"
        if not reviewing and booking.whatsapp_consent_at is not None and token is not None:
            background_tasks.add_task(
                dispatch_booking_message,
                booking.merchant_id,
                booking.id,
                phone_number,
                settings.whatsapp_booking_confirmation_template,
                (service_title, business_name, datetime_str, manage_url),
            )
        if owner_alert:
            payment_label = (
                "Verify UPI receipt (unverified claim)"
                if getattr(booking, "advance_status", "") == "CLAIMED"
                else "Pay at venue"
            )
            background_tasks.add_task(
                dispatch_booking_message,
                booking.merchant_id,
                booking.id,
                owner_phone,
                settings.whatsapp_owner_new_booking_template,
                (
                    customer_name,
                    service_title,
                    datetime_str,
                    payment_label,
                    "https://app.typein.co/",
                ),
                owner_email=owner_email,
            )
    else:
        logger.warning("WhatsApp confirmation skipped: booking details were not found")
