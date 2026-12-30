"""Short sign-in waits per account. They are saved, so a deploy does not clear them.

A stranger can only slow down unknown browsers. A browser that signed in before, or
that just finished a password reset, has its own counter.
"""

import hashlib
import hmac
import math
import re
from datetime import timedelta

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.exceptions import AppError
from app.core.security import _jwt_secret
from app.models import LoginAttempt
from app.services.session_service import REFRESH_PATH, cookie_policy, opaque_token

DEVICE_COOKIE = "typein_device"
FREE_ATTEMPTS = 8
WAIT = timedelta(minutes=1)
LONGEST_WAIT = timedelta(minutes=5)
FORGET_AFTER = timedelta(hours=24)
_DEVICE = re.compile(r"([A-Za-z0-9_-]{43})\.([0-9a-f]{64})\Z")


def _keyed(purpose, *parts):
    message = "\0".join((purpose, *parts)).encode()
    return hmac.new(_jwt_secret().encode(), message, hashlib.sha256).hexdigest()


def account_key(email):
    return _keyed("typein-login-account", email.strip().lower())


def limit_key(email, cookie):
    account = account_key(email)
    match = _DEVICE.fullmatch(cookie or "")
    if match and hmac.compare_digest(match[2], _keyed("typein-login-device", account, match[1])):
        return _keyed("typein-login-known", account, match[1])
    return account


def remember_browser(response, email):
    nonce = opaque_token()
    value = f"{nonce}.{_keyed('typein-login-device', account_key(email), nonce)}"
    response.set_cookie(DEVICE_COOKIE, value, path=REFRESH_PATH,
                        max_age=365 * 24 * 3600, **cookie_policy())


async def count_attempt(db, key, now):
    """Count before the password check and commit, so parallel guesses are all counted."""
    fresh = LoginAttempt.updated_at <= now - FORGET_AFTER
    failures = case((fresh, 1), else_=LoginAttempt.failures + 1)
    blocked_until = case(
        (failures < FREE_ATTEMPTS, None),
        (failures == FREE_ATTEMPTS, now + WAIT),
        else_=now + LONGEST_WAIT,
    )
    counted = await db.scalar(insert(LoginAttempt).values(
        key_hash=key, failures=1, updated_at=now,
    ).on_conflict_do_update(
        index_elements=[LoginAttempt.key_hash],
        set_={"failures": failures, "blocked_until": blocked_until, "updated_at": now},
        where=or_(LoginAttempt.blocked_until.is_(None), LoginAttempt.blocked_until <= now),
    ).returning(LoginAttempt.key_hash))
    if counted is None:
        until = await db.scalar(select(LoginAttempt.blocked_until).where(
            LoginAttempt.key_hash == key))
        await db.rollback()
        wait = max(1, math.ceil((until - now).total_seconds())) if until else 1
        raise AppError(
            "RATE_LIMITED", "Too many tries. Wait a few minutes, or reset your password.", 429,
            {"retry_after": wait},
        )
    await db.commit()


async def clear_attempts(db, *keys, now):
    await db.execute(delete(LoginAttempt).where(or_(
        LoginAttempt.key_hash.in_(keys), LoginAttempt.updated_at <= now - FORGET_AFTER,
    )))
