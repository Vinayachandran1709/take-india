"""Partner links: which creator sent a business, and what is told to ReferralRocket.

Only the email address, the creator's code and the amount paid are sent, and only for a
business that signed up through a partner link.
"""

import logging
import re
import uuid
import zlib
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import and_, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.models import AffiliateDelivery, BillingPayment, Merchant
from app.services.billing_service import RAZORPAY_API
from app.services.email_service import send_email

CODE = re.compile(r"[A-Za-z0-9_-]{1,64}")
KEPT_FOR = timedelta(days=60)
MAX_ATTEMPTS = 12
REFUND_WINDOW = timedelta(days=180)
OWN_SIGN_UP = "check: own sign-up"
# The answer was lost, so ReferralRocket may have saved the call.
UNKNOWN = "outcome_unknown"
WAITING = "waiting_for_sign_up"
WAITING_TOO_LONG = timedelta(days=3)
# Its lookup address holds the email, which must not reach a log.
logging.getLogger("httpx").setLevel(logging.WARNING)


class AffiliateDeliveryFailed(Exception):
    """Carries no details: the read-only partner numbers show the count."""


def signup_values(code, captured, now):
    """The columns for a new business. Anything wrong or expired is ignored."""
    if not get_settings().affiliate_tracking_enabled:
        return {}
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return {}
    when = now
    if captured is not None:
        if isinstance(captured, bool) or not isinstance(captured, int):
            return {}
        try:
            when = min(datetime.fromtimestamp(captured, UTC), now)
        except (OverflowError, OSError, ValueError):
            return {}
    if when <= now - KEPT_FOR:
        return {}
    return {"referral_code": code, "referral_captured_at": when}


async def _queue(db, merchant, kind, key, now, **values):
    # Unit tests pass a merchant without these columns.
    if not getattr(merchant, "referral_code", None) or merchant.is_demo_store:
        return
    await db.execute(insert(AffiliateDelivery).values(
        id=uuid.uuid4(), merchant_id=merchant.id, kind=kind, unique_key=key,
        next_attempt_at=now, **values,
    ).on_conflict_do_nothing(index_elements=["unique_key"]))


async def queue_signup(db, merchant, now):
    await _queue(db, merchant, "signup", f"signup:{merchant.id}", now)


async def queue_sale(db, merchant, payment_id, amount_paise, now):
    """Call once for each new captured subscription payment, in the same transaction."""
    if not getattr(merchant, "referral_code", None):
        return
    key = f"sale-first:{merchant.id}"
    if get_settings().affiliate_commission_mode == "every_payment" and await db.scalar(
        select(AffiliateDelivery.id).where(AffiliateDelivery.unique_key == key)
    ):
        key = f"sale:{payment_id}"
    await _queue(db, merchant, "sale", key, now, amount_paise=amount_paise, payment_id=payment_id)


def ready(settings):
    return bool(settings.affiliate_tracking_enabled and settings.affiliate_campaign_id
                and settings.affiliate_api_key)


def due(now):
    """A sale waits until its sign-up is known to ReferralRocket."""
    signup = aliased(AffiliateDelivery)
    return (
        AffiliateDelivery.status == "queued", AffiliateDelivery.next_attempt_at <= now,
        or_(AffiliateDelivery.kind == "signup", exists().where(and_(
            signup.merchant_id == AffiliateDelivery.merchant_id,
            signup.kind == "signup", signup.status == "sent",
        ))),
    )


async def _participant(client, campaign, email):
    """What ReferralRocket knows about this email address, or None when it does not say."""
    try:
        answer = await client.get("/getParticipant", params={"id": campaign, "email": email})
        found = answer.json() if answer.is_success else None
    except (httpx.RequestError, ValueError):
        return None
    if not isinstance(found, dict) or str(found.get("email", "")).lower() != email.lower():
        return None
    return found


async def _call(client, path, body):
    """Return (result, error): result is sent, retry or failed."""
    try:
        answer = await client.post(path, json=body)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        return "retry", "not_reached"
    except httpx.RequestError:
        return "retry", UNKNOWN
    if answer.is_success:
        return "sent", None
    if answer.status_code >= 500:
        return "retry", UNKNOWN
    if answer.status_code in (401, 403, 408, 425, 429):
        return "retry", f"http_{answer.status_code}"
    return "failed", f"http_{answer.status_code}"


async def _report(client, campaign, row, merchant):
    """Send one row. Returns (result, error, own_sign_up)."""
    email, code = merchant.email, merchant.referral_code
    unsure = row.error_code == UNKNOWN
    if row.kind == "signup":
        known = await _participant(client, campaign, email) or {}
        own = known.get("referralCode") == code
        if unsure and known.get("referredByCode") == code:
            return "sent", None, own
        result = await _call(client, "/addParticipant", {
            "id": campaign, "email": email, "referredByCode": code,
        })
        return *result, own
    if unsure:
        # A second call may pay a creator twice, so look first.
        if not row.unique_key.startswith("sale-first:"):
            return "failed", UNKNOWN, False
        known = await _participant(client, campaign, email)
        if known is None or not isinstance(known.get("rewardEventCompleted"), bool):
            return "retry", UNKNOWN, False
        if known["rewardEventCompleted"]:
            return "sent", None, False
    result = await _call(client, "/qualifyParticipant", {
        "id": campaign, "email": email, "amountPaid": f"{row.amount_paise / 100:.2f}",
    })
    return *result, False


async def _take_due(sessions, now):
    # Taking a row moves its next attempt first, so two jobs never send it together.
    async with sessions() as db, db.begin():
        rows = list(await db.scalars(
            select(AffiliateDelivery).where(*due(now))
            .order_by(AffiliateDelivery.created_at, AffiliateDelivery.id)
            .limit(50).with_for_update(skip_locked=True)
        ))
        for row in rows:
            row.attempts += 1
            row.next_attempt_at = now + min(
                timedelta(minutes=10) * 2 ** (row.attempts - 1), timedelta(hours=12))
        return [row.id for row in rows]


async def _send_one(sessions, client, campaign, identifier, now):
    async with sessions() as db, db.begin():
        row = await db.get(AffiliateDelivery, identifier, with_for_update=True)
        merchant = row and await db.get(Merchant, row.merchant_id)
        if row is None or row.status != "queued" or not merchant.referral_code:
            return None
        db.expunge(row)
        # If the job stops during the call, the answer counts as lost.
        held = await db.get(AffiliateDelivery, identifier)
        held.error_code = UNKNOWN
    result, error, own = await _report(client, campaign, row, merchant)
    if result == "retry" and row.attempts >= MAX_ATTEMPTS:
        result = "failed"
    async with sessions() as db, db.begin():
        account = await db.get(Merchant, merchant.id, with_for_update=True)
        saved = await db.get(AffiliateDelivery, identifier, with_for_update=True)
        if account is None or saved is None:
            return result
        if own and account.referral_code:
            account.referral_note = OWN_SIGN_UP
        saved.error_code = error
        if result != "retry":
            saved.status = result
        if result == "sent":
            saved.sent_at = now
    return result


async def deliver_due(sessions, now, transport=None):
    settings = get_settings()
    counts = dict.fromkeys(("sent", "retry", "failed"), 0)
    if not ready(settings):
        return counts
    identifiers = await _take_due(sessions, now)
    async with httpx.AsyncClient(
        base_url=settings.affiliate_api_url, timeout=httpx.Timeout(10.0), transport=transport,
        headers={"x-api-key": settings.affiliate_api_key.get_secret_value()},
    ) as client:
        for identifier in identifiers:
            result = await _send_one(
                sessions, client, settings.affiliate_campaign_id, identifier, now)
            if result:
                counts[result] += 1
    return counts


async def sales_held_up(sessions, now):
    """Mark sales whose sign-up was never sent. Each sale counts once and stays in the queue."""
    async with sessions() as db, db.begin():
        return (await db.execute(update(AffiliateDelivery).where(
            AffiliateDelivery.kind == "sale", AffiliateDelivery.status == "queued",
            AffiliateDelivery.attempts == 0, AffiliateDelivery.error_code.is_(None),
            AffiliateDelivery.created_at < now - WAITING_TOO_LONG,
        ).values(error_code=WAITING).execution_options(synchronize_session=False))).rowcount


async def _refunded(client, payment_id):
    try:
        answer = await client.get(f"/payments/{payment_id}")
        payment = answer.json() if answer.is_success else None
    except (httpx.RequestError, ValueError):
        return None
    if not isinstance(payment, dict) or payment.get("id") != payment_id:
        return None
    return bool(payment.get("amount_refunded")) or payment.get("status") == "refunded"


async def _tell_founder(recipient, row, slug, code):
    text = (f"The subscription payment {row.payment_id} of Rs {row.amount_paise / 100:,.2f} from "
            f"the business {slug} was returned, fully or in part. It came through the partner "
            f"code {code}. Open ReferralRocket and cancel the commission for it, if one is shown.")
    return await send_email(
        recipient, "Partner sale refunded: check the commission", f"<p>{text}</p>", text,
        idempotency_key=f"affiliate-refund/{row.id}", max_attempts=3)


async def check_refunds(sessions, now, transport=None):
    """ReferralRocket has no call to take a sale back, so the founder gets an email.

    Each payment of the last 180 days is read at Razorpay once a day. Nothing is changed there.
    """
    settings = get_settings()
    if not (ready(settings) and settings.razorpay_key_id and settings.razorpay_key_secret
            and settings.affiliate_alert_email):
        return "not_set"
    async with sessions() as db:
        rows = (await db.execute(
            select(AffiliateDelivery, Merchant.slug, Merchant.referral_code)
            .join(Merchant, Merchant.id == AffiliateDelivery.merchant_id)
            .where(AffiliateDelivery.kind == "sale",
                   AffiliateDelivery.refund_noticed_at.is_(None),
                   AffiliateDelivery.created_at > now - REFUND_WINDOW,
                   or_(AffiliateDelivery.refund_checked_at.is_(None),
                       AffiliateDelivery.refund_checked_at < now - timedelta(hours=23)))
            .order_by(AffiliateDelivery.refund_checked_at.asc().nulls_first()).limit(20)
        )).all()
    noticed = 0
    async with httpx.AsyncClient(
        base_url=RAZORPAY_API, timeout=httpx.Timeout(10.0), transport=transport,
        auth=(settings.razorpay_key_id, settings.razorpay_key_secret.get_secret_value()),
    ) as client:
        for row, slug, code in rows:
            refunded = await _refunded(client, row.payment_id)
            told = bool(refunded) and await _tell_founder(
                settings.affiliate_alert_email, row, slug, code)
            async with sessions() as db, db.begin():
                saved = await db.get(AffiliateDelivery, row.id, with_for_update=True)
                if saved is None:
                    continue
                if refunded and saved.status == "queued":
                    saved.status = "cancelled"
                if told:
                    saved.refund_noticed_at = now
                    noticed += 1
                if told or not refunded:
                    # Also after no answer, so one payment cannot hold up the others.
                    saved.refund_checked_at = now
    return noticed


def _reads_now(payment_id, now):
    """Spread the payments over the day: each one has its own 10 minutes."""
    return zlib.crc32(payment_id.encode()) % 144 == (now.hour * 60 + now.minute) // 10


async def save_refunds(sessions, now, transport=None):
    """Mark returned subscription payments, so they earn no commission in the partner numbers.

    Each captured payment of a partner business is read at Razorpay once a day, for 180 days.
    """
    settings = get_settings()
    if not (ready(settings) and settings.razorpay_key_id and settings.razorpay_key_secret):
        return "not_set"
    async with sessions() as db:
        payments = [payment for payment in await db.scalars(
            select(BillingPayment.razorpay_payment_id)
            .join(Merchant, Merchant.id == BillingPayment.merchant_id)
            .where(Merchant.referral_code.is_not(None), Merchant.is_demo_store.is_(False),
                   BillingPayment.status == "captured",
                   BillingPayment.created_at > now - REFUND_WINDOW)
        ) if _reads_now(payment, now)]
    saved = 0
    async with httpx.AsyncClient(
        base_url=RAZORPAY_API, timeout=httpx.Timeout(10.0), transport=transport,
        auth=(settings.razorpay_key_id, settings.razorpay_key_secret.get_secret_value()),
    ) as client:
        for payment in payments:
            if not await _refunded(client, payment):
                continue
            async with sessions() as db, db.begin():
                saved += (await db.execute(update(BillingPayment).where(
                    BillingPayment.razorpay_payment_id == payment,
                    BillingPayment.status == "captured",
                ).values(status="refunded"))).rowcount
    return saved
