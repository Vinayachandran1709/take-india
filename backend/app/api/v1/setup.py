from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.operations import cancel_owner_booking
from app.api.v1.services import apply_merchant_policy, lock_merchant_policy
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import Booking, ImportRun, MerchantFaq, OperatingHour, Service
from app.schemas.api import ServiceCreate

router = APIRouter(prefix="/merchants/me/setup", tags=["owner setup"])


class SetupMark(BaseModel):
    mark: Literal[
        "no_advance", "starting_new", "link_copied", "installed", "start_test", "hide", "show"
    ]
    request_id: UUID


class MultiService(BaseModel):
    request_id: UUID
    rows: list[ServiceCreate] = Field(min_length=1, max_length=50)


def status_query(owner):
    return select(
        select(Service.id)
        .where(Service.merchant_id == owner, Service.is_active.is_(True))
        .exists(),
        select(OperatingHour.id).where(OperatingHour.merchant_id == owner).exists(),
        select(MerchantFaq.id)
        .where(MerchantFaq.merchant_id == owner, MerchantFaq.is_active.is_(True))
        .offset(2)
        .exists(),
        select(Booking.id).where(Booking.merchant_id == owner, Booking.source == "OWNER").exists(),
        select(ImportRun.id)
        .where(ImportRun.merchant_id == owner, ImportRun.kind == "CLIENTS")
        .exists(),
        select(Booking.id).where(Booking.merchant_id == owner, Booking.source == "STORE").exists(),
    )


def tested_since(marks):
    return datetime.fromisoformat(marks["start_test"]) if marks.get("start_test") else None


async def setup_summary(db, merchant):
    service, schedule, questions, manual, imported, tested = (
        await db.execute(status_query(merchant.id))
    ).one()
    marks = merchant.setup_marks or {}
    started = tested_since(marks)
    candidate = None
    if started:
        candidate = await db.scalar(
            select(Booking)
            .where(
                Booking.merchant_id == merchant.id,
                Booking.source == "STORE",
                Booking.created_at >= started,
                Booking.booking_status.in_(
                    ("CONFIRMED", "PENDING_PAYMENT", "PAYMENT_UNDER_REVIEW")
                ),
            )
            .order_by(Booking.created_at.desc(), Booking.id)
            .limit(1)
        )
    steps = [
        bool(merchant.business_vertical),
        bool(merchant.business_name and merchant.city and merchant.phone_number and merchant.slug),
        service,
        schedule,
        bool(merchant.upi_id and merchant.upi_payee_name) or bool(marks.get("no_advance")),
        questions,
        manual or imported or bool(marks.get("starting_new")),
        tested
        and bool(marks.get("link_copied"))
        and merchant.alert_phone_is_verified
        and bool(marks.get("installed")),
    ]
    return {
        "steps": steps,
        "completed": sum(steps),
        "hidden": merchant.setup_hidden_at is not None,
        "store_url": get_settings().public_storefront_url.rstrip("/") + "/" + merchant.slug,
        "go_live": {
            "test_booking": tested,
            "link_copied": bool(marks.get("link_copied")),
            "alerts": merchant.alert_phone_is_verified,
            "installed": bool(marks.get("installed")),
        },
        "candidate": {"id": candidate.id, "reference": candidate.booking_reference}
        if candidate
        else None,
    }


@router.get("")
async def view_setup(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await setup_summary(db, merchant)


@router.put("/mark")
async def mark_setup(
    body: SetupMark,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    clock: CurrentClock,
):
    response.headers["Cache-Control"] = "no-store"
    merchant = await lock_merchant_policy(merchant, db)
    marks = dict(merchant.setup_marks or {})
    prior = marks.get("last_request_id")
    if prior == str(body.request_id):
        return await setup_summary(db, merchant)
    now = clock()
    if body.mark in {"hide", "show"}:
        merchant.setup_hidden_at = now if body.mark == "hide" else None
    else:
        marks[body.mark] = now.isoformat()
    marks["last_request_id"] = str(body.request_id)
    merchant.setup_marks = marks
    await db.commit()
    return await setup_summary(db, merchant)


@router.post("/test/{booking_id}/cancel")
async def cancel_setup_test(
    booking_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    await lock_merchant_policy(merchant, db)
    started = tested_since(merchant.setup_marks or {})
    if started is None or not await db.scalar(
        select(Booking.id).where(
            Booking.id == booking_id,
            Booking.merchant_id == merchant.id,
            Booking.source == "STORE",
            Booking.created_at >= started,
        )
    ):
        raise AppError("NOT_FOUND", "Test booking not found.", 404)
    return await cancel_owner_booking(booking_id, merchant, db, clock)


@router.post("/services")
async def save_many_services(
    body: MultiService,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    merchant = await lock_merchant_policy(merchant, db)
    lookup = select(ImportRun).where(
        ImportRun.merchant_id == merchant.id, ImportRun.request_id == body.request_id
    )
    prior = await db.scalar(lookup)
    if prior is not None:
        if prior.kind != "SERVICES":
            raise AppError("INVALID_REQUEST", "Open the service form again.", 409)
        return {"created": prior.rows_created}
    for row in body.rows:
        if row.booking_mode != "APPOINTMENT" or row.advance_token_amount or row.staff_member_ids:
            raise AppError("INVALID_SERVICE", "Use basic appointments in this list.", 400)
        entry = row.model_dump(exclude={"staff_member_ids"})
        apply_merchant_policy(merchant, entry)
        db.add(Service(merchant_id=merchant.id, **entry))
    saved = ImportRun(
        merchant_id=merchant.id,
        request_id=body.request_id,
        kind="SERVICES",
        rows_created=len(body.rows),
        rows_updated=0,
    )
    db.add(saved)
    await db.commit()
    return {"created": saved.rows_created}
