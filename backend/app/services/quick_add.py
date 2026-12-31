from datetime import date, timedelta
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.exceptions import AppError
from app.core.management_token import new_management_token
from app.models import Booking, Customer, Merchant, Service
from app.schemas.api import BookingInitiateResponse
from app.schemas.quick_add import OwnerBookingRequest, OwnerPayment, SeriesRequest
from app.services.appointments import resolve_appointment
from app.services.availability_service import local_datetime
from app.services.booking_service import (
    appointment_values,
    batch_values,
    confirm_booking_without_payment,
    custom_order_values,
)
from app.services.customer_messages import add_message_task
from app.services.finish_visit import adjust_booking_session, update_last_visit
from app.services.schedule_exceptions import require_open_day
from app.services.upi import payment_instructions


async def owner_service(db, merchant, service_id):
    # Match the same tenant lock order as public booking creation.
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    service = await db.scalar(select(Service).where(
        Service.id == service_id, Service.merchant_id == merchant.id, Service.is_active.is_(True),
    ))
    if service is None:
        raise AppError("NOT_FOUND", "Service not found", 404)
    return service


async def owner_customer(db, merchant_id, payload: OwnerBookingRequest) -> OwnerBookingRequest:
    if payload.customer_id is None:
        return payload
    customer = await db.scalar(select(Customer).where(
        Customer.id == payload.customer_id, Customer.merchant_id == merchant_id,
    ))
    if customer is None:
        raise AppError("NOT_FOUND", "Client not found", 404)
    return payload.model_copy(update={
        "customer_phone": customer.phone_number, "customer_name": customer.full_name,
    })


async def save_owner_booking(db, payload, clock, *, series_id=None):
    """A series gets one automatic message from its caller."""
    booking = await confirm_booking_without_payment(db, payload, clock=clock, owner_override=True)
    _, booking.management_token_hash = new_management_token()
    booking.series_id = series_id
    if booking.booking_status == "CONFIRMED":
        merchant = await db.get(Merchant, booking.merchant_id)
        now = clock()
        starts = local_datetime(booking.booking_date, booking.start_time, merchant.timezone)
        if (booking.batch_schedule_id and booking.booking_date == business_date(merchant, now)
                and starts <= now):
            booking.booking_status = "COMPLETED"
            booking.attendance_marked_at = now
            from sqlalchemy import update

            from app.models import BookingGuest

            await db.execute(update(BookingGuest).where(
                BookingGuest.merchant_id == merchant.id, BookingGuest.booking_id == booking.id,
            ).values(attendance="PRESENT"))
            await adjust_booking_session(db, booking, booking.booking_status)
            await update_last_visit(db, booking)
        else:
            await add_message_task(db, booking, "CONFIRMED", now, visits=0 if series_id else 1)
    return booking


def owner_response(booking, merchant, clock, *, sends_message=False):
    return BookingInitiateResponse.model_validate(booking).model_copy(update={
        "management_token": None, "owner_booking_id": booking.id,
        "payment": payment_instructions(booking, merchant), "server_now": clock(),
        "sends_message": sends_message,
    })


def series_dates(payload: SeriesRequest, today: date) -> dict[date, OwnerBookingRequest]:
    first = payload.booking.booking_date
    if first < today or first > today + timedelta(days=366):
        raise AppError("INVALID_DATE", "Choose a start date within the next year", 400)
    dates = {}
    day = first
    while len(dates) < payload.count:
        if day.weekday() in payload.weekdays:
            dates[day] = payload.booking.model_copy(update={
                "booking_date": day, "payment": OwnerPayment(mode="VISIT"),
                "request_id": uuid5(payload.request_id, day.isoformat()),
            })
        day += timedelta(days=1)
    if payload.choices is None:
        return dates
    chosen = {}
    for item in payload.choices:
        if item.date not in dates:
            raise AppError("INVALID_DATE", "Choose only dates from the repeat preview", 400)
        updates = {"start_time": item.start_time} if item.start_time is not None else {}
        chosen[item.date] = dates[item.date].model_copy(update=updates)
    return dict(sorted(chosen.items()))


async def preview_series(db, merchant, service, dates, now):
    result = []
    for day, booking in dates.items():
        problem = None
        try:
            if not booking.any_time:
                await require_open_day(db, merchant.id, day)
            if service.booking_mode == "APPOINTMENT":
                appointment = await resolve_appointment(
                    db, merchant.id, service, booking.appointment
                ) if booking.appointment else None
                await appointment_values(
                    db, merchant, service, booking, now, appointment, customer=False,
                )
            elif service.booking_mode == "BATCH":
                await batch_values(db, merchant, service, booking, now, owner=True)
            else:
                await custom_order_values(db, merchant, service, booking, now)
        except AppError as error:
            problem = error.message
        result.append({"date": day, "start_time": booking.start_time, "problem": problem})
    return result


def business_date(merchant, now):
    return now.astimezone(ZoneInfo(merchant.timezone)).date()


async def saved_series(db, merchant_id: UUID, request_id: UUID):
    return list(await db.scalars(select(Booking).where(
        Booking.merchant_id == merchant_id, Booking.series_id == request_id,
    ).order_by(Booking.booking_date, Booking.start_time)))
