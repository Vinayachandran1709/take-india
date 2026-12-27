"""Cookie transport and hash-only, revocable owner sessions; no provider calls."""

import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy import or_, select

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import _jwt_secret, create_access_token
from app.models import AuthSession, Merchant

ACCESS_COOKIE = "typein_access"
REFRESH_COOKIE = "typein_refresh"
REFRESH_PATH = "/api/v1/auth"
_OPAQUE = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def token_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def opaque_token():
    return secrets.token_urlsafe(32)


def csrf_token(session_id):
    return hmac.new(_jwt_secret().encode(), f"typein-csrf:{session_id}".encode(),
                    hashlib.sha256).hexdigest()


def require_origin(request, *, required=True):
    origin = request.headers.get("origin")
    if (origin is None and required) or (
        origin is not None and origin not in get_settings().cors_origins
    ):
        raise AppError("CSRF_REJECTED", "Reload the dashboard and try again", 403)


def require_csrf(request, session_id):
    require_origin(request)
    supplied = request.headers.get("x-csrf-token", "")
    if not hmac.compare_digest(supplied, csrf_token(session_id)):
        raise AppError("CSRF_REJECTED", "Reload the dashboard and try again", 403)


def cookie_policy():
    settings = get_settings()
    hostname = urlsplit(settings.public_api_url).hostname or ""
    domain = settings.auth_cookie_domain
    if domain is None and (hostname == "typein.co" or hostname.endswith(".typein.co")):
        domain = ".typein.co"
    if domain is not None and (
        domain.lstrip(".") != "typein.co"
        or not (hostname == "typein.co" or hostname.endswith(".typein.co"))
    ):
        raise RuntimeError("AUTH_COOKIE_DOMAIN must match the approved PUBLIC_API_URL host")
    return {"domain": domain, "httponly": True,
            "secure": settings.environment not in {"development", "test"}
            or settings.auth_cookie_samesite == "none",
            "samesite": settings.auth_cookie_samesite}


SESSION_LIFETIME = timedelta(days=30)


async def new_session(db, merchant, now):
    raw = opaque_token()
    session = AuthSession(id=uuid4(), merchant_id=merchant.id, refresh_hash=token_hash(raw),
        refresh_expires_at=now + SESSION_LIFETIME, created_at=now)
    db.add(session)
    await db.flush()
    return session, raw


def issue_session(response, merchant, session, refresh, now):
    policy = cookie_policy()
    remaining = max(0, int((session.refresh_expires_at - now).total_seconds()))
    access = create_access_token(merchant.id, clock=lambda: now, session_id=session.id,
                                 auth_version=merchant.auth_version or 0)
    response.set_cookie(ACCESS_COOKIE, access, path="/", max_age=min(
        remaining, get_settings().access_token_expire_minutes * 60), **policy)
    response.set_cookie(REFRESH_COOKIE, refresh, path=REFRESH_PATH, max_age=remaining,
                         expires=session.refresh_expires_at, **policy)
    response.headers["Cache-Control"] = "no-store"
    return access


def clear_session(response):
    policy = cookie_policy()
    response.delete_cookie(ACCESS_COOKIE, path="/", **policy)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, **policy)
    response.headers["Cache-Control"] = "no-store"


async def refresh_session(db, raw, now, *, lock=False):
    if raw is None or _OPAQUE.fullmatch(raw) is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    digest = token_hash(raw)
    query = select(AuthSession).where(or_(AuthSession.refresh_hash == digest,
                                         AuthSession.previous_refresh_hash == digest))
    session = await db.scalar(query)
    if session is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    if lock:
        query = query.where(AuthSession.id == session.id,
                            AuthSession.merchant_id == session.merchant_id)
        await db.execute(select(Merchant.id).where(Merchant.id == session.merchant_id)
                         .with_for_update())
        session = await db.scalar(query.with_for_update().execution_options(populate_existing=True))
    if session is None or session.revoked_at is not None or session.refresh_expires_at <= now:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    merchant = await db.scalar(select(Merchant).where(Merchant.id == session.merchant_id,
                                                       Merchant.is_active.is_(True)))
    if merchant is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    return session, merchant, digest


async def rotate_session(db, session, digest, now):
    if session.refresh_hash != digest:
        if session.previous_valid_until is not None and session.previous_valid_until > now:
            # An overlapping tab may have the prior cookie. Do not overwrite/clear
            # the newer cookies or turn that legitimate race into a logout.
            raise AppError(
                "REFRESH_IN_PROGRESS", "Another sign-in refresh finished. Try again.", 409,
            )
        session.revoked_at = now
        await db.commit()
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    raw = opaque_token()
    session.previous_refresh_hash = session.refresh_hash
    session.previous_valid_until = now + timedelta(seconds=30)
    session.refresh_hash = token_hash(raw)
    session.refresh_expires_at = now + SESSION_LIFETIME
    await db.commit()
    return raw


def dashboard_origin():
    settings = get_settings()
    url = settings.public_dashboard_url.rstrip("/")
    parts = urlsplit(url)
    local = (settings.environment in {"test", "development"}
             and parts.hostname in {"localhost", "127.0.0.1"})
    if ((parts.scheme != "https" and not (parts.scheme == "http" and local))
            or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment
            or parts.path not in {"", "/"}):
        raise RuntimeError("PUBLIC_DASHBOARD_URL must be the approved dashboard origin")
    return url


def session_uuid(claims):
    return UUID(claims["sid"]) if claims.get("sid") is not None else None
