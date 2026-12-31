"""Passwordless customer booking management using opaque bearer links."""

import hashlib
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentClock, DatabaseSession
from app.core.clock import require_aware_utc
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    Booking,
    BookingGuest,
    BookingManagementLink,
    ClientPlan,
    Customer,
    Merchant,
    Person,
    Service,
)
from app.models.enums import BookingStatus
from app.schemas.api import AvailabilityResponse
from app.schemas.manage import ManageBookingResponse, ManageRescheduleRequest, PaymentClaimRequest
from app.services.availability_service import (
    booking_move_availability,
    local_datetime,
)
from app.services.booking_changes import move_booking
from app.services.booking_rules import booking_window_end
from app.services.calendar_export import booking_calendar
from app.services.change_policy import cancel_booking, customer_permissions
from app.services.consents import message_consent, stop_client_messages
from app.services.customer_messages import refund_text, supersede_message_tasks
from app.services.customer_sends import queue_booking_message
from app.services.demo_stores import accept_demo_booking, booking_previews, is_demo
from app.services.next_visits import next_visit_cancelled
from app.services.owner_alerts import CANCEL, CHECK, MOVE, deliver_owner_alert, queue_booking_alert
from app.services.payment_policy import can_retain
from app.services.upi import effective_booking_status, payment_instructions

router = APIRouter(prefix="/manage", tags=["management"])
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def _private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"


async def _get_booking_by_token(
    db: AsyncSession, token: str, now: datetime, *, for_update: bool = False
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
    booking, service, merchant = row
    end = local_datetime(booking.booking_date, booking.end_time, merchant.timezone)
    if (require_aware_utc(now) >= end + timedelta(days=7)
            and booking.booking_status != BookingStatus.PAYMENT_UNDER_REVIEW
            and not (getattr(booking, "refund_due", False)
                     or getattr(booking, "payment_review_required", False))):
        raise HTTPException(status_code=404, detail="Booking not found")
    return booking, service, merchant


def _permissions(
    booking: Booking, service: Service, merchant: Merchant, now_utc: datetime
) -> tuple[bool, bool]:
    return customer_permissions(booking, service, merchant, now_utc)


@router.get("/{token}/calendar")
async def download_calendar(token: str, db: DatabaseSession, clock: CurrentClock):
    booking, service, merchant = await _get_booking_by_token(db, token, clock())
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
async def stop_managed_whatsapp(
    token: str, db: DatabaseSession, clock: CurrentClock, response: Response
):
    _private_response(response)
    booking, _, _ = await _get_booking_by_token(db, token, clock(), for_update=True)
    now = clock()
    await stop_client_messages(db, booking, now)
    await db.commit()
    return {"whatsapp_updates_enabled": False}


@router.get("/{token}", response_model=ManageBookingResponse)
async def get_managed_booking(
    token: str, db: DatabaseSession, clock: CurrentClock, response: Response
) -> ManageBookingResponse:
    _private_response(response)
    booking, service, merchant = await _get_booking_by_token(db, token, clock())
    if await accept_demo_booking(db, booking, merchant, clock()):
        booking, service, merchant = await _get_booking_by_token(db, token, clock())
    can_cancel, can_reschedule = _permissions(booking, service, merchant, clock())
    customer_name = getattr(booking, "customer_display_name", None)
    customer = await db.scalar(select(Customer).where(
        Customer.id == booking.customer_id, Customer.merchant_id == merchant.id,
    ))
    if customer_name is None and customer and booking.booking_status in {
        BookingStatus.PENDING_PAYMENT, BookingStatus.PAYMENT_UNDER_REVIEW
    }:
        customer_name = customer.full_name
    person = await db.scalar(select(Person.name).where(
        Person.id == booking.person_id, Person.merchant_id == merchant.id,
        Person.customer_id == booking.customer_id,
    )) if booking.person_id else None
    names = list(await db.scalars(select(BookingGuest.name).where(
        BookingGuest.booking_id == booking.id, BookingGuest.merchant_id == merchant.id,
    ).order_by(BookingGuest.sort_order, BookingGuest.id))) if booking.seats > 1 else []
    plan = await db.scalar(select(ClientPlan.name).where(
        ClientPlan.id == booking.client_plan_id, ClientPlan.merchant_id == merchant.id,
        ClientPlan.customer_id == booking.customer_id,
    )) if booking.client_plan_id else None
    link = f"{get_settings().public_storefront_url.rstrip('/')}/manage/{token}"
    return ManageBookingResponse(
        demo_previews=booking_previews(
            booking, merchant, service, link, effective_booking_status(booking, clock()),
        ),
        person_name=person, attendee_names=names, plan_name=plan,
        seats=getattr(booking, "seats", 1),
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
        business_phone=getattr(merchant, "phone_number", None),
        business_vertical=getattr(merchant, "business_vertical", None),
        customer_name=customer_name,
        whatsapp_updates_enabled=bool(customer and message_consent(customer)),
        before_visit_note=getattr(service, "before_visit_note", None),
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
        advance_rule=getattr(booking, "advance_rule", None) or (
            "KEEP" if getattr(booking, "retention_disclosed", False) else "REFUND_UNTIL"
        ),
        advance_refund_hours=getattr(booking, "advance_refund_hours", None) or 0,
        total_amount=getattr(booking, "total_amount", 0),
        appointment_items=getattr(booking, "appointment_items", None),
        refund_resolution=getattr(booking, "refund_resolution", None),
        amount_paid=getattr(booking, "amount_paid", 0),
        refund_message=refund_text(
            booking, can_retain(booking, merchant.timezone, include_pending_claim=True),
        ) if getattr(booking, "refund_due", False) else None,
        hold_expires_at=booking.hold_expires_at,
        server_now=clock(),
        booking_window_end=booking_window_end(merchant, clock()),
        payment=payment_instructions(booking, merchant)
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
    booking, service, merchant = await _get_booking_by_token(db, token, clock())
    _, allowed = _permissions(booking, service, merchant, clock())
    if not allowed or not service.is_active:
        raise AppError("SLOT_UNAVAILABLE", "This booking cannot be rescheduled online.", 409)
    slots = await booking_move_availability(
        db, merchant, service, booking, date, clock(), customer=True,
    )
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
    booking, service, merchant = await _get_booking_by_token(db, token, clock(), for_update=True)
    can_cancel, _ = _permissions(booking, service, merchant, clock())
    if not can_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancellation not permitted or cutoff time passed",
        )
    now = clock()
    booking.cancelled_by_customer = True
    cancel_booking(booking, now=now)
    await next_visit_cancelled(db, booking, merchant, now)
    alert_id = await queue_booking_alert(db, booking, CANCEL, f"cancel:{booking.id}", now)
    await queue_booking_message(db, booking, "CANCELLED", now)
    await supersede_message_tasks(db, booking, now)
    await db.commit()
    if alert_id is not None:
        background_tasks.add_task(deliver_owner_alert, alert_id)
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
    booking, service, merchant = await _get_booking_by_token(db, token, clock(), for_update=True)
    now_utc = require_aware_utc(clock())
    _, can_reschedule = _permissions(booking, service, merchant, now_utc)
    if not can_reschedule:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rescheduling not permitted or cutoff time passed",
        )

    await move_booking(db, booking, service, merchant, payload, now_utc, customer=True)
    alert_id = await queue_booking_alert(
        db, booking, MOVE, f"move:{booking.id}:{now_utc.isoformat()}", now_utc
    )
    await queue_booking_message(db, booking, "MOVED", now_utc)
    await supersede_message_tasks(db, booking, now_utc)
    await db.commit()
    if alert_id is not None:
        background_tasks.add_task(deliver_owner_alert, alert_id)
    return {"message": "Booking rescheduled"}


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
    booking, service, merchant = await _get_booking_by_token(db, token, clock(), for_update=True)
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
    # The customer row lock serializes submissions for this normalized phone and business.
    pending = 0 if is_demo(merchant) else await db.scalar(
        select(func.count(Booking.id)).where(
            Booking.merchant_id == merchant.id,
            Booking.customer_id == customer.id,
            Booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW,
        )
    )
    if int(pending or 0) >= 2:
        raise AppError("CLAIM_LIMIT", "Two advances are under review. Contact the business.", 409)
    booking.booking_status = BookingStatus.PAYMENT_UNDER_REVIEW
    booking.advance_status = "CLAIMED"
    booking.payment_claimed_at = now
    booking.payment_txn_ref = None if is_demo(merchant) else payload.transaction_reference
    booking.payment_review_required = True
    booking.hold_expires_at = None
    alert_id = await queue_booking_alert(db, booking, CHECK, f"claim:{booking.id}", now)
    await queue_booking_message(db, booking, "RECEIVED", now)
    await db.commit()
    if alert_id is not None:
        background_tasks.add_task(deliver_owner_alert, alert_id)
    return {"booking_status": booking.booking_status, "advance_status": "CLAIMED"}
