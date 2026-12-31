"""Durable owner alerts, with a bounded claim and an idempotent email fallback."""

import logging
import re
from datetime import UTC, datetime, time, timedelta
from html import escape
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import Booking, Customer, Merchant, MessageLog, PlanDue, Service
from app.services.availability_service import local_datetime
from app.services.billing_service import billing_summary
from app.services.contact_checks import alert_phone, phone_verified
from app.services.display import MONTHS, WEEKDAYS, one_line, rupee_text, service_words, when_text
from app.services.email_service import send_email
from app.services.schedule_exceptions import daily_sessions
from app.services.whatsapp_service import SendResult, _send_template

logger = logging.getLogger(__name__)
NEW = "OWNER_NEW_BOOKING"
CHECK = "OWNER_PAYMENT_CHECK"
CANCEL = "OWNER_CANCELLED"
MOVE = "OWNER_MOVED"
REMINDER = "OWNER_PAYMENT_REMINDER"
PLAN_CHECK = "PLAN_CHECK"
PLAN_REQUEST = "PLAN_REQUEST"
OWNER_DAY = "OWNER_DAY"
MONTHLY_REPORT = "MONTHLY_REPORT"
LEGACY_PLAN_CHECK = "OWNER_PLAN_PAYMENT_CHECK"
INSTAGRAM_LOST = "INSTAGRAM_LOST"
WHATSAPP_LOST = "WHATSAPP_LOST"
FALLBACK_AGE = timedelta(hours=24)
LABELS = {
    NEW: "New booking", CHECK: "Payment to check", CANCEL: "Booking cancelled by customer",
    MOVE: "Booking moved by customer", REMINDER: "Payment still waiting for you",
    PLAN_CHECK: "Plan payment to check", LEGACY_PLAN_CHECK: "Plan payment to check",
    PLAN_REQUEST: "New plan request", OWNER_DAY: "Morning message",
    MONTHLY_REPORT: "Monthly money report",
    INSTAGRAM_LOST: "Instagram is not connected",
    WHATSAPP_LOST: "Your WhatsApp is not connected",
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
    payment = values.get("payment") or payment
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
            params = (booking.booking_reference, customer, service, change[kind])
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
    return await queue_owner_alert(db, merchant, kind, dedupe_key, now,
                                   f"/dashboard/bookings/{booking.id}", "booking",
                                   booking_id=booking.id, template=template, payload=payload,
                                   email_prefix=values.get("payment"))


async def queue_booking_alert(db, booking, kind, dedupe_key, now, *, payment=None) -> UUID | None:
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
        "payment": payment,
    }, now)


async def queue_owner_alert(db, merchant, kind, key, now, path, subject, *, booking_id=None,
                            template=None, payload=None, email_prefix=None):
    if getattr(merchant, "is_demo_store", False) is True:
        return None
    email = {"path": path, "subject": subject, "label": LABELS[kind], "prefix": email_prefix}
    return await db.scalar(insert(MessageLog).values(
        merchant_id=merchant.id, booking_id=booking_id, kind=kind, dedupe_key=key,
        recipient=alert_phone(merchant), template_name=template or "email-only",
        payload={**(payload or {}), "email": email},
        status="queued", attempts=0, next_attempt_at=now, created_at=now,
    ).on_conflict_do_nothing(index_elements=[MessageLog.dedupe_key]).returning(MessageLog.id))


async def queue_plan_payment_alert(db, merchant, plan_id, due_id, now):
    return await queue_owner_alert(
        db, merchant, PLAN_CHECK, f"plan-check:{due_id}:{plan_id}", now,
        f"/dashboard/plans/{plan_id}", "plan",
    )


async def queue_plan_request_alert(db, merchant, plan_id, now):
    return await queue_owner_alert(
        db, merchant, PLAN_REQUEST, f"plan-request:{plan_id}", now,
        f"/dashboard/plans/{plan_id}", "plan",
    )


def count_phrase(number, word):
    return f"{number} {word}" + ("" if number == 1 else "s")


def first_start_text(value):
    return f"{value.hour % 12 or 12}:{value.minute:02d} {'AM' if value.hour < 12 else 'PM'}"


async def create_morning_alerts(db, now, *, dry_run=False):
    settings = get_settings()
    candidates = await db.scalars(select(Merchant).where(
        Merchant.is_active.is_(True), Merchant.onboarding_status == "complete",
        Merchant.morning_message_hour.is_not(None), Merchant.is_demo_store.is_(False),
    ).order_by(Merchant.id))
    count = 0
    for merchant in candidates:
        local = now.astimezone(ZoneInfo(merchant.timezone))
        start = merchant.morning_message_hour
        if not start <= local.hour < start + 2 or billing_summary(merchant, now)["locked"]:
            continue
        day = local.date()
        key = f"day:{merchant.id}:{day}"
        if await db.scalar(select(MessageLog.id).where(
            MessageLog.merchant_id == merchant.id, MessageLog.dedupe_key == key,
        )):
            continue
        visits, first = (await db.execute(select(
            func.count(Booking.id), func.min(Booking.start_time),
        ).where(Booking.merchant_id == merchant.id, Booking.booking_date == day,
                Booking.batch_schedule_id.is_(None),
                Booking.booking_status.in_(("CONFIRMED", "COMPLETED", "PAYMENT_UNDER_REVIEW")),
        ))).one()
        classes = await daily_sessions(db, merchant.id, day)
        waiting, plan_waiting = (await db.execute(select(
            select(func.count(Booking.id)).where(
                Booking.merchant_id == merchant.id,
                Booking.booking_status == "PAYMENT_UNDER_REVIEW",
                Booking.advance_status == "CLAIMED",
            ).scalar_subquery(),
            select(func.count(PlanDue.id)).where(
                PlanDue.merchant_id == merchant.id, PlanDue.status == "CLAIMED",
            ).scalar_subquery(),
        ))).one()
        waiting += plan_waiting
        if not (visits or classes or waiting):
            continue
        if dry_run:
            count += 1
            continue
        booked = ", ".join(
            value for value in (count_phrase(visits, "visit") if visits else "",
                                f"{len(classes)} {'class' if len(classes) == 1 else 'classes'}"
                                if classes else "") if value
        )
        parts = [booked] if booked else []
        if waiting:
            parts.append(f"{count_phrase(waiting, 'payment')} to check")
        times = ([first] if first is not None else []) + [item.start_time for item in classes]
        first_label = first_start_text(min(times)) if times else None
        summary = f"Good morning. Today at {one_line(merchant.business_name)}: {', '.join(parts)}."
        if first_label:
            summary += f" First: {first_label}."
        label = f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"
        sent = await queue_owner_alert(
            db, merchant, OWNER_DAY, key, now, "/dashboard", "Today",
            template=settings.whatsapp_owner_day_template,
            payload={"parameters": [label, booked or "None", str(waiting), first_label or "None"]},
            email_prefix=summary,
        )
        count += int(sent is not None)
    return count


def reminder_delivery_time(now, timezone):
    local = now.astimezone(ZoneInfo(timezone))
    if time(8) <= local.time() < time(21):
        return now
    day = local.date() + timedelta(days=int(local.time() >= time(21)))
    return datetime.combine(day, time(8), local.tzinfo).astimezone(UTC)


def reminder_unanswered(booking, timezone, now):
    return (
        booking is not None
        and booking.booking_status == "PAYMENT_UNDER_REVIEW"
        and booking.advance_status == "CLAIMED"
        and local_datetime(booking.booking_date, booking.start_time, timezone) > now
    )


def reminder_step(claimed, first, second, now):
    if claimed is None or second is not None or now < claimed + timedelta(minutes=30):
        return None
    if first is None:
        return 1
    if now >= max(claimed + timedelta(hours=3), first + timedelta(minutes=150)):
        return 2
    return None


def reminder_key(booking_id, step):
    return f"payment-reminder:{booking_id}:{step}"


def reminder_history():
    return tuple(
        select(MessageLog.created_at).where(
            MessageLog.merchant_id == Booking.merchant_id,
            MessageLog.booking_id == Booking.id, MessageLog.kind == REMINDER,
            MessageLog.dedupe_key == ("payment-reminder:" + Booking.id.cast(
                MessageLog.dedupe_key.type
            ) + f":{step}"),
        ).correlate(Booking).scalar_subquery()
        for step in (1, 2)
    )


async def create_payment_reminders(db, now, *, dry_run=False):
    first, second = reminder_history()
    candidates = (await db.execute(
        select(Booking, Merchant.timezone, first, second)
        .join(Merchant, Merchant.id == Booking.merchant_id)
        .where(
            Booking.booking_status == "PAYMENT_UNDER_REVIEW", Booking.advance_status == "CLAIMED",
            Booking.payment_claimed_at <= now - timedelta(minutes=30),
            Booking.booking_date >= now.date() - timedelta(days=1),
            second.is_(None),
            Merchant.is_demo_store.is_(False),
        )
        .order_by(Booking.merchant_id, Booking.id)
    )).all()
    created = 0
    locked_merchant = None
    for booking, timezone, first_at, second_at in candidates:
        step = reminder_step(booking.payment_claimed_at, first_at, second_at, now)
        if (
            not step or reminder_delivery_time(now, timezone) != now
            or not reminder_unanswered(booking, timezone, now)
        ):
            continue
        if dry_run:
            created += 1
            continue
        if locked_merchant is None or locked_merchant.id != booking.merchant_id:
            locked_merchant = await db.scalar(
                select(Merchant)
                .where(Merchant.id == booking.merchant_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        if locked_merchant is None or reminder_delivery_time(now, locked_merchant.timezone) != now:
            continue
        row = (await db.execute(
            select(Booking, first, second)
            .where(Booking.id == booking.id, Booking.merchant_id == booking.merchant_id)
            .with_for_update(of=Booking)
            .execution_options(populate_existing=True)
        )).one_or_none()
        if row is None:
            continue
        booking, first_at, second_at = row
        step = reminder_step(booking.payment_claimed_at, first_at, second_at, now)
        if step and reminder_unanswered(booking, locked_merchant.timezone, now):
            queued = await queue_booking_alert(
                db, booking, REMINDER, reminder_key(booking.id, step), now,
            )
            created += int(queued is not None)
    return created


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
        return "skipped"
    try:
        now = utc_now()
        async with SessionLocal() as db, db.begin():
            timezone = await db.scalar(
                select(Merchant.timezone).join(MessageLog, MessageLog.merchant_id == Merchant.id)
                .where(MessageLog.id == alert_id, MessageLog.kind == REMINDER, *can_claim(now))
            )
            if timezone and reminder_delivery_time(now, timezone) != now:
                await db.execute(update(MessageLog).where(
                    MessageLog.id == alert_id, *can_claim(now)
                ).values(next_attempt_at=reminder_delivery_time(now, timezone)))
                return "skipped"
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
            merchant is None or not reminder_unanswered(booking, merchant.timezone, now)
        ):
            result = SendResult(False, error_code="resolved")
        elif (alert.template_name == "email-only" or alert.kind == LEGACY_PLAN_CHECK
              or (alert.kind == OWNER_DAY and not get_settings().owner_day_whatsapp_enabled)):
            result = SendResult(False, error_code="email_only")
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
        email = (alert.payload or {}).get("email")
        if values["status"] != "queued" and result.error_code != "resolved" and email:
            values["payload"] = {"email": email}
        if alert.kind == REMINDER and merchant and values["next_attempt_at"] is not None:
            values["next_attempt_at"] = reminder_delivery_time(
                values["next_attempt_at"], merchant.timezone
            )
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
        return "error"


def fallback_eligible(now):
    return (
        MessageLog.kind.is_not(None), MessageLog.status == "failed",
        MessageLog.email_sent_at.is_(None), MessageLog.error_code.is_distinct_from("resolved"),
        MessageLog.created_at > now - FALLBACK_AGE,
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
            if alert.kind == REMINDER and merchant:
                booking = await db.scalar(select(Booking).where(
                    Booking.id == alert.booking_id, Booking.merchant_id == alert.merchant_id
                ))
                if not reminder_unanswered(booking, merchant.timezone, now):
                    alert.error_code = "resolved"
                    alert.locked_until = None
                    return None
                if reminder_delivery_time(now, merchant.timezone) != now:
                    alert.locked_until = None
                    return None
            recipient = merchant.email if merchant is not None else None
            brand = one_line(merchant.business_name) if merchant is not None else ""
            email = (alert.payload or {}).get("email") or {}
            label = email.get("label") or LABELS[alert.kind]
            base = get_settings().public_dashboard_url.rstrip("/")
            if email.get("path"):
                url, subject = base + email["path"], email["subject"]
            elif alert.kind in {PLAN_CHECK, LEGACY_PLAN_CHECK}:
                plan_id = UUID(alert.dedupe_key.rsplit(":", 1)[1])
                url, subject = f"{base}/dashboard/plans/{plan_id}", "plan"
            else:
                url, subject = booking_url(get_settings(), alert.booking_id), "booking"
            prefix = email.get("prefix") or f"{label} at {brand}."
        accepted = False
        try:
            if recipient:
                action = "Open Today" if subject == "Today" else f"Open the {subject}"
                text = f"{prefix} {action}: {url}"
                accepted = await send_email(
                    recipient, f"typein: {label}", f"<p>{escape(text)}</p>", text,
                    idempotency_key=f"owner-alert/{alert_id}", max_attempts=3,
                )
        finally:
            async with SessionLocal() as db, db.begin():
                await db.execute(update(MessageLog).where(
                    MessageLog.id == alert_id, MessageLog.locked_until == lease,
                    MessageLog.email_sent_at.is_(None),
                ).values(
                    locked_until=None, email_sent_at=utc_now() if accepted else None,
                    **({"payload": None} if accepted else {}),
                ))
        return accepted
    except Exception:
        logger.warning("Owner alert email could not complete")
        return False
