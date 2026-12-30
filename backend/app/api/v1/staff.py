import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response, status
from sqlalchemy import and_, func, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.services import lock_merchant_policy
from app.core.clock import require_aware_utc
from app.core.exceptions import AppError
from app.models import Booking, StaffMember
from app.schemas.api import StaffCreate, StaffOut, StaffUpdate
from app.services.availability_service import occupying_booking

router = APIRouter(prefix="/staff", tags=["staff"])


async def scoped_staff(
    staff_id: uuid.UUID, merchant_id: uuid.UUID, db: DatabaseSession
) -> StaffMember:
    staff = await db.scalar(
        select(StaffMember).where(
            StaffMember.id == staff_id, StaffMember.merchant_id == merchant_id
        )
    )
    if staff is None:
        raise AppError("NOT_FOUND", "Staff member not found", 404)
    return staff


def future_staff_bookings(merchant, staff_id, now):
    """Open bookings of this person that have not started, in the business timezone."""
    now = require_aware_utc(now)
    local = now.astimezone(ZoneInfo(merchant.timezone))
    return and_(
        Booking.merchant_id == merchant.id,
        Booking.staff_member_id == staff_id,
        occupying_booking(now),
        or_(Booking.booking_date > local.date(), and_(
            Booking.booking_date == local.date(),
            Booking.start_time > local.time().replace(tzinfo=None),
        )),
    )


async def refuse_with_future_bookings(db, merchant, staff, now):
    count = int(await db.scalar(
        select(func.count(Booking.id)).where(future_staff_bookings(merchant, staff.id, now))
    ) or 0)
    if count:
        noun = "future booking" if count == 1 else "future bookings"
        those = "it" if count == 1 else "them"
        raise AppError(
            "STAFF_HAS_BOOKINGS",
            f"{staff.name} has {count} {noun}. Move or cancel {those} first.",
            409,
            {"count": count, "staff_id": str(staff.id)},
        )


@router.get("", response_model=list[StaffOut])
async def list_staff(merchant: CurrentMerchant, db: DatabaseSession) -> list[StaffMember]:
    return list(
        await db.scalars(
            select(StaffMember)
            .where(StaffMember.merchant_id == merchant.id)
            .order_by(StaffMember.created_at, StaffMember.id)
        )
    )


@router.post("", response_model=StaffOut, status_code=status.HTTP_201_CREATED)
async def create_staff(
    payload: StaffCreate, merchant: CurrentMerchant, db: DatabaseSession
) -> StaffMember:
    await lock_merchant_policy(merchant, db)
    staff = StaffMember(merchant_id=merchant.id, name=payload.name, is_active=True)
    db.add(staff)
    await db.commit()
    await db.refresh(staff)
    return staff


@router.patch("/{staff_id}", response_model=StaffOut)
async def update_staff(
    staff_id: uuid.UUID,
    payload: StaffUpdate,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
) -> StaffMember:
    await lock_merchant_policy(merchant, db)
    staff = await scoped_staff(staff_id, merchant.id, db)
    if staff.is_active and payload.is_active is False:
        await refuse_with_future_bookings(db, merchant, staff, clock())
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "weekly_hours":
            value = payload.model_dump(mode="json")[field]
        setattr(staff, field, value)
    await db.commit()
    await db.refresh(staff)
    return staff


@router.delete("/{staff_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_staff(
    staff_id: uuid.UUID, merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock
) -> Response:
    await lock_merchant_policy(merchant, db)
    staff = await scoped_staff(staff_id, merchant.id, db)
    await refuse_with_future_bookings(db, merchant, staff, clock())
    staff.is_active = False
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

