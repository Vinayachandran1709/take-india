from uuid import uuid4

from fastapi import APIRouter, Query, Request, Response, status
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.auth_limits import limit_auth_request
from app.core.exceptions import AppError
from app.core.security import hash_password, verify_password
from app.core.slugs import is_reserved_slug
from app.models import Merchant
from app.models.enums import BusinessType
from app.schemas.api import AuthResponse, LoginRequest, MerchantOut, SignupRequest
from app.schemas.billing import BillingSummary
from app.services import affiliate
from app.services.billing_service import billing_summary
from app.services.features import customer_messages_allowed, instagram_allowed
from app.services.login_limits import (
    DEVICE_COOKIE,
    clear_attempts,
    count_attempt,
    limit_key,
    remember_browser,
)
from app.services.session_service import csrf_token, issue_session, new_session, require_origin
from app.services.store_slugs import lock_slug, slug_in_use

router = APIRouter(prefix="/auth", tags=["authentication"])
_DUMMY_HASH = hash_password("typein-invalid-account-check")


def session_merchant(merchant, now):
    result = MerchantOut.model_validate(merchant)
    result.billing = BillingSummary.model_validate(billing_summary(merchant, now))
    result.instagram_dm_allowed = instagram_allowed(merchant)
    result.customer_messages_allowed = customer_messages_allowed(merchant)
    if merchant.settings_pin_hash:
        result.upi_id = result.upi_payee_name = result.owner_alert_phone = result.review_url = None
        result.alert_phone = result.owner_name = ""
        result.alert_phone_verified = False
    return result


@router.get("/slug-available")
async def slug_available(
    request: Request,
    db: DatabaseSession,
    slug: str = Query(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=30),
) -> dict[str, bool]:
    await limit_auth_request(request, "slug")
    return {"available": not await slug_in_use(db, slug)}


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    request: Request,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
) -> AuthResponse:
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "signup")
    slug = payload.slug or f"draft-{uuid4().hex[:24]}"
    if is_reserved_slug(slug):
        raise AppError("RESOURCE_CONFLICT", "Storefront slug is unavailable", 409)
    await lock_slug(db, slug)
    existing = await db.scalar(select(Merchant.id).where(Merchant.email == str(payload.email)))
    if existing is not None or await slug_in_use(db, slug):
        raise AppError("RESOURCE_CONFLICT", "Email or storefront slug is already in use", 409)

    merchant = Merchant(
        business_name=payload.business_name or "Business setup",
        slug=slug,
        business_type=payload.business_type or BusinessType.SALON,
        owner_name=payload.owner_name or "Account owner",
        phone_number=payload.phone_number or "",
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        timezone=payload.timezone,
        is_active=True,
        auth_version=0,
        onboarding_status="profile",
        trial_ends_at=None,
        **affiliate.signup_values(payload.referral_code, payload.referral_captured_at, clock()),
    )
    db.add(merchant)
    try:
        await db.flush()
        session, refresh = await new_session(db, merchant, clock())
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            "RESOURCE_CONFLICT", "Email or storefront slug is already in use", 409
        ) from exc
    await db.refresh(merchant)
    access = issue_session(response, merchant, session, refresh, clock())
    remember_browser(response, merchant.email)
    return AuthResponse(
        # Browser clients use HttpOnly cookies. Retain the bearer contract for CLI clients.
        access_token=access if request.headers.get("origin") is None else "",
        csrf_token=csrf_token(session.id),
        merchant=session_merchant(merchant, clock()),
    )


async def start_session(db, merchant_id, checked_hash, now):
    """Wait for a running password reset, then check that the same password still counts."""
    merchant = await db.scalar(select(Merchant).where(Merchant.id == merchant_id)
                               .with_for_update().execution_options(populate_existing=True))
    if merchant is None or merchant.password_hash != checked_hash:
        raise AppError("AUTHENTICATION_REQUIRED", "Email or password is incorrect", 401)
    if not merchant.is_active:
        raise AppError("FORBIDDEN", "Merchant account is inactive", 403)
    session, refresh = await new_session(db, merchant, now)
    return merchant, session, refresh


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
) -> AuthResponse:
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "login")
    key = limit_key(str(payload.email), request.cookies.get(DEVICE_COOKIE))
    await count_attempt(db, key, clock())
    merchant = await db.scalar(select(Merchant).where(Merchant.email == str(payload.email)))
    try:
        valid = verify_password(
            payload.password,
            merchant.password_hash if merchant else _DUMMY_HASH,
        )
    except (UnknownHashError, ValueError):
        valid = False
    if merchant is None or not valid:
        raise AppError("AUTHENTICATION_REQUIRED", "Email or password is incorrect", 401)
    merchant, session, refresh = await start_session(
        db, merchant.id, merchant.password_hash, clock()
    )
    await clear_attempts(db, key, now=clock())
    await db.commit()
    access = issue_session(response, merchant, session, refresh, clock())
    remember_browser(response, merchant.email)
    return AuthResponse(
        access_token=access if request.headers.get("origin") is None else "",
        csrf_token=csrf_token(session.id),
        merchant=session_merchant(merchant, clock()),
    )


@router.get("/me", response_model=MerchantOut)
async def auth_me(
    merchant: CurrentMerchant,
    clock: CurrentClock,
    response: Response,
) -> MerchantOut:
    response.headers["Cache-Control"] = "no-store"
    return session_merchant(merchant, clock())
