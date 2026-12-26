"""V1 booking submission without the payment checkout flow."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    CurrentClock,
    CurrentMerchant,
    DatabaseSession,
    require_billing_access,
)
from app.core.booking_limits import limit_public_booking
from app.core.exceptions import AppError
from app.core.management_token import new_management_token
from app.models import Booking, Merchant, Service
from app.schemas.api import BookingInitiateRequest, BookingInitiateResponse
from app.services.billing_service import billing_summary
from app.services.booking_service import confirm_booking_without_payment
from app.services.customer_messages import add_message_task
from app.services.owner_alerts import NEW, deliver_owner_alert, queue_booking_alert
from app.services.turnstile import verify_public_booking
from app.services.upi import payment_instructions

router = APIRouter(prefix="/bookings", tags=["bookings"])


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
    _, booking.management_token_hash = new_management_token()
    if booking.booking_status == "CONFIRMED":
        await add_message_task(db, booking, "CONFIRMED", clock())
    await db.commit()
    return BookingInitiateResponse.model_validate(booking).model_copy(
        update={
            "management_token": None,
            "owner_booking_id": getattr(booking, "id", None),
            "payment": payment_instructions(booking, merchant),
            "server_now": clock(),
        }
    )


async def require_booking_access(
    db: AsyncSession, service_id: UUID, now: datetime
) -> Merchant | None:
    merchant = await db.scalar(
        select(Merchant)
        .join(Service, Service.merchant_id == Merchant.id)
        .where(Service.id == service_id)
    )
    if merchant is not None and billing_summary(merchant, now)["locked"]:
        raise AppError(
            "subscription_required", "This business is not accepting bookings right now", 403
        )
    return merchant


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
        merchant = await require_booking_access(db, payload.service_id, clock())
        booking = await confirm_booking_without_payment(db, payload, clock=clock)
        booking.captcha_token_hash = verification
        token, booking.management_token_hash = new_management_token()
        if booking.booking_status == "CONFIRMED":
            await add_message_task(db, booking, "CONFIRMED", clock())
        alert_id = await queue_booking_alert(
            db, booking, NEW, f"new:{booking.id}", clock()
        ) if booking.booking_status == "CONFIRMED" else None
    if alert_id is not None:
        background_tasks.add_task(deliver_owner_alert, alert_id)
    booking_response = BookingInitiateResponse.model_validate(booking).model_copy(
        update={
            "management_token": token,
            "payment": payment_instructions(booking, merchant),
            "server_now": clock(),
        }
    )
    return booking_response
