"""Session recovery, revocation and owner password recovery. Never return reset tokens."""

import asyncio
import time
from datetime import timedelta
from html import escape

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy import select, update

from app.api.dependencies import (
    CurrentClock,
    CurrentMerchant,
    DatabaseSession,
    get_access_credential,
    get_current_merchant,
    require_billing_access,
)
from app.core import auth_limits
from app.core.auth_limits import limit_auth_request
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models import AuthSession, Merchant, PasswordReset
from app.schemas.api import ForgotPasswordRequest, ResetPasswordRequest, VerifyEmailRequest
from app.services.contact_checks import consume_email
from app.services.email_service import send_email
from app.services.login_limits import account_key, clear_attempts, remember_browser
from app.services.session_service import (
    REFRESH_COOKIE,
    clear_session,
    csrf_token,
    dashboard_origin,
    issue_session,
    opaque_token,
    refresh_session,
    require_csrf,
    require_origin,
    rotate_session,
    token_hash,
)

router = APIRouter(prefix="/auth", tags=["owner sessions"])
_RECOVERY_REPLY = {
    "message": "If an active account exists, password reset instructions will be sent."
}


async def recovery_reply(started):
    # Match the normal fast path without blocking the event loop. Provider work
    # runs after the response; account existence is never returned to the caller.
    await asyncio.sleep(max(0, 0.3 - (time.monotonic() - started)))
    return _RECOVERY_REPLY


@router.get("/csrf")
async def get_csrf(
    request: Request, response: Response, db: DatabaseSession, clock: CurrentClock,
):
    require_origin(request, required=False)
    session, _, digest = await refresh_session(db, request.cookies.get(REFRESH_COOKIE), clock())
    if session.refresh_hash != digest and (
        session.previous_valid_until is None or session.previous_valid_until <= clock()
    ):
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    response.headers["Cache-Control"] = "no-store"
    return {"csrf_token": csrf_token(session.id)}


@router.post("/refresh")
async def refresh_owner_session(
    request: Request, response: Response, db: DatabaseSession, clock: CurrentClock,
):
    require_origin(request)
    await limit_auth_request(request, "refresh")
    now = clock()
    session, merchant, digest = await refresh_session(
        db, request.cookies.get(REFRESH_COOKIE), now, lock=True,
    )
    require_csrf(request, session.id)
    refresh = await rotate_session(db, session, digest, now)
    issue_session(response, merchant, session, refresh, now)
    return {"csrf_token": csrf_token(session.id)}


@router.post(
    "/sessions/sign-out-others", status_code=204, dependencies=[Depends(require_billing_access)],
)
async def sign_out_other_phones(
    request: Request, response: Response, merchant: CurrentMerchant,
    db: DatabaseSession, clock: CurrentClock,
):
    identifier = request.state.auth_session_id
    if identifier is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in again to manage other phones", 401)
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    now = clock()
    active = await db.scalar(select(AuthSession.id).where(
        AuthSession.id == identifier, AuthSession.merchant_id == merchant.id,
        AuthSession.revoked_at.is_(None), AuthSession.refresh_expires_at > now,
    ))
    if active is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    await db.execute(update(AuthSession).where(
        AuthSession.merchant_id == merchant.id, AuthSession.id != identifier,
        AuthSession.revoked_at.is_(None),
    ).values(revoked_at=now))
    await db.commit()
    response.headers["Cache-Control"] = "no-store"


@router.post("/logout", status_code=204)
async def logout_owner_session(
    request: Request, response: Response, db: DatabaseSession, clock: CurrentClock,
):
    raw = request.cookies.get(REFRESH_COOKIE)
    require_origin(request, required=bool(raw))
    if raw is not None:
        try:
            session, _, _ = await refresh_session(db, raw, clock(), lock=True)
        except AppError as exc:
            if exc.status_code != 401:
                raise
        else:
            require_csrf(request, session.id)
            session.revoked_at = clock()
            await db.commit()
    elif request.headers.get("authorization", "").lower().startswith("bearer "):
        token = request.headers["authorization"].split(" ", 1)[1]
        credential = await get_access_credential(request, token, clock)
        merchant = await get_current_merchant(request, credential, db, clock)
        await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
        identifier = request.state.auth_session_id
        query = update(AuthSession).where(AuthSession.merchant_id == merchant.id)
        if identifier is not None:
            query = query.where(AuthSession.id == identifier)
        else:
            # Historical sid-less bearer credentials cannot be individually revoked.
            merchant.auth_version = (merchant.auth_version or 0) + 1
        await db.execute(query.values(revoked_at=clock()))
        await db.commit()
    clear_session(response)


async def send_reset_email(email, url, digest):
    html = ("<!doctype html><html lang=\"en\"><head><title>Reset your typein password</title>"
            "</head><body><h1>Reset your typein password</h1>"
            "<p>This single-use link expires in 30 minutes.</p>"
            f'<p><a href="{escape(url, quote=True)}">Choose a new password</a></p>'
            "<p>If you did not request this, ignore this email. Your password is unchanged.</p>"
            "<p>Questions? Contact hello@typein.co.</p></body></html>")
    text = (f"Reset your typein password: {url}\nThis single-use link expires in 30 minutes.\n"
            "If you did not request it, ignore this email. Your password is unchanged.\n"
            "Questions? hello@typein.co")
    await send_email(email, "Reset your typein password", html, text,
                     idempotency_key=f"password-reset/{digest}", max_attempts=3)


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest, request: Request, response: Response,
    db: DatabaseSession, clock: CurrentClock, background_tasks: BackgroundTasks,
):
    started = time.monotonic()
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "forgot")
    await auth_limits.limiter.check(f"forgot-email:{token_hash(str(payload.email))}",
                         max_requests=5, window_seconds=3600)
    response.headers["Cache-Control"] = "no-store"
    origin = dashboard_origin()
    merchant = await db.scalar(select(Merchant).where(Merchant.email == str(payload.email),
                                                       Merchant.is_demo_store.is_(False),
                                                       Merchant.is_active.is_(True)))
    if merchant is None:
        return await recovery_reply(started)
    now = clock()
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    await db.execute(update(PasswordReset).where(PasswordReset.merchant_id == merchant.id,
        PasswordReset.used_at.is_(None)).values(used_at=now))
    raw = opaque_token()
    digest = token_hash(raw)
    db.add(PasswordReset(token_hash=digest, merchant_id=merchant.id,
                         expires_at=now + timedelta(minutes=30), created_at=now))
    url = f"{origin}/reset-password#token={raw}"
    await db.commit()
    background_tasks.add_task(send_reset_email, merchant.email, url, digest)
    return await recovery_reply(started)


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest, request: Request, response: Response,
    db: DatabaseSession, clock: CurrentClock,
):
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "reset")
    digest = token_hash(payload.token)
    lookup = select(PasswordReset).where(PasswordReset.token_hash == digest)
    reset = await db.scalar(lookup)
    invalid = AppError(
        "RESET_INVALID", "This link is invalid or expired. Request another reset.", 400,
    )
    if reset is None:
        raise invalid
    merchant = await db.scalar(select(Merchant).where(Merchant.id == reset.merchant_id,
        Merchant.is_active.is_(True)).with_for_update())
    if merchant is None:
        raise invalid
    lookup = lookup.where(PasswordReset.merchant_id == merchant.id)
    reset = await db.scalar(lookup.with_for_update().execution_options(populate_existing=True))
    now = clock()
    if merchant is None or reset is None or reset.used_at is not None or reset.expires_at <= now:
        raise invalid
    merchant.password_hash = hash_password(payload.password)
    merchant.settings_pin_locked_until = None
    merchant.settings_pin_failures = 0
    merchant.auth_version = (merchant.auth_version or 0) + 1
    await db.execute(update(PasswordReset).where(PasswordReset.merchant_id == merchant.id,
                                                PasswordReset.used_at.is_(None)).values(used_at=now))
    await db.execute(update(AuthSession).where(AuthSession.merchant_id == merchant.id,
                                               AuthSession.revoked_at.is_(None)).values(revoked_at=now))
    await clear_attempts(db, account_key(merchant.email), now=now)
    await db.commit()
    clear_session(response)
    remember_browser(response, merchant.email)
    return {"message": "Password updated. Sign in with your new password."}

@router.post("/verify-email")
async def verify_email(
    payload: VerifyEmailRequest, request: Request, response: Response,
    db: DatabaseSession, clock: CurrentClock,
):
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "verify-email")
    response.headers["Cache-Control"] = "no-store"
    await consume_email(db, payload.token, clock())
    await db.commit()
    return {"message": "Email confirmed."}
