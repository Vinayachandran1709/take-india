"""Follow-up dates and public links that carry only service choices."""

from datetime import timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from app.core.config import get_settings
from app.models import NextVisit


async def next_visit_booked(db, booking):
    if booking.person_id is not None:
        await db.execute(update(NextVisit).where(
            NextVisit.merchant_id == booking.merchant_id, NextVisit.person_id == booking.person_id,
            NextVisit.service_id == booking.service_id, NextVisit.status == "WAITING",
        ).values(status="BOOKED", booked_booking_id=booking.id))


async def next_visit_cancelled(db, booking, merchant, now):
    linked = await db.scalar(select(NextVisit).where(
        NextVisit.merchant_id == merchant.id, NextVisit.booked_booking_id == booking.id,
        NextVisit.status == "BOOKED",
    ).with_for_update())
    if linked is None:
        return
    old = now.astimezone(ZoneInfo(merchant.timezone)).date() - timedelta(days=14)
    replacement = await db.scalar(select(NextVisit.id).where(
        NextVisit.merchant_id == merchant.id, NextVisit.person_id == linked.person_id,
        NextVisit.service_id == linked.service_id, NextVisit.status == "WAITING",
    ))
    linked.status = "WAITING" if linked.due_on >= old and replacement is None else "CLOSED"
    linked.closed_at = now if linked.status == "CLOSED" else None
    linked.booked_booking_id = None


def store_url(merchant):
    return f"{get_settings().public_storefront_url.rstrip('/')}/{merchant.slug}"


def again_url(merchant, service_id, *, staff=None, items=()):
    query = [("again", 1)]
    if staff:
        query.append(("staff", str(staff)))
    for item in items or ():
        # Older snapshots may only retain the label.
        identifier = item.get("option_id")
        if identifier and item.get("kind") in {"service", "add_on"}:
            query.append(("variant" if item["kind"] == "service" else "addon", identifier))
    return f"{store_url(merchant)}/services/{service_id}?{urlencode(query)}"
