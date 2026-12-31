from typing import Annotated
from uuid import UUID

from fastapi import BackgroundTasks, Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock, utc_now
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_access_claims
from app.models import AuthSession, Merchant
from app.services.billing_service import billing_summary
from app.services.features import customer_messages_configured
from app.services.session_service import ACCESS_COOKIE, require_csrf, session_uuid
from app.services.settings_pin import OPEN_ROUTES, require_settings_pin

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def get_clock() -> Clock:
    return utc_now


CurrentClock = Annotated[Clock, Depends(get_clock)]


async def send_customer_messages(db: DatabaseSession, background_tasks: BackgroundTasks):
    """Send what this request saved, after its commit and after the answer."""
    from app.services.customer_sends import send_queued

    if customer_messages_configured():
        background_tasks.add_task(send_queued, db.info.setdefault("customer_messages", []))


async def get_access_credential(
    request: Request, token: Annotated[str | None, Depends(oauth2_scheme)], clock: CurrentClock,
) -> tuple[dict, bool]:
    cookie_auth = token is None
    token = token or request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    return decode_access_claims(token, clock), cookie_auth


async def get_current_merchant(
    request: Request, credential: Annotated[tuple[dict, bool], Depends(get_access_credential)],
    db: DatabaseSession, clock: CurrentClock,
) -> Merchant:
    claims, cookie_auth = credential
    merchant_id = UUID(claims["sub"])
    merchant = await db.scalar(
        select(Merchant).where(Merchant.id == merchant_id, Merchant.is_active.is_(True))
    )
    if merchant is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Merchant account is unavailable", 401)
    if claims.get("av", 0) != (merchant.auth_version or 0):
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    identifier = session_uuid(claims)
    if identifier is not None:
        session = await db.scalar(select(AuthSession).where(
            AuthSession.id == identifier, AuthSession.merchant_id == merchant.id,
            AuthSession.revoked_at.is_(None), AuthSession.refresh_expires_at > clock(),
        ))
        if session is None:
            raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
        if cookie_auth and request.method not in {"GET", "HEAD", "OPTIONS"}:
            require_csrf(request, identifier)
    elif cookie_auth:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    request.state.auth_session_id = identifier
    path = getattr(request.scope.get("route"), "path", "").removeprefix("/api/v1")
    if merchant.settings_pin_hash and f"{request.method} {path}" not in OPEN_ROUTES:
        await require_settings_pin(db, merchant, identifier, clock)
    return merchant


CurrentMerchant = Annotated[Merchant, Depends(get_current_merchant)]


async def require_billing_access(merchant: CurrentMerchant, clock: CurrentClock) -> None:
    if billing_summary(merchant, clock())["locked"]:
        raise AppError(
            "subscription_required",
            "A subscription is required to use this feature",
            403,
        )
