"""Automatic customer messages from the owner's own connected number.

queue_* saves the message in the transaction of the event. send_customer_message sends it after
the commit, and the 10-minute job tries again. Without a ready connection nothing is queued and
the owner's one-tap draft is the message.
"""

import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.clock import utc_now
from app.core.database import SessionLocal
from app.core.management_token import new_management_token
from app.models import (
    Booking,
    BookingManagementLink,
    ClientPlan,
    Customer,
    CustomerMessage,
    CustomerMessageTask,
    Merchant,
    Person,
    PlanDue,
    PlanLink,
    Service,
    WhatsAppConnection,
)
from app.services.availability_service import local_datetime
from app.services.billing_service import billing_summary
from app.services.consents import message_consent
from app.services.display import (
    date_text,
    first_name,
    rupee_text,
    service_words,
    when_text,
)
from app.services.features import customer_messages_allowed, customer_messages_configured
from app.services.payment_policy import can_retain
from app.services.payments.security import decrypt
from app.services.whatsapp_account import (
    PAYMENT_MISSING,
    approved,
    digits,
    in_order,
    lose_token,
    message_id,
    message_payload,
    own_connection,
    send_message,
)

RETRY_MINUTES = (1, 5, 30, 120, 360)
CLAIM = timedelta(minutes=3)
OLDEST = timedelta(hours=24)
# The draft that says the same as an automatic message.
DRAFTS = {
    "CONFIRMED": ("CONFIRMED",), "MOVED": ("MOVED",),
    "NOT_CONFIRMED": ("PAYMENT_NOT_RECEIVED",),
    "CANCELLED": ("CANCELLED_BY_BUSINESS", "CANCELLED_AS_ASKED"), "RECEIVED": (),
}
NOT_SENT = ("SKIPPED", "FAILED")
KIND_OF_DRAFT = {draft: kind for kind, drafts in DRAFTS.items() for draft in drafts}
RANK = {"QUEUED": 0, "SENDING": 0, "UNKNOWN": 0, "SENT": 1, "FAILED": 2, "DELIVERED": 3, "READ": 4}


def sending_allowed(merchant, now):
    return bool(merchant.is_active and customer_messages_allowed(merchant)
                and not billing_summary(merchant, now)["locked"])


async def _queue(db, merchant_id, customer_id, kind, key, now, **subject):
    if not customer_messages_configured():
        return None
    connected = await db.scalar(select(WhatsAppConnection.id).where(
        WhatsAppConnection.merchant_id == merchant_id, WhatsAppConnection.status == "READY",
        WhatsAppConnection.needs_payment.is_(False),
    ))
    if connected is None:
        return None
    merchant = await db.get(Merchant, merchant_id)
    customer = await db.scalar(select(Customer).where(
        Customer.id == customer_id, Customer.merchant_id == merchant_id,
    ))
    if not sending_allowed(merchant, now) or customer is None or not message_consent(customer):
        return None
    saved = await db.scalar(insert(CustomerMessage).values(
        id=uuid.uuid4(), merchant_id=merchant_id, customer_id=customer_id, kind=kind,
        unique_key=key, status="QUEUED", next_attempt_at=now, created_at=now, **subject,
    ).on_conflict_do_nothing(index_elements=["unique_key"]).returning(CustomerMessage.id))
    if saved is None:
        # The same event again, for example a second tap.
        return await db.scalar(select(CustomerMessage.id).where(
            CustomerMessage.unique_key == key, CustomerMessage.status.not_in(NOT_SENT)))
    db.info.setdefault("customer_messages", []).append(saved)
    return saved


async def queue_booking_message(db, booking, kind, now, *, visits=1):
    """The caller commits. A second save of the same event finds the same key."""
    key = f"booking:{booking.id}:{kind}"
    if kind == "MOVED":
        key += f":{now.isoformat()}"
    await _queue(db, booking.merchant_id, booking.customer_id, kind, key, now,
                 booking_id=booking.id, visits=visits)


async def queue_plan_message(db, plan, kind, event, now):
    """Returns the id of the saved message, or None when the owner sends it."""
    return await _queue(
        db, plan.merchant_id, plan.customer_id, kind, f"plan:{plan.id}:{kind}:{event}", now,
        client_plan_id=plan.id)


async def send_queued(identifiers):
    """A background task of the request. The list is filled while the request runs."""
    for identifier in identifiers:
        await send_customer_message(identifier)


def booking_details(kind, booking, merchant, visits):
    from app.services.customer_messages import money_text, refund_text

    when = when_text(booking.booking_date, booking.start_time)
    amount = rupee_text(booking.amount_to_pay)
    if kind == "RECEIVED":
        return f"It is for {when}. We will check your payment of {amount}."
    if kind == "NOT_CONFIRMED":
        return f"It was for {when}. The amount was {amount}."
    if kind == "CANCELLED":
        refund = refund_text(booking, can_retain(
            booking, merchant.timezone, include_pending_claim=True))
        first = (f"{visits} visits are cancelled, the first one on {when}." if visits > 1
                 else f"It was on {when}.")
        return f"{first} {refund}".strip()
    if kind == "MOVED":
        return f"The new time is {when}. {money_text(booking)}".strip()
    first = f"The first of {visits} visits is on {when}." if visits > 1 else f"It is on {when}."
    return f"{first} {money_text(booking)}".strip()


async def plan_details(db, kind, plan, merchant, now):
    from app.services.plans import plan_capacity

    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    due = await db.scalar(select(PlanDue).where(
        PlanDue.client_plan_id == plan.id, PlanDue.merchant_id == merchant.id,
    ).order_by(PlanDue.created_at.desc(), PlanDue.id).limit(1))
    starts = f"It starts on {date_text(plan.starts_on, today)}."
    if kind == "RECEIVED":
        claimed = due is not None and due.status == "CLAIMED"
        return f"We will check your payment of {rupee_text(due.amount)}." if claimed else starts
    if kind == "NOT_CONFIRMED":
        return f"The amount was {rupee_text(due.amount if due else plan.price)}."
    if kind == "CANCELLED":
        return f"The start was {date_text(plan.starts_on, today)}."
    if plan.paid_till:
        return f"It is paid till {date_text(plan.paid_till, today)}."
    left, _ = await plan_capacity(db, plan, merchant, now)
    if left is not None and plan.ends_on:
        words = "1 session is left" if left == 1 else f"{left} sessions are left"
        return f"{words[0].upper()}{words[1:]}, to use by {date_text(plan.ends_on, today)}."
    return starts


def booking_fits(kind, booking, merchant, now):
    """The message must still be true at the moment of sending."""
    status = str(getattr(booking.booking_status, "value", booking.booking_status))
    if kind == "CANCELLED":
        return status == "CANCELLED"
    if kind == "NOT_CONFIRMED":
        return booking.advance_status == "NOT_RECEIVED"
    ahead = local_datetime(booking.booking_date, booking.start_time, merchant.timezone) > now
    return ahead and status == (
        "PAYMENT_UNDER_REVIEW" if kind == "RECEIVED" else "CONFIRMED")


def plan_fits(kind, plan):
    return plan.status in {
        "CONFIRMED": {"ACTIVE"}, "RECEIVED": {"REQUESTED", "ACTIVE"},
        "NOT_CONFIRMED": {"REQUESTED", "DECLINED", "ACTIVE"}, "CANCELLED": {"DECLINED"},
    }.get(kind, set())


def _same_subject(row):
    return (CustomerMessage.booking_id == row.booking_id if row.booking_id
            else CustomerMessage.client_plan_id == row.client_plan_id)


def finish(row, status, error=None):
    row.status, row.error_code = status, error
    row.next_attempt_at = row.locked_until = None


async def _reason_to_skip(db, row, connection, merchant, customer, now):
    if connection is None or connection.status != "READY" or connection.needs_payment:
        return "not_connected"
    if merchant is None or not sending_allowed(merchant, now):
        return "not_allowed"
    if customer is None or not message_consent(customer):
        return "no_permission"
    if digits(customer.phone_number) == digits(connection.display_phone):
        return "own_number"
    if not approved(connection, row.kind):
        return "template"
    if now - row.created_at > OLDEST:
        return "too_late"
    newer = await db.scalar(select(CustomerMessage.id).where(
        _same_subject(row), CustomerMessage.id != row.id,
        CustomerMessage.created_at > row.created_at,
    ).limit(1))
    if newer:
        return "newer"
    if row.booking_id and DRAFTS[row.kind] and await db.scalar(select(CustomerMessageTask.id).where(
        CustomerMessageTask.booking_id == row.booking_id,
        CustomerMessageTask.merchant_id == row.merchant_id,
        CustomerMessageTask.kind.in_(DRAFTS[row.kind]),
        CustomerMessageTask.status.in_(("OPENED", "DISMISSED")),
        CustomerMessageTask.closed_at >= row.created_at,
    ).limit(1)):
        return "owner_did_it"
    return None


async def _words(db, row, merchant, customer, now):
    """What the message is about: the words, the details and the saved name of the person."""
    if row.client_plan_id:
        plan = await db.scalar(select(ClientPlan).where(
            ClientPlan.id == row.client_plan_id, ClientPlan.merchant_id == row.merchant_id,
        ))
        if plan is None or not plan_fits(row.kind, plan):
            return None
        subject = "plan" if service_words(merchant, "") == "visit" else plan.name
        person_id, name = plan.person_id, customer.full_name
        details = await plan_details(db, row.kind, plan, merchant, now)
    else:
        booking, title = (await db.execute(select(Booking, Service.title).join(
            Service, and_(Service.id == Booking.service_id,
                          Service.merchant_id == Booking.merchant_id),
        ).where(Booking.id == row.booking_id, Booking.merchant_id == row.merchant_id))).one()
        if not booking_fits(row.kind, booking, merchant, now):
            return None
        subject = service_words(merchant, booking.service_title or title)
        person_id = booking.person_id
        name = booking.customer_display_name or customer.full_name
        details = booking_details(row.kind, booking, merchant, row.visits)
    person = await db.scalar(select(Person.name).where(
        Person.id == person_id, Person.merchant_id == row.merchant_id,
        Person.customer_id == customer.id,
    )) if person_id else None
    if person and person.casefold() != name.casefold():
        subject += f" for {person}"
    return first_name(name) or "there", subject, details


def _button(db, row, merchant):
    """The private link exists only from now on, and only its hash is saved."""
    if row.kind in {"NOT_CONFIRMED", "CANCELLED"}:
        return f"s-{merchant.slug}", None
    token, digest = new_management_token()
    if row.booking_id:
        db.add(BookingManagementLink(
            token_hash=digest, booking_id=row.booking_id, merchant_id=row.merchant_id))
        return f"b-{token}", digest
    db.add(PlanLink(
        token_hash=digest, client_plan_id=row.client_plan_id, merchant_id=row.merchant_id))
    return f"p-{token}", digest


async def _claim(db, identifier, now):
    row = await db.scalar(select(CustomerMessage).where(
        CustomerMessage.id == identifier, CustomerMessage.status == "QUEUED",
        CustomerMessage.next_attempt_at <= now,
    ).with_for_update(skip_locked=True))
    if row is None:
        return None
    connection = await own_connection(db, row.merchant_id)
    merchant = await db.get(Merchant, row.merchant_id)
    customer = await db.scalar(select(Customer).where(
        Customer.id == row.customer_id, Customer.merchant_id == row.merchant_id,
    ))
    if reason := await _reason_to_skip(db, row, connection, merchant, customer, now):
        finish(row, "SKIPPED", reason)
        return None
    if await db.scalar(select(CustomerMessage.id).where(
        _same_subject(row), CustomerMessage.status == "SENDING",
    ).limit(1)):
        row.next_attempt_at = now + timedelta(minutes=1)
        return None
    words = await _words(db, row, merchant, customer, now)
    if words is None:
        finish(row, "SKIPPED", "changed")
        return None
    name, subject, details = words
    code, digest = _button(db, row, merchant)
    row.status, row.next_attempt_at, row.locked_until = "SENDING", None, now + CLAIM
    row.attempts += 1
    payload = message_payload(
        row.kind, customer.phone_number,
        in_order(row.kind, name, subject, merchant.business_name, details), code, row.id,
    )
    return connection.phone_number_id, decrypt(connection.token_encrypted), payload, digest


def _drafts_of(row, booking):
    """The draft of this visit, or of every visit that the one message was about."""
    visits = Booking.id == booking.id
    if row.visits > 1 and booking.series_id and row.kind == "CONFIRMED":
        visits = Booking.series_id == booking.series_id
    elif row.visits > 1 and booking.client_plan_id:
        visits = and_(Booking.client_plan_id == booking.client_plan_id,
                      Booking.cancelled_at == booking.cancelled_at)
    return and_(
        CustomerMessageTask.merchant_id == row.merchant_id,
        CustomerMessageTask.kind.in_(DRAFTS[row.kind]),
        CustomerMessageTask.booking_id.in_(
            select(Booking.id).where(visits, Booking.merchant_id == row.merchant_id)),
    )


async def set_drafts(db, row, *, sent, now):
    """An accepted message closes its draft. A message that failed later opens it again."""
    booking = await db.get(Booking, row.booking_id) if row.booking_id else None
    if booking is None or not DRAFTS[row.kind]:
        return
    mine = _drafts_of(row, booking)
    if sent:
        await db.execute(update(CustomerMessageTask).where(
            mine, CustomerMessageTask.status == "PENDING",
        ).values(status="SENT", closed_at=now))
        return
    later = CustomerMessageTask.__table__.alias()
    await db.execute(update(CustomerMessageTask).where(
        mine, CustomerMessageTask.status == "SENT",
        ~select(later.c.id).where(
            later.c.booking_id == CustomerMessageTask.booking_id,
            later.c.id != CustomerMessageTask.id,
            or_(later.c.status == "PENDING",
                later.c.created_at > CustomerMessageTask.created_at),
        ).correlate(CustomerMessageTask).exists(),
    ).values(status="PENDING", closed_at=None))


async def _record(db, identifier, merchant_id, token, digest, answer, now):
    if answer.token_ended:
        await lose_token(db, merchant_id, token, now)
    elif answer.code == PAYMENT_MISSING:
        connection = await own_connection(db, merchant_id, lock=True)
        if connection is not None and connection.status == "READY":
            connection.needs_payment = True
    row = await db.scalar(select(CustomerMessage).where(
        CustomerMessage.id == identifier).with_for_update())
    if digest and answer.outcome in {"retry", "rejected"}:
        for model in (BookingManagementLink, PlanLink):
            await db.execute(delete(model).where(model.token_hash == digest))
    # A fast delivery report may already have moved this row on.
    if row is None or row.status != "SENDING":
        return
    row.locked_until = None
    if answer.ok:
        finish(row, "SENT")
        row.provider_message_id, row.sent_at = message_id(answer), now
        await set_drafts(db, row, sent=True, now=now)
    elif answer.outcome == "retry" and row.attempts <= len(RETRY_MINUTES):
        row.status, row.error_code = "QUEUED", answer.error
        row.next_attempt_at = now + timedelta(minutes=RETRY_MINUTES[row.attempts - 1])
    else:
        finish(row, "UNKNOWN" if answer.outcome == "unknown" else "FAILED", answer.error)


async def send_customer_message(identifier):
    async with SessionLocal() as db, db.begin():
        claimed = await _claim(db, identifier, utc_now())
        merchant_id = await db.scalar(select(CustomerMessage.merchant_id).where(
            CustomerMessage.id == identifier))
    if claimed is None:
        return
    phone_number_id, token, payload, digest = claimed
    answer = await send_message(phone_number_id, token, payload)
    async with SessionLocal() as db, db.begin():
        await _record(db, identifier, merchant_id, token, digest, answer, utc_now())


async def last_message(db, booking):
    """For the small line on the booking page."""
    if not customer_messages_configured():
        return None
    row = await db.scalar(select(CustomerMessage).where(
        CustomerMessage.booking_id == booking.id,
        CustomerMessage.merchant_id == booking.merchant_id,
    ).order_by(CustomerMessage.created_at.desc(), CustomerMessage.id).limit(1))
    if row is None:
        return None
    state = {"QUEUED": "SENDING", **dict.fromkeys(NOT_SENT, "NOT_SENT")}
    return {"kind": row.kind, "status": state.get(row.status, row.status),
            "at": row.sent_at or row.created_at}


async def sends_itself(db, booking):
    """True when the owner does not need the draft right after saving a booking."""
    message = await last_message(db, booking)
    return message is not None and message["status"] != "NOT_SENT"


async def clean_up(make_session, now):
    """The process stopped during a call, so Meta may have sent it. Never send it again."""
    async with make_session() as db, db.begin():
        await db.execute(update(CustomerMessage).where(
            CustomerMessage.status == "SENDING", CustomerMessage.locked_until < now,
        ).values(status="UNKNOWN", locked_until=None))


async def due(make_session, now):
    async with make_session() as db:
        return list(await db.scalars(select(CustomerMessage.id).where(
            CustomerMessage.next_attempt_at <= now,
        ).order_by(CustomerMessage.next_attempt_at, CustomerMessage.id).limit(200)))
