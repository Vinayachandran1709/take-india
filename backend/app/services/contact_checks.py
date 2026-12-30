"""Owner contact confirmation. No raw codes or links are stored."""

import hashlib
import re
import secrets
from datetime import timedelta
from html import escape

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.core import auth_limits
from app.core.exceptions import AppError
from app.models import ContactCheck, Merchant
from app.services import affiliate
from app.services.email_service import send_email
from app.services.session_service import token_hash

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVALID_EMAIL = "This link is invalid or expired. Request another one from Settings."
INVALID_PHONE = "That code did not work. Open Settings in typein and get a new code."


def alert_phone(merchant):
    return getattr(merchant, "owner_alert_phone", None) or merchant.phone_number


def phone_verified(merchant):
    number = alert_phone(merchant)
    return bool(number and getattr(merchant, "alert_phone_verified", None) == number)


async def invalidate_contact_checks(db, merchant_id, now, channel):
    await db.execute(update(ContactCheck).where(
        ContactCheck.merchant_id == merchant_id,
        ContactCheck.channel == channel,
        ContactCheck.used_at.is_(None),
    ).values(used_at=now))


async def create_phone_check(db, merchant, now):
    await invalidate_contact_checks(db, merchant.id, now, "PHONE")
    expiry = now + timedelta(minutes=15)
    for _ in range(8):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        inserted = await db.scalar(insert(ContactCheck).values(
            merchant_id=merchant.id, channel="PHONE", target=alert_phone(merchant),
            token_hash=token_hash("phone:" + code), expires_at=expiry, created_at=now,
        ).on_conflict_do_nothing(index_elements=[ContactCheck.token_hash]).returning(ContactCheck.id))
        if inserted is not None:
            return code, expiry
    raise AppError("VERIFY_UNAVAILABLE", "WhatsApp verification is not available right now.", 503)


async def send_confirmation_email(email, url, digest):
    subject = "Confirm your email for typein"
    tail = ("This link works once and expires in 24 hours. If you did not create "
            "a typein account, ignore this email.")
    text = f"Confirm this email address to get booking alerts from typein: {url} {tail}"
    html = (f'<p>Confirm this email address to get booking alerts from typein: '
            f'<a href="{escape(url, quote=True)}">Confirm email</a></p><p>{tail}</p>')
    await send_email(email, subject, html, text,
                     idempotency_key=f"contact-email/{digest}", max_attempts=3)


def valid_check(check, now):
    return check is not None and check.used_at is None and check.expires_at > now


async def lock_check(db, lookup, candidate):
    # Merchant then check: issuance and consumption use the same lock order.
    merchant = await db.scalar(select(Merchant).where(
        Merchant.id == candidate.merchant_id, Merchant.is_active.is_(True)
    ).with_for_update().execution_options(populate_existing=True))
    check = None if merchant is None else await db.scalar(
        lookup.where(ContactCheck.merchant_id == merchant.id)
        .with_for_update().execution_options(populate_existing=True)
    )
    return merchant, check


async def consume_email(db, raw, now):
    lookup = select(ContactCheck).where(
        ContactCheck.token_hash == token_hash(raw), ContactCheck.channel == "EMAIL"
    )
    candidate = await db.scalar(lookup)
    if valid_check(candidate, now):
        merchant, check = await lock_check(db, lookup, candidate)
        if valid_check(check, now) and merchant.email == check.target:
            merchant.email_verified_at = now
            check.used_at = now
            await affiliate.queue_signup(db, merchant, now)
            return
    raise AppError("VERIFY_INVALID", INVALID_EMAIL, 400)


def verify_code(message):
    if message.get("type") != "text" or not isinstance(message.get("text"), dict):
        return None
    body = message["text"].get("body")
    if not isinstance(body, str):
        return None
    match = re.fullmatch(r"\s*VERIFY\s+([A-Za-z0-9]{6})\s*", body, flags=re.IGNORECASE)
    return match[1].upper() if match else None


async def consume_phone(db, code, phone, now):
    lookup = select(ContactCheck).where(
        ContactCheck.token_hash == token_hash("phone:" + code), ContactCheck.channel == "PHONE"
    )
    candidate = await db.scalar(lookup)
    if valid_check(candidate, now) and re.sub(r"\D", "", candidate.target) == phone:
        merchant, check = await lock_check(db, lookup, candidate)
        if (valid_check(check, now) and check.target == alert_phone(merchant)
                and re.sub(r"\D", "", check.target) == phone):
            check.used_at = now
            merchant.alert_phone_verified = check.target
            return f"Done. This number will now get booking alerts for {merchant.business_name}."
    sender_hash = hashlib.sha256(("typein-verify:" + phone).encode()).hexdigest()
    try:
        await auth_limits.limiter.check(sender_hash, max_requests=5, window_seconds=3600)
    except AppError as exc:
        if exc.status_code != 429:
            raise
        return None
    return INVALID_PHONE
