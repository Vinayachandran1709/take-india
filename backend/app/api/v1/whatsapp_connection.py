"""Settings > Connect your WhatsApp."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Response

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import Merchant
from app.schemas.whatsapp import WhatsAppCode
from app.services import meta_api, whatsapp_account
from app.services.features import customer_messages_allowed

PAYMENT_PAGE = "https://business.facebook.com/latest/billing_hub/"


async def allowed_merchant(merchant: CurrentMerchant, response: Response):
    if not customer_messages_allowed(merchant):
        raise AppError("NOT_FOUND", "Not found", 404)
    response.headers["Cache-Control"] = "no-store"
    return merchant


WhatsAppMerchant = Annotated[Merchant, Depends(allowed_merchant)]
router = APIRouter(prefix="/merchants/me/whatsapp", tags=["customer messages"])


async def page(db, merchant):
    connection = await whatsapp_account.own_connection(db, merchant.id)
    settings = get_settings()
    return {
        "status": whatsapp_account.page_status(connection),
        "phone": connection.display_phone if connection else None,
        "needs_payment": bool(connection and connection.needs_payment),
        "payment_url": PAYMENT_PAGE,
        "problem": bool(connection and connection.problem),
        "signup": {"app_id": settings.meta_app_id, "version": meta_api.VERSION,
                   "config_id": settings.whatsapp_signup_config_id},
    }


@router.get("")
async def whatsapp_page(merchant: WhatsAppMerchant, db: DatabaseSession):
    return await page(db, merchant)


@router.post("/connect")
async def whatsapp_connect(
    payload: WhatsAppCode, merchant: WhatsAppMerchant, db: DatabaseSession, clock: CurrentClock,
    background_tasks: BackgroundTasks,
):
    connection = await whatsapp_account.connect(db, merchant, payload, clock())
    background_tasks.add_task(whatsapp_account.advance, connection.id)
    return await page(db, merchant)


@router.delete("")
async def whatsapp_disconnect(merchant: WhatsAppMerchant, db: DatabaseSession):
    await whatsapp_account.disconnect(db, merchant)
    return await page(db, merchant)
