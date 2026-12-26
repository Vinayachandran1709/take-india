"""Keep a single namespace for current merchant slugs and previously shared addresses."""

from sqlalchemy import delete, func, select

from app.core.exceptions import AppError
from app.core.slugs import is_reserved_slug
from app.models import Merchant, MerchantSlugAlias


async def lock_slug(db, slug):
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("slug:" + slug))))


async def slug_in_use(db, slug, merchant_id=None):
    if is_reserved_slug(slug):
        return True
    current = select(Merchant.id).where(Merchant.slug == slug)
    aliases = select(MerchantSlugAlias.merchant_id).where(MerchantSlugAlias.slug == slug)
    if merchant_id is not None:
        current = current.where(Merchant.id != merchant_id)
        aliases = aliases.where(MerchantSlugAlias.merchant_id != merchant_id)
    return await db.scalar(current) is not None or await db.scalar(aliases) is not None


async def prepare_slug_change(db, merchant, new_slug):
    if new_slug == merchant.slug:
        return
    if is_reserved_slug(new_slug):
        raise AppError("RESOURCE_CONFLICT", "That link name is unavailable.", 409)
    await lock_slug(db, new_slug)
    if await slug_in_use(db, new_slug, merchant.id):
        raise AppError("RESOURCE_CONFLICT", "That link name is unavailable.", 409)
    await db.execute(delete(MerchantSlugAlias).where(
        MerchantSlugAlias.slug == new_slug, MerchantSlugAlias.merchant_id == merchant.id,
    ))
    if not merchant.slug.startswith("draft-"):
        db.add(MerchantSlugAlias(slug=merchant.slug, merchant_id=merchant.id))
