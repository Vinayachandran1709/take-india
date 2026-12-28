"""Public links and editable owner drafts. No group or customer messages are sent."""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.exceptions import AppError
from app.models import BatchSchedule, PlanOffer, ScheduleException, Service
from app.services.availability_service import get_availability
from app.services.display import date_text
from app.services.next_visits import store_url
from app.services.quick_add import business_date
from app.services.schedule_exceptions import daily_sessions

router = APIRouter(prefix="/merchants/me/share", tags=["owner share"])


@router.get("/free-times")
async def free_times(
    service_id: UUID,
    day: date,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    service = await db.scalar(
        select(Service).where(
            Service.merchant_id == merchant.id,
            Service.id == service_id,
            Service.is_active.is_(True),
        )
    )
    if service is None:
        raise AppError("NOT_FOUND", "Service not found", 404)
    today = business_date(merchant, clock())
    if day < today:
        raise AppError("INVALID_DATE", "Choose today or a later date", 400)
    slots, _ = await get_availability(db, merchant, service, day, clock, customer=True)
    times = [format_time(item["start_time"]) for item in slots if item["available"]][:8]
    link = f"{store_url(merchant)}/services/{service.id}?date={day.isoformat()}"
    label = (
        "today"
        if day == today
        else "tomorrow"
        if day == today + timedelta(days=1)
        else date_text(day, today, weekday=True)
    )
    text = (
        f"Free {label} for {service.title}: {', '.join(times)}. Book here: {link}"
        if times
        else ""
    )
    return {
        "text": text or "No free times on this day.",
        "url": link,
        "available": bool(times),
    }


def format_time(value):
    hour, minute = map(int, value[:5].split(":"))
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


@router.get("/group")
async def group_update(
    kind: Literal["tomorrow", "CHANGE_SESSION", "CANCEL_SESSION", "BLOCK_DAY", "BLOCK_HOURS"],
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    exception_id: UUID | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    if kind == "tomorrow":
        day = business_date(merchant, clock()) + timedelta(days=1)
        sessions = await daily_sessions(db, merchant.id, day)
        names = (
            dict(
                (
                    await db.execute(
                        select(Service.id, Service.title).where(
                            Service.merchant_id == merchant.id,
                            Service.id.in_([item.service_id for item in sessions]),
                        )
                    )
                ).all()
            )
            if sessions
            else {}
        )
        lines = [
            f"{format_time(item.start_time.isoformat())} · {names[item.service_id]}"
            for item in sessions
            if item.service_id in names
        ]
        text = f"Tomorrow at {merchant.business_name}:\n" + (
            "\n".join(lines) if lines else "No classes scheduled."
        )
        text += f"\n\n{store_url(merchant)}"
    else:
        change = await db.scalar(
            select(ScheduleException).where(
                ScheduleException.merchant_id == merchant.id,
                ScheduleException.id == exception_id,
                ScheduleException.kind == kind,
                ScheduleException.is_active.is_(True),
            )
        )
        if change is None:
            raise AppError("NOT_FOUND", "Choose a saved schedule change", 404)
        day = date_text(change.booking_date, business_date(merchant, clock()), weekday=True)
        if kind in {"CHANGE_SESSION", "CANCEL_SESSION"}:
            row = (await db.execute(
                select(BatchSchedule.start_time, Service.title).join(Service, (
                    (Service.id == BatchSchedule.service_id)
                    & (Service.merchant_id == BatchSchedule.merchant_id)
                )).where(
                    BatchSchedule.merchant_id == merchant.id,
                    BatchSchedule.id == change.batch_schedule_id,
                )
            )).one_or_none()
            if row is None:
                raise AppError("NOT_FOUND", "Choose a saved class change", 404)
            start, title = row
            old_time = format_time(start.isoformat())
            if kind == "CANCEL_SESSION":
                text = f"{title} on {day}, {old_time} is cancelled."
            elif change.start_time and change.start_time != start:
                new_time = format_time(change.start_time.isoformat())
                text = f"{title} on {day} moves from {old_time} to {new_time}."
            else:
                text = f"{title} on {day}, {old_time} has changed. Check the timetable."
        else:
            window = (
                " from "
                + format_time(change.start_time.isoformat())
                + " to "
                + format_time(change.end_time.isoformat())
                if change.start_time
                else ""
            )
            text = f"{merchant.business_name} is closed on {day}{window}."
    return {"text": text}


@router.get("/choices")
async def share_choices(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    services = (
        await db.execute(
            select(Service.id, Service.title)
            .where(
                Service.merchant_id == merchant.id,
                Service.is_active.is_(True),
            )
            .order_by(Service.title)
        )
    ).all()
    plans = (
        await db.execute(
            select(PlanOffer.id, PlanOffer.name)
            .where(
                PlanOffer.merchant_id == merchant.id,
                PlanOffer.is_active.is_(True),
                PlanOffer.show_on_store.is_(True),
            )
            .order_by(PlanOffer.name)
        )
    ).all()
    return [{"id": item, "title": title, "type": "services"} for item, title in services] + [
        {"id": item, "title": title, "type": "plans"} for item, title in plans
    ]
