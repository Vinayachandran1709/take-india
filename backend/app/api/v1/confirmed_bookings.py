"""V1 booking submission without the payment checkout flow."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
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
from app.models import Booking, ClientPlan, Merchant, Service
from app.schemas.api import BookingInitiateRequest, BookingInitiateResponse
from app.schemas.quick_add import OwnerBookingRequest, SeriesRequest
from app.services.billing_service import billing_summary
from app.services.booking_service import confirm_booking_without_payment
from app.services.customer_messages import add_message_task
from app.services.customer_sends import last_message, queue_booking_message
from app.services.demo_stores import is_demo, limit_demo_visitor
from app.services.owner_alerts import NEW, deliver_owner_alert, queue_booking_alert
from app.services.quick_add import (
    business_date,
    owner_customer,
    owner_response,
    owner_service,
    preview_series,
    save_owner_booking,
    saved_series,
    series_dates,
)
from app.services.turnstile import verify_public_booking
from app.services.upi import payment_instructions

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post(
    "/manual",
    response_model=BookingInitiateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_owner_booking(
    payload: OwnerBookingRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
) -> BookingInitiateResponse:
    response.headers["Cache-Control"] = "no-store"
    await require_billing_access(merchant, clock)
    await owner_service(db, merchant, payload.service_id)
    if payload.request_id:
        existing = await db.scalar(select(Booking).where(
            Booking.merchant_id == merchant.id, Booking.request_id == payload.request_id,
        ))
        if existing is not None:
            return owner_response(
                existing, merchant, clock,
                sends_message=await last_message(db, existing) is not None)
    booking = await save_owner_booking(db, await owner_customer(db, merchant.id, payload), clock)
    await db.commit()
    return owner_response(
        booking, merchant, clock, sends_message=await last_message(db, booking) is not None)


@router.post("/series/preview")
async def preview_owner_series(
    payload: SeriesRequest, merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    await require_billing_access(merchant, clock)
    service = await owner_service(db, merchant, payload.booking.service_id)
    now = clock()
    return await preview_series(
        db, merchant, service, series_dates(payload, business_date(merchant, now)), now,
    )


@router.post("/series", response_model=list[BookingInitiateResponse], status_code=201)
async def create_owner_series(
    payload: SeriesRequest, merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    await require_billing_access(merchant, clock)
    await owner_service(db, merchant, payload.booking.service_id)
    bookings = await saved_series(db, merchant.id, payload.request_id)
    if not bookings:
        for booking in series_dates(payload, business_date(merchant, clock())).values():
            booking = await owner_customer(db, merchant.id, booking)
            bookings.append(await save_owner_booking(
                db, booking, clock, series_id=payload.request_id,
            ))
        ahead = [booking for booking in bookings if booking.booking_status == "CONFIRMED"]
        if ahead:
            await queue_booking_message(
                db, ahead[0], "CONFIRMED", clock(), visits=len(ahead))
        await db.commit()
    automatic = bool(bookings) and await last_message(db, bookings[0]) is not None
    return [owner_response(booking, merchant, clock, sends_message=automatic)
            for booking in bookings]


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
    request: Request,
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
            plan_redeemed = await db.scalar(select(ClientPlan.id).where(
                ClientPlan.request_id == UUID(hex=verification[:32]),
            ))
            if redeemed or plan_redeemed:
                raise AppError(
                    "VERIFICATION_REQUIRED",
                    "Refresh the booking verification and try again",
                    400,
                )
        merchant = await require_booking_access(db, payload.service_id, clock())
        await limit_demo_visitor(request, merchant)
        booking = await confirm_booking_without_payment(
            db, payload, clock=clock, public_limit=merchant.public_booking_limit if merchant else 5,
            demo_store=is_demo(merchant),
        )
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
