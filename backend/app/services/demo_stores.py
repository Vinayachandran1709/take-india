"""Rules for typein's own demo stores.

A demo store never shows payment details, never sends anything, and never keeps what a
visitor typed. A claimed demo payment is accepted by itself after a few seconds.
"""

from datetime import timedelta

from sqlalchemy import select

from app.core.auth_limits import AuthRateLimiter
from app.core.exceptions import AppError
from app.core.waitlist_rate_limit import client_address
from app.models import (
    ClientPlan,
    Merchant,
    Person,
    PlanDue,
)
from app.schemas.api import DEMO_PHONE
from app.services.customer_messages import message_text
from app.services.display import MONTHS, first_name, rupee_text, when_text

DEMO_NAME = "Demo Customer"
ACCEPT_AFTER = timedelta(seconds=4)
OWNER_STATUS = {
    "PENDING_PAYMENT": "Waiting for payment",
    "PAYMENT_UNDER_REVIEW": "Payment to check",
    "CONFIRMED": "Confirmed",
    "CANCELLED": "Cancelled",
    "EXPIRED": "Expired",
    "COMPLETED": "Came",
    "NO_SHOW": "Didn't come",
}
demo_limiter = AuthRateLimiter()


def is_demo(merchant) -> bool:
    return getattr(merchant, "is_demo_store", False) is True


async def limit_demo_visitor(request, merchant):
    """Phone limits do not apply to a shared demo number, so limit each visitor address."""
    if is_demo(merchant):
        await demo_limiter.check(
            f"demo:{client_address(request)}", max_requests=30, window_seconds=3600,
        )


def visitor_details(merchant, payload):
    """Replace everything a visitor typed. The demo number works only in a demo store."""
    if not is_demo(merchant):
        if payload.customer_phone == DEMO_PHONE:
            raise AppError("VALIDATION_ERROR", "Enter a valid phone number", 400)
        return payload
    values = {"customer_name": DEMO_NAME, "customer_phone": DEMO_PHONE}
    if getattr(payload, "customer_note", None):
        values["customer_note"] = None
    if getattr(payload, "for_other_name", None):
        values["for_other_name"] = None
    if getattr(payload, "attendee_names", None):
        values["attendee_names"] = [DEMO_NAME] + [
            f"Demo Guest {number}" for number in range(2, len(payload.attendee_names) + 1)
        ]
    if getattr(payload, "custom_field_responses", None):
        values["custom_field_responses"] = {}
    return payload.model_copy(update=values)


async def demo_person(db, customer, person_id=None):
    """Every demo visit gets its own person, so one visitor never blocks the next one."""
    if person_id is not None:
        return await db.scalar(select(Person).where(
            Person.id == person_id, Person.merchant_id == customer.merchant_id,
            Person.customer_id == customer.id,
        ))
    person = Person(merchant_id=customer.merchant_id, customer_id=customer.id,
                    name=DEMO_NAME, is_active=False)
    db.add(person)
    await db.flush()
    return person


def ready_to_accept(claimed_at, now):
    return claimed_at is not None and now - claimed_at >= ACCEPT_AFTER


async def lock_demo(db, merchant):
    locked = await db.scalar(select(Merchant).where(
        Merchant.id == merchant.id, Merchant.is_demo_store.is_(True),
    ).with_for_update().execution_options(populate_existing=True))
    return locked is not None


async def accept_demo_booking(db, booking, merchant, now) -> bool:
    """True means that the caller must load its rows again."""
    from app.services.payment_receipts import receive_booking_payment

    if (not is_demo(merchant) or booking.booking_status != "PAYMENT_UNDER_REVIEW"
            or not ready_to_accept(booking.payment_claimed_at, now)):
        return False
    if not await lock_demo(db, merchant):
        return False
    await db.refresh(booking, with_for_update=True)
    if booking.booking_status == "PAYMENT_UNDER_REVIEW" and booking.advance_status == "CLAIMED":
        await receive_booking_payment(db, booking, merchant, now, confirms=True)
        await db.commit()
    else:
        # Another page of the same visitor was first. A rollback empties the loaded rows.
        await db.rollback()
    return True


async def accept_demo_plan(db, plan, merchant, now) -> bool:
    """True means that the caller must load its rows again."""
    from app.schemas.plans import PlanReceipt
    from app.services.plans import receive_plan_money

    if not is_demo(merchant):
        return False
    claimed = select(PlanDue).where(
        PlanDue.merchant_id == merchant.id, PlanDue.client_plan_id == plan.id,
        PlanDue.status == "CLAIMED", PlanDue.claimed_at <= now - ACCEPT_AFTER,
    ).order_by(PlanDue.created_at).limit(1)
    if await db.scalar(claimed) is None or not await lock_demo(db, merchant):
        return False
    plan = await db.scalar(select(ClientPlan).where(
        ClientPlan.id == plan.id, ClientPlan.merchant_id == merchant.id,
    ).with_for_update().execution_options(populate_existing=True))
    due = await db.scalar(claimed.with_for_update().execution_options(populate_existing=True))
    if plan is None or due is None:
        await db.rollback()
        return True
    due.status, due.closed_at = "RECEIVED", now
    await receive_plan_money(
        db, plan, merchant, PlanReceipt(amount=due.amount, method="UPI", request_id=due.id), now,
    )
    await db.commit()
    return True


def booking_previews(booking, merchant, service, link, status):
    """Text only. Nothing here can send a message."""
    if not is_demo(merchant):
        return None
    kind = {"CONFIRMED": "CONFIRMED", "CANCELLED": "CANCELLED_AS_ASKED"}.get(status)
    paid = booking.amount_paid
    if booking.is_demo:
        money = "Free trial"
    elif booking.client_plan_id:
        money = "Uses a plan"
    elif paid:
        left = booking.total_amount - paid
        money = f"{rupee_text(paid)} received" + (f", {rupee_text(left)} left" if left else "")
    elif status in {"PENDING_PAYMENT", "PAYMENT_UNDER_REVIEW"}:
        money = f"{rupee_text(booking.amount_to_pay)} to check"
    else:
        money = f"{rupee_text(booking.total_amount)} at the visit"
    return {
        "message": message_text(kind, booking, merchant, service.title, DEMO_NAME, link)
        if kind else None,
        "owner": {
            "title": booking.service_title or service.title,
            "when": when_text(booking.booking_date, booking.start_time),
            "customer": DEMO_NAME + (f" and {booking.seats - 1} more" if booking.seats > 1 else ""),
            "status": OWNER_STATUS.get(str(getattr(status, "value", status)), "Booked"),
            "money": money,
        },
    }


def plan_previews(plan, merchant, link, *, checking):
    if not is_demo(merchant):
        return None
    active = plan.status == "ACTIVE" and not checking
    until = plan.paid_till or plan.ends_on
    till = f"{until.day} {MONTHS[until.month - 1]} {until.year}" if until else ""
    covers = (f"Paid till {till}." if plan.kind == "MONTHLY"
              else f"{plan.sessions_total} sessions to use by {till}.")
    return {
        "message": (
            f"Hi {first_name(DEMO_NAME)}, we received {rupee_text(plan.price)} for your "
            f"{plan.name} at {merchant.business_name}. {covers}\n\nSee your plan: {link}"
        ) if active else None,
        "owner": {
            "title": plan.name,
            "when": f"Starts {plan.starts_on.day} {MONTHS[plan.starts_on.month - 1]}",
            "customer": DEMO_NAME,
            "status": "Active" if active else "Payment to check" if checking else "New request",
            "money": f"{rupee_text(plan.price)} " + ("received" if active else "to check"),
        },
    }

