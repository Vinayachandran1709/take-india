"""Durable owner alerts, with a bounded claim and an idempotent email fallback."""

import logging
import re
from datetime import timedelta
from html import escape
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import Booking, Customer, Merchant, MessageLog, Service
from app.services.contact_checks import alert_phone, phone_verified
from app.services.display import one_line, rupee_text, service_words, when_text
from app.services.email_service import send_email
from app.services.whatsapp_service import SendResult, _send_template

logger = logging.getLogger(__name__)
NEW = "OWNER_NEW_BOOKING"
CHECK = "OWNER_PAYMENT_CHECK"
CANCEL = "OWNER_CANCELLED"
MOVE = "OWNER_MOVED"
REMINDER = "OWNER_PAYMENT_REMINDER"
LABELS = {
    NEW: "New booking", CHECK: "Payment to check", CANCEL: "Booking cancelled by customer",
    MOVE: "Booking moved by customer", REMINDER: "Payment still waiting for you",
}
RETRY_MINUTES = (1, 5, 30, 120)


def booking_url(settings, booking_id):
    return f"{settings.public_dashboard_url.rstrip('/')}/dashboard/bookings/{booking_id}"


def template_values(settings, booking, kind, values):
    customer, service, when = (values[name] for name in ("customer", "service", "when"))
    total = getattr(booking, "total_amount", 0)
    payment = (
        "Free trial" if getattr(booking, "is_demo", False) or not total
        else f"{rupee_text(total)}, pay at visit"
    )
    amount = rupee_text(getattr(booking, "amount_to_pay", 0))
    change = {
        CANCEL: "Cancelled by customer",
        MOVE: f"Moved to {when}",
        REMINDER: "Payment is waiting for your check",
    }
    if settings.owner_alert_template_set == "v2":
        if kind == NEW:
            template = settings.whatsapp_owner_new_booking_button_template
            params = (customer, service, when, payment)
        elif kind == CHECK:
            template = settings.whatsapp_owner_payment_check_template
            params = (customer, amount, service, when)
        elif kind == REMINDER:
            template = settings.whatsapp_owner_payment_reminder_template
            params = (customer, amount, service)
        else:
            template = settings.whatsapp_owner_booking_changed_button_template
            params = (customer, service, change[kind])
        button = str(booking.id)
    else:
        url = booking_url(settings, booking.id)
        button = None
        if kind in (NEW, CHECK):
            template = settings.whatsapp_owner_new_booking_template
            params = (customer, service, when,
                      payment if kind == NEW else f"Says they paid {amount}. Please check", url)
        else:
            template = settings.whatsapp_owner_booking_changed_template
            params = (customer, service, change[kind], url)
    return template, {"parameters": [one_line(value) for value in params], "button": button}


async def add_owner_alert(db, merchant, booking, kind, dedupe_key, values, now) -> UUID | None:
    template, payload = template_values(get_settings(), booking, kind, values)
    return await db.scalar(
        insert(MessageLog).values(
            merchant_id=merchant.id, booking_id=booking.id, kind=kind, dedupe_key=dedupe_key,
            recipient=alert_phone(merchant), template_name=template, payload=payload,
            status="queued", attempts=0, next_attempt_at=now, created_at=now,
        ).on_conflict_do_nothing(index_elements=[MessageLog.dedupe_key]).returning(MessageLog.id)
    )


async def queue_booking_alert(db, booking, kind, dedupe_key, now) -> UUID | None:
    row = (await db.execute(
        select(Merchant, Customer.full_name, Service.title)
        .join(Customer, Customer.merchant_id == Merchant.id)
        .join(Service, Service.merchant_id == Merchant.id)
        .where(
            Merchant.id == booking.merchant_id,
            Customer.id == booking.customer_id,
            Service.id == booking.service_id,
        )
    )).one_or_none()
    if row is None:
        return None
    merchant, name, title = row
    return await add_owner_alert(db, merchant, booking, kind, dedupe_key, {
        "customer": getattr(booking, "customer_display_name", None) or name,
        "service": service_words(merchant, getattr(booking, "service_title", None) or title),
        "when": when_text(booking.booking_date, booking.start_time),
    }, now)


def can_claim(now):
    return (
        MessageLog.status == "queued",
        MessageLog.kind.is_not(None),
        MessageLog.attempts < 5,
        MessageLog.next_attempt_at <= now,
        or_(MessageLog.locked_until.is_(None), MessageLog.locked_until < now),
    )


async def claim_alert(db, alert_id, now):
    return await db.scalar(
        update(MessageLog).where(MessageLog.id == alert_id, *can_claim(now)).values(
            locked_until=now + timedelta(minutes=2), attempts=MessageLog.attempts + 1,
        ).returning(MessageLog)
    )


def result_values(result, attempts, now):
    safe_code = str(result.error_code or "")
    safe_code = safe_code if re.fullmatch(r"\d{1,16}|[a-z_]{1,32}", safe_code) else None
    values = {"locked_until": None, "error_code": safe_code}
    if result.accepted:
        return {**values, "status": "sent", "provider_message_id": result.provider_message_id,
                "payload": None, "next_attempt_at": None}
    if result.retryable and attempts < 5:
        return {**values, "status": "queued",
                "next_attempt_at": now + timedelta(minutes=RETRY_MINUTES[attempts - 1])}
    return {**values, "status": "failed", "payload": None, "next_attempt_at": None}


async def deliver_owner_alert(alert_id):
    """A provider or queue error never undoes a committed booking."""
    if SessionLocal is None:
        return "failed"
    try:
        now = utc_now()
        async with SessionLocal() as db, db.begin():
            alert = await claim_alert(db, alert_id, now)
            if alert is None:
                return "skipped"
            merchant = await db.get(Merchant, alert.merchant_id)
            if alert.kind == REMINDER:
                booking = await db.scalar(select(Booking).where(
                    Booking.id == alert.booking_id, Booking.merchant_id == alert.merchant_id,
                ))
            else:
                booking = None
        if alert.kind == REMINDER and (
            booking is None or booking.booking_status != "PAYMENT_UNDER_REVIEW"
            or booking.advance_status != "CLAIMED"
        ):
            result = SendResult(False, error_code="resolved")
        elif now - alert.created_at > timedelta(hours=12) or alert.payload is None:
            result = SendResult(False, error_code="expired")
        elif (merchant is None or not phone_verified(merchant)
                or alert.recipient != alert_phone(merchant)):
            result = SendResult(False, error_code="unverified")
        else:
            result = await _send_template(
                alert.template_name, alert.recipient, *alert.payload["parameters"],
                button_value=alert.payload.get("button"),
            )
        values = result_values(result, alert.attempts, utc_now())
        async with SessionLocal() as db, db.begin():
            finished = await db.scalar(update(MessageLog).where(
                MessageLog.id == alert_id, MessageLog.status == "queued",
                MessageLog.attempts == alert.attempts,
            ).values(**values).returning(MessageLog.id))
        if finished is None:
            return "skipped"
        if result.error_code == "resolved":
            return "resolved"
        if values["status"] == "failed":
            return await fallback_outcome(alert_id)
        return values["status"]
    except Exception:
        logger.warning("Owner alert delivery could not complete")
        return "skipped"


def fallback_eligible(now):
    return (
        MessageLog.kind.is_not(None), MessageLog.status == "failed",
        MessageLog.email_sent_at.is_(None), MessageLog.error_code.is_distinct_from("resolved"),
        or_(MessageLog.locked_until.is_(None), MessageLog.locked_until <= now),
    )


async def fallback_outcome(alert_id):
    accepted = await send_fallback(alert_id)
    return "skipped" if accepted is None else ("emailed" if accepted else "email_unconfirmed")


async def send_fallback(alert_id) -> bool | None:
    """Claim, release the transaction, then send with the alert's stable idempotency key."""
    if SessionLocal is None:
        return None
    try:
        now = utc_now()
        lease = now + timedelta(minutes=2)
        async with SessionLocal() as db, db.begin():
            alert = await db.scalar(update(MessageLog).where(
                MessageLog.id == alert_id, *fallback_eligible(now),
            ).values(locked_until=lease).returning(MessageLog))
            if alert is None:
                return None
            merchant = await db.get(Merchant, alert.merchant_id)
            recipient = merchant.email if merchant is not None else None
            brand = one_line(merchant.business_name) if merchant is not None else ""
            label = LABELS[alert.kind]
            url = booking_url(get_settings(), alert.booking_id)
        accepted = False
        try:
            if recipient:
                text = f"{label} at {brand}. Open the booking: {url}"
                accepted = await send_email(
                    recipient, f"typein: {label}", f"<p>{escape(text)}</p>", text,
                    idempotency_key=f"owner-alert/{alert_id}", max_attempts=3,
                )
        finally:
            async with SessionLocal() as db, db.begin():
                await db.execute(update(MessageLog).where(
                    MessageLog.id == alert_id, MessageLog.locked_until == lease,
                    MessageLog.email_sent_at.is_(None),
                ).values(locked_until=None, email_sent_at=utc_now() if accepted else None))
        return accepted
    except Exception:
        logger.warning("Owner alert email could not complete")
        return False
