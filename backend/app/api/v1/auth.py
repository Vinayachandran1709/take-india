from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, Query, Request, Response, status
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.auth_limits import limit_auth_request
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import hash_password, verify_password
from app.core.slugs import is_reserved_slug
from app.models import Merchant
from app.models.enums import BusinessType
from app.schemas.api import AuthResponse, LoginRequest, MerchantOut, SignupRequest
from app.schemas.billing import BillingSummary
from app.services.billing_service import billing_summary
from app.services.session_service import csrf_token, issue_session, new_session, require_origin

router = APIRouter(prefix="/auth", tags=["authentication"])
_DUMMY_HASH = hash_password("typein-invalid-account-check")


@router.get("/slug-available")
async def slug_available(
    request: Request,
    db: DatabaseSession,
    slug: str = Query(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=30),
) -> dict[str, bool]:
    await limit_auth_request(request, "slug")
    if is_reserved_slug(slug):
        return {"available": False}
    existing = await db.scalar(select(Merchant.id).where(Merchant.slug == slug))
    return {"available": existing is None}


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest, request: Request, db: DatabaseSession, clock: CurrentClock,
    response: Response,
) -> AuthResponse:
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "signup")
    slug = payload.slug or f"draft-{uuid4().hex[:24]}"
    if is_reserved_slug(slug):
        raise AppError("RESOURCE_CONFLICT", "Storefront slug is unavailable", 409)
    existing = await db.scalar(
        select(Merchant.id).where(
            or_(Merchant.email == str(payload.email), Merchant.slug == slug)
        )
    )
    if existing is not None:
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
        trial_ends_at=clock() + timedelta(days=get_settings().billing_trial_days),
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
    return AuthResponse(
        # Browser clients use HttpOnly cookies. Retain the bearer contract for CLI clients.
        access_token=access if request.headers.get("origin") is None else "",
        csrf_token=csrf_token(session.id),
        merchant=MerchantOut.model_validate(merchant).model_copy(
            update={"billing": BillingSummary.model_validate(billing_summary(merchant, clock()))}
        ),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest, request: Request, db: DatabaseSession, clock: CurrentClock,
    response: Response,
) -> AuthResponse:
    require_origin(request, required=bool(request.cookies))
    await limit_auth_request(request, "login")
    merchant = await db.scalar(select(Merchant).where(Merchant.email == str(payload.email)))
    try:
        valid = verify_password(
            payload.password, merchant.password_hash if merchant else _DUMMY_HASH,
        )
    except (UnknownHashError, ValueError):
        valid = False
    if merchant is None or not valid:
        raise AppError("AUTHENTICATION_REQUIRED", "Email or password is incorrect", 401)
    if not merchant.is_active:
        raise AppError("FORBIDDEN", "Merchant account is inactive", 403)
    session, refresh = await new_session(db, merchant, clock())
    await db.commit()
    access = issue_session(response, merchant, session, refresh, clock())
    return AuthResponse(
        access_token=access if request.headers.get("origin") is None else "",
        csrf_token=csrf_token(session.id),
        merchant=MerchantOut.model_validate(merchant).model_copy(
            update={"billing": BillingSummary.model_validate(billing_summary(merchant, clock()))}
        ),
    )


@router.get("/me", response_model=MerchantOut)
async def auth_me(
    merchant: CurrentMerchant, clock: CurrentClock, response: Response,
) -> MerchantOut:
    response.headers["Cache-Control"] = "no-store"
    return MerchantOut.model_validate(merchant).model_copy(
        update={"billing": BillingSummary.model_validate(billing_summary(merchant, clock()))}
    )
