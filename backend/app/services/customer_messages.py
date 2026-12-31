"""Prepare customer text for the owner's WhatsApp. This module cannot send messages.

With a connected number, customer_sends also sends an automatic message for the same event.
"""

from datetime import timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select, update

from app.core.config import get_settings
from app.core.management_token import new_management_token
from app.models import Booking, BookingManagementLink, Customer, CustomerMessageTask, Service
from app.services.availability_service import local_datetime
from app.services.consents import message_consent, message_permission
from app.services.customer_sends import KIND_OF_DRAFT, queue_booking_message
from app.services.display import first_name, rupee_text, service_words, wa_link, when_text

MessageKind = Literal[
    "CONFIRMED", "MOVED", "CANCELLED_BY_BUSINESS", "CANCELLED_AS_ASKED",
    "PAYMENT_NOT_RECEIVED", "REMINDER", "PAYMENT_LINK", "NEXT_VISIT", "TRIAL_FOLLOW_UP", "REVIEW",
]
COME_BACK = {"NEXT_VISIT", "TRIAL_FOLLOW_UP", "REVIEW"}


async def supersede_message_tasks(db, booking, now):
    await db.execute(update(CustomerMessageTask).where(
        CustomerMessageTask.booking_id == booking.id,
        CustomerMessageTask.merchant_id == booking.merchant_id,
        CustomerMessageTask.status == "PENDING",
    ).values(status="SUPERSEDED", closed_at=now))


async def add_message_task(db, booking, kind, now, *, visits=1):
    """One draft, and one automatic message for `visits` visits. 0 visits: only the draft."""
    customer = await db.scalar(select(Customer).where(
        Customer.id == booking.customer_id, Customer.merchant_id == booking.merchant_id,
    ))
    if customer is None or not message_consent(customer):
        return
    if visits:
        await queue_booking_message(db, booking, KIND_OF_DRAFT[kind], now, visits=visits)
    await supersede_message_tasks(db, booking, now)
    db.add(CustomerMessageTask(
        merchant_id=booking.merchant_id, booking_id=booking.id, kind=kind, created_at=now,
    ))


def task_conditions(merchant, now):
    start = func.timezone(merchant.timezone, Booking.booking_date + Booking.start_time)
    future_kinds = CustomerMessageTask.kind.in_(("CONFIRMED", "MOVED"))
    return (
        CustomerMessageTask.merchant_id == merchant.id,
        CustomerMessageTask.status == "PENDING",
        message_permission(),
        or_(and_(future_kinds, start > now),
            and_(~future_kinds, CustomerMessageTask.created_at >= now - timedelta(hours=48))),
    )


def task_query(merchant, now):
    return (
        select(CustomerMessageTask, Booking, Customer.full_name, Service.title)
        .join(Booking, and_(Booking.id == CustomerMessageTask.booking_id,
                            Booking.merchant_id == CustomerMessageTask.merchant_id))
        .join(Customer, and_(Customer.id == Booking.customer_id,
                             Customer.merchant_id == Booking.merchant_id))
        .join(Service, and_(Service.id == Booking.service_id,
                            Service.merchant_id == Booking.merchant_id))
        .where(*task_conditions(merchant, now))
    )


def message_allowed(kind, booking, merchant, now):
    if kind in {"REVIEW", "TRIAL_FOLLOW_UP", "NEXT_VISIT"}:
        return booking.booking_status == "COMPLETED" and (
            kind != "TRIAL_FOLLOW_UP" or booking.is_demo
        )
    if kind in {"CONFIRMED", "MOVED", "REMINDER"}:
        return (
            booking.booking_status == "CONFIRMED"
            and local_datetime(booking.booking_date, booking.start_time, merchant.timezone) > now
        )
    if kind == "PAYMENT_LINK":
        return (booking.booking_status == "PENDING_PAYMENT"
                and booking.hold_expires_at is not None and booking.hold_expires_at > now)
    if kind in {"CANCELLED_BY_BUSINESS", "CANCELLED_AS_ASKED"}:
        return booking.booking_status == "CANCELLED"
    return kind == "PAYMENT_NOT_RECEIVED" and booking.advance_status == "NOT_RECEIVED"


def money_text(booking):
    total, paid = booking.total_amount, booking.amount_paid
    if booking.is_demo:
        return "It is a free trial."
    if not total:
        return ""
    if not paid:
        return f"You can pay {rupee_text(total)} at your visit."
    if paid >= total:
        return f"We received your full payment of {rupee_text(paid)}."
    return (
        f"We received {rupee_text(paid)}. "
        f"{rupee_text(total - paid)} is left to pay at your visit."
    )


def refund_text(booking, can_retain):
    if not booking.refund_due:
        return ""
    if booking.advance_status == "CLAIMED":
        if can_retain:
            return (
                "We will check your payment. If we received it, "
                "the cancellation rule you accepted applies."
            )
        return "We will check your payment and return it if we received it."
    if booking.advance_status == "RECEIVED":
        if can_retain:
            return "As per the rule you accepted, the payment is not returned."
        return f"We will return your {rupee_text(booking.amount_paid)}."
    return ""


def message_text(kind, booking, merchant, title, name, link=None, *, can_retain=False,
                 person_name=None):
    first = first_name(name)
    service = service_words(merchant, getattr(booking, "service_title", None) or title)
    when = when_text(booking.booking_date, booking.start_time)
    business = merchant.business_name
    who = f" for {person_name}" if person_name and person_name.casefold() != name.casefold() else ""
    full = f"your {service}{who} at {business}"
    amount = rupee_text(booking.amount_to_pay)
    store = f"{get_settings().public_storefront_url.rstrip('/')}/{merchant.slug}"
    change = f"View or change your booking: {link}"
    if kind == "CONFIRMED":
        lines = [f"Hi {first}, {full} is confirmed for {when}. {money_text(booking)}", change]
    elif kind == "MOVED":
        lines = [f"Hi {first}, {full} has moved to {when}.", change]
    elif kind == "CANCELLED_BY_BUSINESS":
        lines = [
            f"Hi {first}, sorry, we had to cancel {full} on {when}. "
            + refund_text(booking, can_retain),
            f"Book another time: {store}",
        ]
    elif kind == "CANCELLED_AS_ASKED":
        lines = [
            f"Hi {first}, {full} on {when} is cancelled, as you asked. "
            + refund_text(booking, can_retain),
            f"Book another time: {store}",
        ]
    elif kind == "PAYMENT_NOT_RECEIVED":
        lines = [
            f"Hi {first}, we could not find your payment of {amount} for {full} on {when}, "
            "so the booking is not confirmed. If you paid, please reply with a screenshot.",
            f"Book again: {store}",
        ]
    elif kind == "REMINDER":
        maps = getattr(merchant, "maps_url", None)
        lines = [f"Hi {first}, a reminder: {full} is on {when}.",
                 f"Directions: {maps}" if maps else "", change]
    else:
        hold = booking.hold_expires_at.astimezone(ZoneInfo(merchant.timezone))
        lines = [
            f"Hi {first}, {full} on {when} is held for you until "
            f"{hold.hour % 12 or 12}:{hold.minute:02d} {'AM' if hold.hour < 12 else 'PM'}. "
            f"Please pay {amount} to confirm it: {link}"
        ]
    return "\n\n".join(line.strip() for line in lines if line.strip())


def preview(db, kind, booking, merchant, title, customer, task, *, can_retain=False,
            cancelled_dates=(), person_name=None, before_visit_note=None):
    link = None
    if kind in {"CONFIRMED", "MOVED", "REMINDER", "PAYMENT_LINK"}:
        token, digest = new_management_token()
        db.add(BookingManagementLink(
            token_hash=digest, booking_id=booking.id, merchant_id=merchant.id,
        ))
        link = f"{get_settings().public_storefront_url.rstrip('/')}/manage/{token}"
    draft = message_text(
        kind, booking, merchant, title, customer.full_name, link,
        can_retain=can_retain, person_name=person_name,
    )
    if before_visit_note and kind in {"CONFIRMED", "REMINDER"}:
        draft += f"\n\n{before_visit_note}"
    if cancelled_dates:
        dates = ", ".join(when_text(day, start) for day, start in cancelled_dates)
        draft += f"\n\nAlso cancelled: {dates}."
    return {
        "kind": kind, "text": draft, "whatsapp_url": wa_link(customer.phone_number, draft),
        "customer_phone": customer.phone_number, "task_id": task.id if task else None,
    }
