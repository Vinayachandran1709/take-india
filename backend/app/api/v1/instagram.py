"""More > Instagram auto DM: the connection and the owner's auto DMs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, update

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.exceptions import AppError
from app.models import InstagramAutoDm, InstagramComment, Merchant, Service
from app.schemas.instagram import AutoDmForm, AutoDmSwitch, InstagramCode
from app.services import meta_api
from app.services.features import instagram_allowed
from app.services.instagram_account import (
    disconnect,
    finish_login,
    lose_connection,
    own_connection,
    start_login,
)
from app.services.instagram_dms import MAX_DM_BYTES, full_text, store_link
from app.services.payments.security import decrypt

MOST = 20


async def allowed_merchant(merchant: CurrentMerchant, response: Response):
    if not instagram_allowed(merchant):
        raise AppError("NOT_FOUND", "Not found", 404)
    response.headers["Cache-Control"] = "no-store"
    return merchant


InstagramMerchant = Annotated[Merchant, Depends(allowed_merchant)]
router = APIRouter(prefix="/merchants/me/instagram", tags=["instagram"])


def shown(item):
    return {name: getattr(item, name) for name in (
        "id", "media_id", "media_url", "words", "any_comment", "service_id", "dm_text",
        "reply_text", "is_active", "sent_count",
    )}


async def page(db, merchant):
    connection = await own_connection(db, merchant.id)
    items = await db.scalars(select(InstagramAutoDm).where(
        InstagramAutoDm.merchant_id == merchant.id,
    ).order_by(InstagramAutoDm.created_at.desc(), InstagramAutoDm.id))
    services = await db.execute(select(Service.id, Service.title).where(
        Service.merchant_id == merchant.id, Service.is_active.is_(True),
    ).order_by(Service.title, Service.id))
    return {
        "status": connection.status if connection else "NOT_CONNECTED",
        "username": connection.username if connection else None,
        "store_url": store_link(merchant), "most": MOST,
        "auto_dms": [shown(item) for item in items],
        "services": [{"id": row.id, "title": row.title} for row in services],
    }


async def lock_owner(db, merchant):
    """Saves of one business wait for each other, and comments can still be recorded."""
    await db.scalar(select(Merchant.id).where(
        Merchant.id == merchant.id).with_for_update(key_share=True))


async def owned_auto_dm(db, merchant, identifier):
    found = await db.scalar(select(InstagramAutoDm).where(
        InstagramAutoDm.id == identifier, InstagramAutoDm.merchant_id == merchant.id,
    ).with_for_update())
    if found is None:
        raise AppError("NOT_FOUND", "This auto DM was not found", 404)
    return found


@router.get("")
async def instagram_page(merchant: InstagramMerchant, db: DatabaseSession):
    return await page(db, merchant)


@router.post("/login")
async def instagram_login(merchant: InstagramMerchant, db: DatabaseSession, clock: CurrentClock):
    return {"url": await start_login(db, merchant, clock())}


@router.post("/connect")
async def instagram_connect(
    payload: InstagramCode, merchant: InstagramMerchant, db: DatabaseSession, clock: CurrentClock,
):
    await finish_login(db, merchant, payload.code, payload.state, clock())
    return await page(db, merchant)


@router.delete("")
async def instagram_disconnect(merchant: InstagramMerchant, db: DatabaseSession):
    await disconnect(db, merchant)
    return await page(db, merchant)


@router.get("/media")
async def instagram_media(merchant: InstagramMerchant, db: DatabaseSession, clock: CurrentClock):
    connection = await own_connection(db, merchant.id)
    if connection is None or connection.token_encrypted is None:
        raise AppError("INSTAGRAM_RECONNECT", "Please connect Instagram again.", 409)
    saved = connection.token_encrypted
    answer = await meta_api.call(
        "GET", f"{meta_api.INSTAGRAM}/{connection.account_id}/media", token=decrypt(saved),
        params={"fields": "id,media_type,media_url,thumbnail_url,permalink,timestamp",
                "limit": 24},
    )
    if answer.token_ended:
        connection = await own_connection(db, merchant.id, lock=True)
        if connection is not None and connection.token_encrypted == saved:
            await lose_connection(db, connection, clock())
        await db.commit()
        raise AppError("INSTAGRAM_RECONNECT", "Please connect Instagram again.", 409)
    if not answer.ok:
        raise AppError("INSTAGRAM_UNAVAILABLE", "Instagram is not answering. Try again.", 503)
    return [
        {
            "id": str(item["id"]), "url": item.get("permalink"), "at": item.get("timestamp"),
            "picture": item.get("thumbnail_url")
            or (item.get("media_url") if item.get("media_type") != "VIDEO" else None),
        }
        for item in answer.data.get("data") or [] if isinstance(item, dict) and item.get("id")
    ][:24]


@router.put("/auto-dms/{auto_dm_id}")
async def save_auto_dm(
    auto_dm_id: UUID, payload: AutoDmForm, merchant: InstagramMerchant, db: DatabaseSession,
    clock: CurrentClock,
):
    """The page chooses the id, so a double tap saves one auto DM."""
    await lock_owner(db, merchant)
    values = payload.model_dump(exclude={"media_url"})
    values["media_url"] = str(payload.media_url) if payload.media_url else None
    if payload.service_id and not await db.scalar(select(Service.id).where(
        Service.id == payload.service_id, Service.merchant_id == merchant.id,
    )):
        raise AppError("NOT_FOUND", "Choose the service again", 404)
    # Room for a longer store address later.
    if len(full_text(payload.dm_text, store_link(merchant, payload.service_id)).encode()) > (
        MAX_DM_BYTES - 40
    ):
        raise AppError("DM_TOO_LONG", "This DM is too long. Please make it shorter.", 400)
    item = await db.scalar(select(InstagramAutoDm).where(
        InstagramAutoDm.id == auto_dm_id).with_for_update())
    if item is not None and item.merchant_id != merchant.id:
        raise AppError("NOT_FOUND", "This auto DM was not found", 404)
    now = clock()
    if item is None:
        count = await db.scalar(select(func.count(InstagramAutoDm.id)).where(
            InstagramAutoDm.merchant_id == merchant.id))
        if count >= MOST:
            raise AppError("AUTO_DM_LIMIT", f"You can have up to {MOST} auto DMs.", 409)
        item = InstagramAutoDm(
            id=auto_dm_id, merchant_id=merchant.id, active_since=now, created_at=now,
        )
        db.add(item)
    elif not item.is_active or any(
        getattr(item, name) != values[name] for name in ("media_id", "words", "any_comment")
    ):
        # Comments from before the change never get an answer.
        item.active_since = now
    for name, value in values.items():
        setattr(item, name, value)
    await db.commit()
    return await page(db, merchant)


@router.patch("/auto-dms/{auto_dm_id}")
async def switch_auto_dm(
    auto_dm_id: UUID, payload: AutoDmSwitch, merchant: InstagramMerchant, db: DatabaseSession,
    clock: CurrentClock,
):
    item = await owned_auto_dm(db, merchant, auto_dm_id)
    if payload.is_active and not item.is_active:
        item.active_since = clock()
    item.is_active = payload.is_active
    await db.commit()
    return await page(db, merchant)


@router.delete("/auto-dms/{auto_dm_id}")
async def delete_auto_dm(auto_dm_id: UUID, merchant: InstagramMerchant, db: DatabaseSession):
    item = await owned_auto_dm(db, merchant, auto_dm_id)
    await db.execute(update(InstagramComment).where(
        InstagramComment.auto_dm_id == item.id, InstagramComment.status == "QUEUED",
    ).values(status="SKIPPED", error_code="deleted", next_attempt_at=None))
    await db.delete(item)
    await db.commit()
    return await page(db, merchant)
