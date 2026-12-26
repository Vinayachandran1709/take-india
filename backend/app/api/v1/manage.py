"""Passwordless customer booking management using opaque bearer links."""

import hashlib
import logging
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentClock, DatabaseSession
from app.api.v1.confirmed_bookings import enqueue_confirmation
from app.core.clock import require_aware_utc
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import Booking, BookingManagementLink, Customer, Merchant, Service
from app.models.enums import BookingStatus
from app.schemas.api import AvailabilityResponse
from app.schemas.manage import ManageBookingResponse, ManageRescheduleRequest, PaymentClaimRequest
from app.services.appointments import saved_appointment_staff
from app.services.availability_service import (
    appointment_availability,
    local_datetime,
)
from app.services.booking_changes import move_booking
from app.services.booking_service import _COUNTED_BOOKING_STATUSES, PUBLIC_BOOKINGS_PER_PHONE_24H
from app.services.calendar_export import booking_calendar
from app.services.change_policy import cancel_booking, customer_permissions
from app.services.upi import effective_booking_status, payment_instructions
from app.services.whatsapp_service import dispatch_booking_message

router = APIRouter(prefix="/manage", tags=["management"])
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
logger = logging.getLogger(__name__)


def _private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"


async def _get_booking_by_token(
    db: AsyncSession, token: str, *, for_update: bool = False
) -> tuple[Booking, Service, Merchant]:
    if _TOKEN_PATTERN.fullmatch(token) is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    statement = (
        select(Booking, Service, Merchant)
        .join(
            Service,
            and_(Service.id == Booking.service_id, Service.merchant_id == Booking.merchant_id),
        )
        .join(Merchant, Merchant.id == Booking.merchant_id)
        .where(
            or_(
                Booking.management_token_hash == digest,
                Booking.id.in_(
                    select(BookingManagementLink.booking_id)
                    .where(
                        BookingManagementLink.token_hash == digest,
                        BookingManagementLink.merchant_id == Booking.merchant_id,
                    )
                    .correlate(Booking)
                ),
            )
        )
    )
    row = (await db.execute(statement)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if for_update:
        # Match exception/booking creation order: merchant first, then booking.
        await db.execute(select(Merchant.id).where(Merchant.id == row[2].id).with_for_update())
        row = (
            await db.execute(
                statement.with_for_update(of=Booking).execution_options(populate_existing=True)
            )
        ).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Booking not found")
    return row[0], row[1], row[2]


def _permissions(
    booking: Booking, service: Service, merchant: Merchant, now_utc: datetime
) -> tuple[bool, bool]:
    return customer_permissions(booking, service, merchant, now_utc)


@router.get("/{token}/calendar")
async def download_calendar(token: str, db: DatabaseSession, clock: CurrentClock):
    booking, service, merchant = await _get_booking_by_token(db, token)
    if effective_booking_status(booking, clock()) != BookingStatus.CONFIRMED:
        raise AppError(
            "CALENDAR_UNAVAILABLE",
            "Only confirmed bookings can be added to calendar",
            409,
        )
    return Response(
        booking_calendar(booking, service, merchant, clock()),
        media_type="text/calendar; charset=utf-8",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex, nofollow",
            "Content-Disposition": 'attachment; filename="typein-booking.ics"',
        },
    )


@router.post("/{token}/whatsapp/stop")
async def stop_managed_whatsapp(token: str, db: DatabaseSession, response: Response):
    _private_response(response)
    booking, _, _ = await _get_booking_by_token(db, token, for_update=True)
    booking.whatsapp_consent_at = None
    await db.commit()
    return {"whatsapp_updates_enabled": False}


@router.get("/{token}", response_model=ManageBookingResponse)
async def get_managed_booking(
    token: str, db: DatabaseSession, clock: CurrentClock, response: Response
) -> ManageBookingResponse:
    _private_response(response)
    booking, service, merchant = await _get_booking_by_token(db, token)
    can_cancel, can_reschedule = _permissions(booking, service, merchant, clock())
    return ManageBookingResponse(
        booking_reference=booking.booking_reference,
        service_id=service.id,
        merchant_id=merchant.id,
        merchant_slug=merchant.slug,
        booking_mode=service.booking_mode,
        booking_date=booking.booking_date,
        start_time=booking.start_time,
        end_time=booking.end_time,
        booking_status=effective_booking_status(booking, clock()),
        service_title=(getattr(booking, "service_title", None) or service.title),
        business_name=merchant.business_name,
        timezone=merchant.timezone,
        can_cancel=can_cancel,
        customer_cancellations_allowed=getattr(merchant, "customer_cancellations_allowed", True)
        is not False,
        can_reschedule=can_reschedule,
        change_cutoff_hours=getattr(merchant, "change_cutoff_hours", None),
        policy_transition=getattr(merchant, "change_cutoff_hours", None) is None,
        refund_due=getattr(booking, "refund_due", False),
        advance_status=getattr(booking, "advance_status", "PAY_AT_VENUE"),
        amount_to_pay=getattr(booking, "amount_to_pay", 0),
        total_amount=getattr(booking, "total_amount", 0),
        appointment_items=getattr(booking, "appointment_items", None),
        refund_resolution=getattr(booking, "refund_resolution", None),
        amount_paid=getattr(booking, "amount_paid", 0),
        hold_expires_at=booking.hold_expires_at,
        server_now=clock(),
        payment=payment_instructions(booking)
        if effective_booking_status(booking, clock()) == BookingStatus.PENDING_PAYMENT
        else None,
    )


@router.get("/{token}/available-slots", response_model=AvailabilityResponse)
async def available_manage_slots(
    token: str,
    date: date,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    _private_response(response)
    booking, service, merchant = await _get_booking_by_token(db, token)
    _, allowed = _permissions(booking, service, merchant, clock())
    if not allowed or service.booking_mode != "APPOINTMENT" or not service.is_active:
        raise AppError("SLOT_UNAVAILABLE", "This appointment cannot be rescheduled online.", 409)
    slots = await appointment_availability(
        db,
        merchant,
        service,
        date,
        clock(),
        duration_minutes=booking.duration_minutes,
        permitted_staff=await saved_appointment_staff(db, booking),
        exclude_booking_id=booking.id,
    )
    staff_is_fixed = getattr(booking, "staff_requested", None) is not False
    if booking.staff_member_id is not None and staff_is_fixed:
        for slot in slots:
            slot["available"] = any(
                member["id"] == str(booking.staff_member_id) for member in slot["available_staff"]
            )
    if getattr(merchant, "show_staff_to_customers", True) is False:
        for slot in slots:
            slot["available_staff"] = []
            slot["teacher_name"] = None
    return AvailabilityResponse(
        service_id=service.id,
        booking_mode=service.booking_mode,
        date=date,
        available_slots=slots,
    )


@router.post("/{token}/cancel")
async def cancel_managed_booking(
    token: str,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    _private_response(response)
    booking, service, merchant = await _get_booking_by_token(db, token, for_update=True)
    can_cancel, _ = _permissions(booking, service, merchant, clock())
    if not can_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancellation not permitted or cutoff time passed",
        )
    booking.cancelled_by_customer = True
    cancel_booking(booking, now=clock())
    when = local_datetime(booking.booking_date, booking.start_time, merchant.timezone).strftime(
        "%d %b %Y, %I:%M %p"
    )
    await db.commit()
    customer = await notification_customer(db, booking, merchant)
    settings = get_settings()
    booking_url = f"{settings.public_storefront_url.rstrip('/')}/{merchant.slug}"
    if customer is not None:
        if booking.whatsapp_consent_at is not None:
            background_tasks.add_task(
                dispatch_booking_message,
                merchant.id,
                booking.id,
                customer.phone_number,
                settings.whatsapp_booking_cancelled_template,
                (
                    (getattr(booking, "service_title", None) or service.title),
                    merchant.business_name,
                    when,
                    booking_url,
                ),
            )
        background_tasks.add_task(
            dispatch_booking_message,
            merchant.id,
            booking.id,
            getattr(merchant, "owner_alert_phone", None) or merchant.phone_number,
            settings.whatsapp_owner_booking_changed_template,
            (
                getattr(booking, "customer_display_name", None) or customer.full_name,
                (getattr(booking, "service_title", None) or service.title),
                "Cancelled by customer",
                "https://app.typein.co/",
            ),
            owner_email=merchant.email,
        )
    return {"message": "Booking cancelled"}


@router.post("/{token}/reschedule")
async def reschedule_managed_booking(
    token: str,
    payload: ManageRescheduleRequest,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    _private_response(response)
    booking, service, merchant = await _get_booking_by_token(db, token, for_update=True)
    now_utc = require_aware_utc(clock())
    _, can_reschedule = _permissions(booking, service, merchant, now_utc)
    if not can_reschedule:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rescheduling not permitted or cutoff time passed",
        )

    new_start = await move_booking(db, booking, service, merchant, payload, now_utc)
    service_title = getattr(booking, "service_title", None) or service.title
    business_name = merchant.business_name
    new_datetime_str = new_start.strftime("%d %b %Y, %I:%M %p")
    settings = get_settings()
    manage_url = f"{settings.public_storefront_url.rstrip('/')}/manage/{token}"
    await db.commit()
    customer = await notification_customer(db, booking, merchant)
    if customer is not None:
        if booking.whatsapp_consent_at is not None:
            background_tasks.add_task(
                dispatch_booking_message,
                merchant.id,
                booking.id,
                customer.phone_number,
                settings.whatsapp_reschedule_confirmation_template,
                (service_title, business_name, new_datetime_str, manage_url),
            )
        background_tasks.add_task(
            dispatch_booking_message,
            merchant.id,
            booking.id,
            getattr(merchant, "owner_alert_phone", None) or merchant.phone_number,
            settings.whatsapp_owner_booking_changed_template,
            (
                getattr(booking, "customer_display_name", None) or customer.full_name,
                service_title,
                f"Rescheduled to {new_datetime_str}",
                "https://app.typein.co/",
            ),
            owner_email=merchant.email,
        )
    else:
        logger.warning("WhatsApp reschedule confirmation skipped: customer phone was not found")
    return {"message": "Booking rescheduled"}


async def notification_customer(db, booking, merchant):
    try:
        return await db.scalar(
            select(Customer).where(
                Customer.id == booking.customer_id,
                Customer.merchant_id == merchant.id,
            )
        )
    except SQLAlchemyError:
        logger.warning("Post-commit booking notification lookup unavailable")
        return None


@router.post("/{token}/payment-claim")
async def claim_payment(
    token: str,
    payload: PaymentClaimRequest,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    background_tasks: BackgroundTasks,
):
    _private_response(response)
    booking, service, merchant = await _get_booking_by_token(db, token, for_update=True)
    if booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW:
        return {"booking_status": booking.booking_status, "advance_status": "CLAIMED"}
    if booking.booking_status == BookingStatus.CONFIRMED and booking.advance_status in {
        "CLAIMED",
        "RECEIVED",
    }:
        return {"booking_status": "CONFIRMED", "advance_status": booking.advance_status}
    if (
        booking.booking_status != BookingStatus.PENDING_PAYMENT
        or booking.advance_status != "AWAITING"
    ):
        raise AppError("INVALID_STATE", "This booking is not awaiting an advance", 409)
    now = require_aware_utc(clock())
    if booking.hold_expires_at is None or booking.hold_expires_at <= now:
        booking.booking_status = BookingStatus.EXPIRED
        await db.commit()
        raise AppError("HOLD_EXPIRED", "The hold expired. Contact the business if you paid.", 409)
    customer = await db.scalar(
        select(Customer)
        .where(
            Customer.id == booking.customer_id,
            Customer.merchant_id == merchant.id,
        )
        .with_for_update()
    )
    if customer is None:
        raise AppError("INVALID_STATE", "Customer record is unavailable", 409)
    recent = await db.scalar(
        select(func.count(Booking.id)).where(
            Booking.merchant_id == merchant.id,
            Booking.customer_id == customer.id,
            Booking.created_at > now - timedelta(hours=24),
            Booking.booking_status.in_(_COUNTED_BOOKING_STATUSES),
            or_(
                Booking.advance_status.not_in(("AWAITING", "NOT_RECEIVED")),
                Booking.payment_claimed_at.is_not(None),
            ),
        )
    )
    if int(recent or 0) >= PUBLIC_BOOKINGS_PER_PHONE_24H:
        raise AppError("BOOKING_PHONE_LIMIT", "Contact the business to confirm this booking", 429)
    # The customer row lock serializes submissions for this normalized phone and business.
    pending = await db.scalar(
        select(func.count(Booking.id)).where(
            Booking.merchant_id == merchant.id,
            Booking.customer_id == customer.id,
            Booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW,
        )
    )
    if int(pending or 0):
        raise AppError("CLAIM_LIMIT", "Another advance is under review. Contact the business.", 409)
    booking.booking_status = BookingStatus.PAYMENT_UNDER_REVIEW
    booking.advance_status = "CLAIMED"
    booking.payment_claimed_at = now
    booking.payment_txn_ref = payload.transaction_reference
    booking.payment_review_required = True
    booking.hold_expires_at = None
    await db.commit()
    await enqueue_confirmation(db, booking, token, background_tasks)
    return {"booking_status": booking.booking_status, "advance_status": "CLAIMED"}
