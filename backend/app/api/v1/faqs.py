"""Scoped and atomic replacement of a business's common questions."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, select

from app.api.dependencies import CurrentMerchant, DatabaseSession, require_billing_access
from app.api.v1.services import lock_merchant_policy
from app.models import MerchantFaq
from app.schemas.faqs import Faq, FaqList

router = APIRouter(
    prefix="/merchants/me/faqs", tags=["questions"],
    dependencies=[Depends(require_billing_access)],
)


@router.get("", response_model=list[Faq])
async def questions(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return list(await db.scalars(
        select(MerchantFaq).where(MerchantFaq.merchant_id == merchant.id)
        .order_by(MerchantFaq.sort_order, MerchantFaq.id)
    ))


@router.put("", response_model=list[Faq])
async def replace_questions(
    payload: FaqList, merchant: CurrentMerchant, db: DatabaseSession, response: Response
):
    response.headers["Cache-Control"] = "no-store"
    merchant = await lock_merchant_policy(merchant, db)
    await db.execute(delete(MerchantFaq).where(MerchantFaq.merchant_id == merchant.id))
    db.add_all([
        MerchantFaq(merchant_id=merchant.id, sort_order=index, **item.model_dump())
        for index, item in enumerate(payload.root)
    ])
    await db.commit()
    return payload.root
