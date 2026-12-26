"""Owner photo management and a public read-only proxy into private storage."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from python_multipart.exceptions import MultipartParseError
from sqlalchemy import or_, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.dependencies import CurrentMerchant, DatabaseSession, require_billing_access
from app.api.v1.services import lock_merchant_policy, scoped_service
from app.core.auth_limits import AuthRateLimiter
from app.core.exceptions import AppError
from app.models import MediaAsset
from app.schemas.api import PhotoOut
from app.services import media

public = APIRouter(prefix="/media", tags=["media"])
router = APIRouter(
    prefix="/merchants/me", tags=["merchant photos"],
    dependencies=[Depends(require_billing_access)],
)
upload_limit = AuthRateLimiter()


class MediaOut(PhotoOut):
    purpose: Literal["LOGO", "COVER", "SERVICE"]
    service_id: UUID | None


class OrderRequest(BaseModel):
    ids: list[UUID] = Field(max_length=4)


def missing_photo():
    return AppError("NOT_FOUND", "Photo not found", 404)


@public.head("/{merchant_id}/{file_name}", include_in_schema=False)
@public.get("/{merchant_id}/{file_name}")
async def read_photo(merchant_id: str, file_name: str, request: Request, db: DatabaseSession):
    key = media.checked_public_key(merchant_id, file_name)
    if key is None:
        raise missing_photo()
    storage = await run_in_threadpool(media.get_storage)
    visible = await db.scalar(select(MediaAsset.id).where(
        MediaAsset.merchant_id == UUID(merchant_id),
        or_(MediaAsset.object_key == key, MediaAsset.thumb_key == key),
    ))
    await db.rollback()
    if visible is None:
        raise missing_photo()
    try:
        asset = await run_in_threadpool(storage.read, key, head=request.method == "HEAD")
    except AppError:
        raise
    except Exception as exc:
        raise media.media_unavailable() from exc
    if asset is None:
        raise missing_photo()
    headers = {
        "Cache-Control": media.CACHE_CONTROL, "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "cross-origin",
    }
    if asset.etag:
        headers["ETag"] = asset.etag
        requested = {
            value.strip().removeprefix("W/")
            for value in request.headers.get("if-none-match", "").split(",")
        }
        if "*" in requested or asset.etag.removeprefix("W/") in requested:
            return Response(status_code=304, headers=headers, media_type="image/webp")
    headers["Content-Length"] = str(asset.length)
    return Response(asset.content, headers=headers, media_type="image/webp")


@router.get("/media", response_model=list[MediaOut])
async def owner_photos(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return list(await db.scalars(
        select(MediaAsset)
        .where(MediaAsset.merchant_id == merchant.id)
        .order_by(MediaAsset.sort_order, MediaAsset.created_at, MediaAsset.id)
    ))


async def bounded_photo_form(request: Request):
    limit = media.MAX_UPLOAD + 64 * 1024
    size = 0

    async def bounded_stream():
        nonlocal size
        async for block in request.stream():
            size += len(block)
            if size > limit:
                raise MultiPartException(media.INVALID)
            yield block

    if request.headers.get("content-type", "").split(";", 1)[0] != "multipart/form-data":
        raise media.invalid_image()
    try:
        return await MultiPartParser(
            request.headers, bounded_stream(), max_files=1, max_fields=2, max_part_size=1024,
        ).parse()
    except (MultiPartException, MultipartParseError) as exc:
        raise media.invalid_image() from exc


@router.post("/media", response_model=MediaOut, status_code=201, openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file", "purpose"],
        "properties": {
            "file": {"type": "string", "format": "binary"},
            "purpose": {"type": "string", "enum": ["LOGO", "COVER", "SERVICE"]},
            "service_id": {"type": "string", "format": "uuid"},
        },
    }}}},
})
async def upload_photo(merchant: CurrentMerchant, db: DatabaseSession, request: Request):
    await upload_limit.check(f"media:{merchant.id}", max_requests=60, window_seconds=3600)
    form = await bounded_photo_form(request)
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise media.invalid_image()
        purpose = form.get("purpose")
        if not isinstance(purpose, str) or purpose not in {"LOGO", "COVER", "SERVICE"}:
            raise AppError("VALIDATION_ERROR", "Choose where this photo will appear.", 400)
        submitted_service = form.get("service_id")
        if submitted_service is not None and not isinstance(submitted_service, str):
            raise AppError("VALIDATION_ERROR", "Choose the service for this photo.", 400)
        try:
            service_id = UUID(submitted_service) if submitted_service else None
        except ValueError as exc:
            raise AppError("VALIDATION_ERROR", "Choose the service for this photo.", 400) from exc
        if (purpose == "SERVICE") != (service_id is not None):
            raise AppError("VALIDATION_ERROR", "Choose the service for this photo.", 400)
        if service_id is not None:
            await scoped_service(service_id, merchant.id, db)
        storage = await run_in_threadpool(media.get_storage)
        raw = await file.read(media.MAX_UPLOAD + 1)
    finally:
        await form.close()
    image = await run_in_threadpool(media.encode_image, raw)
    identifier, large, small = media.photo_keys(merchant.id)
    url = media.photo_address(merchant.id, identifier, "large")
    thumb_url = media.photo_address(merchant.id, identifier, "small")
    try:
        await run_in_threadpool(storage.put, large, image.large)
        await run_in_threadpool(storage.put, small, image.small)
    except Exception as exc:
        await run_in_threadpool(media.delete_objects, [large, small], storage)
        raise media.media_unavailable() from exc

    replaced_keys = []
    try:
        merchant = await lock_merchant_policy(merchant, db)
        if merchant is None:
            raise missing_photo()
        if service_id is not None:
            await scoped_service(service_id, merchant.id, db)
        existing = list(await db.scalars(select(MediaAsset).where(
            MediaAsset.merchant_id == merchant.id, MediaAsset.purpose == purpose,
            MediaAsset.service_id == service_id,
        )))
        if purpose == "SERVICE":
            if len(existing) >= 4:
                raise AppError("PHOTO_LIMIT", "You can add up to 4 photos. Remove one first.", 409)
            position = max((item.sort_order for item in existing), default=-1) + 1
        else:
            position = 0
            replaced_keys = media.asset_keys(existing)
            for old in existing:
                await db.delete(old)
            setattr(merchant, media.MEDIA_FIELDS[purpose], url)
        asset = MediaAsset(
            id=identifier, merchant_id=merchant.id, service_id=service_id, purpose=purpose,
            object_key=large, thumb_key=small, url=url, thumb_url=thumb_url,
            width=image.width, height=image.height, sort_order=position,
        )
        db.add(asset)
        await db.commit()
    except Exception:
        try:
            await db.rollback()
        finally:
            await run_in_threadpool(media.delete_objects, [large, small], storage)
        raise
    await run_in_threadpool(media.delete_objects, replaced_keys, storage)
    return MediaOut.model_validate(asset)


@router.delete("/media/{asset_id}", status_code=204)
async def delete_photo(asset_id: UUID, merchant: CurrentMerchant, db: DatabaseSession):
    merchant = await lock_merchant_policy(merchant, db)
    asset = await db.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.merchant_id == merchant.id
    ))
    if asset is None:
        raise missing_photo()
    field = media.MEDIA_FIELDS.get(asset.purpose)
    if field and getattr(merchant, field) == asset.url:
        setattr(merchant, field, None)
    keys = media.asset_keys([asset])
    await db.delete(asset)
    await db.commit()
    await run_in_threadpool(media.delete_objects, keys)
    return Response(status_code=204)


@router.put("/services/{service_id}/photos/order", response_model=list[MediaOut])
async def photo_order(
    service_id: UUID, payload: OrderRequest, merchant: CurrentMerchant, db: DatabaseSession
):
    merchant = await lock_merchant_policy(merchant, db)
    await scoped_service(service_id, merchant.id, db)
    rows = (await media.service_photos(db, merchant.id, [service_id])).get(service_id, [])
    by_id = {item.id: item for item in rows}
    if any(identifier not in by_id for identifier in payload.ids):
        raise missing_photo()
    if len(payload.ids) != len(by_id) or len(set(payload.ids)) != len(payload.ids):
        raise AppError("INVALID_ORDER", "Include each photo exactly once.", 400)
    result = [by_id[identifier] for identifier in payload.ids]
    for position, asset in enumerate(result):
        asset.sort_order = position
    await db.commit()
    return result
