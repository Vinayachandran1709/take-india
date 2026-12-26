"""Authenticated requests for an owner's contact checks."""

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Response
from sqlalchemy import select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core import auth_limits
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import ContactCheck, Merchant
from app.services.contact_checks import (
    create_phone_check,
    invalidate_contact_checks,
    send_confirmation_email,
)
from app.services.display import wa_link
from app.services.session_service import dashboard_origin, opaque_token, token_hash

router = APIRouter(prefix="/merchants/me/contact-check", tags=["owner contact checks"])


async def contact_merchant(db, merchant, channel):
    await auth_limits.limiter.check(
        f"contact-{channel}:{merchant.id}", max_requests=5, window_seconds=3600
    )
    locked = await db.scalar(select(Merchant).where(
        Merchant.id == merchant.id, Merchant.is_active.is_(True)
    ).with_for_update().execution_options(populate_existing=True))
    if locked is None:
        raise AppError("NOT_FOUND", "Business not found", 404)
    return locked


@router.post("/email")
async def request_email_check(
    db: DatabaseSession, merchant: CurrentMerchant, clock: CurrentClock,
    background_tasks: BackgroundTasks, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    merchant = await contact_merchant(db, merchant, "email")
    now = clock()
    await invalidate_contact_checks(db, merchant.id, now, "EMAIL")
    raw = opaque_token()
    digest = token_hash(raw)
    target = merchant.email
    url = f"{dashboard_origin()}/verify-email#token={raw}"
    db.add(ContactCheck(
        merchant_id=merchant.id, channel="EMAIL", target=target, token_hash=digest,
        expires_at=now + timedelta(hours=24), created_at=now,
    ))
    await db.commit()
    background_tasks.add_task(send_confirmation_email, target, url, digest)
    return {"message": "Check your email for the link."}


@router.post("/phone")
async def request_phone_check(
    db: DatabaseSession, merchant: CurrentMerchant, clock: CurrentClock, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    number = get_settings().whatsapp_public_number
    if not number:
        raise AppError(
            "VERIFY_UNAVAILABLE", "WhatsApp verification is not available right now.", 503
        )
    merchant = await contact_merchant(db, merchant, "phone")
    code, expires_at = await create_phone_check(db, merchant, clock())
    await db.commit()
    return {"code": code, "whatsapp_url": wa_link(number, "VERIFY " + code),
            "expires_at": expires_at}
