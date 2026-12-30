"""Daily owner operations, always scoped to the authenticated merchant."""

import csv
import io
from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.orm import aliased

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.staff import future_staff_bookings
from app.core.clock import require_aware_utc
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.management_token import new_management_token
from app.core.verticals import is_clinic
from app.models import (
    Booking,
    BookingGuest,
    BookingManagementLink,
    ClientMessage,
    ClientPlan,
    Customer,
    CustomerMessageTask,
    Merchant,
    MoneyEntry,
    NextVisit,
    Person,
    PlanUse,
    ScheduleException,
    Service,
    StaffMember,
)
from app.models.enums import BookingStatus
from app.schemas.api import AvailabilityResponse
from app.schemas.operations import (
    AttendanceRequest,
    BookingCalendar,
    BookingMoney,
    BookingPage,
    CalendarDay,
    CustomerItem,
    CustomerPage,
    FinishVisitRequest,
    OwnerBooking,
    OwnerCancelRequest,
    OwnerRescheduleRequest,
    ReceiptRequest,
    RefundResolutionRequest,
    SeriesVisit,
)
from app.services.availability_service import booking_move_availability, local_datetime
from app.services.booking_changes import move_booking
from app.services.booking_service import resolve_person
from app.services.change_policy import cancel_booking
from app.services.consents import message_consent, offers_consent
from app.services.customer_messages import (
    COME_BACK,
    MessageKind,
    add_message_task,
    message_allowed,
    preview,
    supersede_message_tasks,
    task_query,
)
from app.services.display import date_text, first_name, service_words, wa_link, when_text
from app.services.finish_visit import adjust_booking_session, finish_visit, undo_visit
from app.services.money_entries import record_booking_money, visit_snapshot, void_visit_money
from app.services.next_visits import again_url, next_visit_booked, next_visit_cancelled, store_url
from app.services.payment_policy import can_retain
from app.services.qr import qr_data_uri
from app.services.quick_add import business_date
from app.services.upi import effective_booking_status

router = APIRouter(prefix="/merchants/me", tags=["owner operations"])


@router.get("/available-slots", response_model=AvailabilityResponse)
async def owner_available_slots(
    response: Response,
    service_id: UUID,
    db: DatabaseSession,
    clock: CurrentClock,
    merchant: CurrentMerchant,
    booking_date: Annotated[date, Query(alias="date")],
    variant_id: UUID | None = None,
    add_on_ids: Annotated[list[UUID] | None, Query(max_length=3)] = None,
    additional_service_ids: Annotated[list[UUID] | None, Query(max_length=3)] = None,
):
    from app.api.v1.storefront import public_service, service_availability

    response.headers["Cache-Control"] = "no-store"
    service = await public_service(merchant, service_id, db)
    return await service_availability(
        merchant,
        service,
        db,
        clock,
        booking_date,
        variant_id,
        add_on_ids,
        additional_service_ids, customer=False,
    )


def literal_search(value: str) -> str:
    return "%" + value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def owner_booking_query(merchant_id: UUID):
    other = aliased(Booking)
    reference_used = select(other.id).where(
        other.merchant_id == Booking.merchant_id, other.id != Booking.id,
        func.upper(func.replace(other.payment_txn_ref, " ", "")) ==
        func.upper(func.replace(Booking.payment_txn_ref, " ", "")),
    ).correlate(Booking).exists()
    return (
        select(Booking, Service.title, Customer.full_name, Customer.phone_number, StaffMember.name,
            select(CustomerMessageTask.kind).where(
                CustomerMessageTask.booking_id == Booking.id,
                CustomerMessageTask.merchant_id == Booking.merchant_id,
                CustomerMessageTask.status == "PENDING",
            ).correlate(Booking).scalar_subquery(),
            select(CustomerMessageTask.kind).where(
                CustomerMessageTask.booking_id == Booking.id,
                CustomerMessageTask.merchant_id == Booking.merchant_id,
                CustomerMessageTask.status != "SUPERSEDED",
            ).order_by(CustomerMessageTask.created_at.desc(), CustomerMessageTask.id.desc())
            .limit(1).correlate(Booking).scalar_subquery(),
            reference_used,
        )
        .outerjoin(
            StaffMember,
            and_(
                StaffMember.id == Booking.staff_member_id,
                StaffMember.merchant_id == Booking.merchant_id,
            ),
        )
        .join(
            Service,
            and_(
                Service.id == Booking.service_id,
                Service.merchant_id == Booking.merchant_id,
            ),
        )
        .join(
            Customer,
            and_(
                Customer.id == Booking.customer_id,
                Customer.merchant_id == Booking.merchant_id,
            ),
        )
        .where(Booking.merchant_id == merchant_id)
    )


def can_correct(booking, now):
    from datetime import timedelta

    marked = getattr(booking, "attendance_marked_at", None)
    return (
        booking.booking_status in {BookingStatus.COMPLETED, BookingStatus.NO_SHOW}
        and marked is not None
        and marked <= now < marked + timedelta(hours=24)
    )


def owner_booking(row, now, merchant) -> OwnerBooking:
    booking, title, name, phone, *staff = row
    last_kind = staff[2] if len(staff) > 2 else None
    can_message = getattr(booking, "whatsapp_consent_at", None) is not None
    return OwnerBooking(
        is_demo=getattr(booking, "is_demo", False),
        client_plan_id=getattr(booking, "client_plan_id", None),
        source=getattr(booking, "source", None) or "STORE",
        seats=getattr(booking, "seats", None) or 1,
        batch_schedule_id=getattr(booking, "batch_schedule_id", None),
        series_id=getattr(booking, "series_id", None),
        id=booking.id,
        booking_reference=booking.booking_reference,
        service_id=booking.service_id,
        service_title=getattr(booking, "service_title", None) or title,
        staff_name=staff[0] if staff else None,
        intake_responses=getattr(booking, "custom_field_responses", {}) or {},
        can_retain=can_retain(booking, merchant.timezone),
        review_may_retain=getattr(booking, "advance_status", None) == "CLAIMED" and can_retain(
            booking, merchant.timezone, include_pending_claim=True,
        ),
        can_message=can_message,
        last_message_kind=last_kind if (
            can_message and last_kind and message_allowed(last_kind, booking, merchant, now)
        ) else None,
        pending_message_kind=staff[1] if len(staff) > 1 else None,
        payment_claimed_at=getattr(booking, "payment_claimed_at", None),
        can_send_reminder=message_allowed("REMINDER", booking, merchant, now),
        can_send_payment_link=message_allowed("PAYMENT_LINK", booking, merchant, now),
        refund_resolution=getattr(booking, "refund_resolution", None),
        appointment_items=getattr(booking, "appointment_items", None),
        staff_member_id=getattr(booking, "staff_member_id", None),
        customer_name=getattr(booking, "customer_display_name", None) or name,
        customer_note=None if is_clinic(merchant) else getattr(booking, "customer_note", None),
        staff_requested=getattr(booking, "staff_requested", None),
        can_mark_attendance=(
            booking.booking_status == BookingStatus.CONFIRMED
            and (getattr(booking, "seats", None) or 1) == 1
            and local_datetime(booking.booking_date, booking.start_time, merchant.timezone)
            <= require_aware_utc(now)
        ),
        can_correct=(getattr(booking, "seats", None) or 1) == 1 and can_correct(booking, now),
        customer_phone=phone,
        booking_date=booking.booking_date,
        start_time=booking.start_time,
        end_time=booking.end_time,
        booking_status=effective_booking_status(booking, now),
        payment_status=booking.payment_status,
        total_amount=booking.total_amount,
        amount_paid=booking.amount_paid,
        payment_review_required=booking.payment_review_required,
        refund_due=getattr(booking, "refund_due", False),
        advance_status=getattr(booking, "advance_status", "PAY_AT_VENUE"),
        amount_to_pay=getattr(booking, "amount_to_pay", 0),
        hold_expires_at=getattr(booking, "hold_expires_at", None),
        payment_txn_ref=getattr(booking, "payment_txn_ref", None),
        reference_used_before=bool(staff[3]) if len(staff) > 3 else False,
    )



@router.get("/calendar", response_model=BookingCalendar)
async def owner_calendar(
    merchant: CurrentMerchant, db: DatabaseSession, response: Response, clock: CurrentClock,
    first: Annotated[date | None, Query(alias="from")] = None,
    last: Annotated[date | None, Query(alias="to")] = None,
) -> BookingCalendar:
    response.headers["Cache-Control"] = "no-store"
    today = require_aware_utc(clock()).astimezone(ZoneInfo(merchant.timezone)).date()
    first = first or today
    last = last or first + timedelta(days=6)
    span = (last - first).days + 1
    if not 1 <= span <= 42:
        raise AppError("INVALID_DATE_RANGE", "Choose up to 42 days", 422)
    rows = await db.execute(select(Booking.booking_date, func.count(Booking.id)).where(
        Booking.merchant_id == merchant.id, Booking.booking_date.between(first, last),
        Booking.booking_status.in_((BookingStatus.CONFIRMED, BookingStatus.PAYMENT_UNDER_REVIEW,
                                    BookingStatus.COMPLETED, BookingStatus.NO_SHOW)),
    ).group_by(Booking.booking_date))
    counts = dict(rows.all())
    closures = await db.scalars(select(ScheduleException.booking_date).where(
        ScheduleException.merchant_id == merchant.id,
        ScheduleException.booking_date.between(first, last),
        ScheduleException.kind.in_(("BLOCK_DAY", "BLOCK_HOURS")),
        ScheduleException.is_active.is_(True),
    ).distinct())
    closed = set(closures)
    days = [first + timedelta(days=offset) for offset in range(span)]
    return BookingCalendar(today=today, days=[
        CalendarDay(date=day, visits=counts.get(day, 0), closed=day in closed) for day in days
    ])


async def owner_booking_detail(row, merchant, db, now):
    booking, _, customer_name, *_ = row
    item = owner_booking(row, now, merchant)
    info = (await db.execute(select(
        Person.name, ClientPlan.name, NextVisit.due_on,
    ).select_from(Booking).outerjoin(Person, and_(
        Person.id == Booking.person_id, Person.merchant_id == Booking.merchant_id,
    )).outerjoin(ClientPlan, and_(
        ClientPlan.id == Booking.client_plan_id, ClientPlan.merchant_id == Booking.merchant_id,
    )).outerjoin(NextVisit, and_(
        NextVisit.person_id == Booking.person_id, NextVisit.service_id == Booking.service_id,
        NextVisit.merchant_id == Booking.merchant_id, NextVisit.status == "WAITING",
    )).where(Booking.id == booking.id, Booking.merchant_id == merchant.id))).one()
    entries = list(await db.scalars(select(MoneyEntry).where(
        MoneyEntry.booking_id == booking.id, MoneyEntry.merchant_id == merchant.id,
        MoneyEntry.voided_at.is_(None),
    ).order_by(MoneyEntry.received_on, MoneyEntry.id).limit(50)))
    peers = []
    if booking.series_id is not None:
        peers = list(await db.scalars(select(Booking).where(
            Booking.merchant_id == merchant.id, Booking.series_id == booking.series_id,
            Booking.id != booking.id,
        ).order_by(Booking.booking_date, Booking.start_time, Booking.id).limit(23)))
    client = await db.scalar(select(Customer).where(
        Customer.id == booking.customer_id, Customer.merchant_id == merchant.id,
    ))
    item.client_name = customer_name
    item.customer_id = booking.customer_id
    item.person_id = booking.person_id
    item.repeat_after_days = await db.scalar(select(Service.repeat_after_days).where(
        Service.id == booking.service_id, Service.merchant_id == merchant.id,
    ))
    item.offers_consent = bool(client and offers_consent(client))
    item.can_message = bool(client and message_consent(client))
    item.again_url = again_url(
        merchant, booking.service_id, staff=booking.staff_member_id,
        items=booking.appointment_items,
    )
    item.can_request_review = bool(merchant.review_url and booking.booking_status == "COMPLETED")
    if booking.client_plan_id:
        plan = await db.scalar(select(ClientPlan).where(
            ClientPlan.id == booking.client_plan_id, ClientPlan.merchant_id == merchant.id,
        ))
        if plan and plan.kind == "SESSIONS":
            used = await db.scalar(select(func.sum(PlanUse.sessions)).where(
                PlanUse.client_plan_id == plan.id, PlanUse.merchant_id == merchant.id,
            ))
            item.plan_sessions_left = plan.sessions_total - int(used or 0)
            item.plan_no_show_counts = plan.no_show_counts
    item.person_name, item.plan_name, item.next_visit_on = info
    item.money = [
        BookingMoney(id=entry.id, amount=entry.amount, received_on=entry.received_on,
                     method=entry.method, kind=entry.kind,
                     can_void=entry.kind == "VISIT" and bool(entry.before)
                     and now - entry.created_at <= timedelta(hours=24)) for entry in entries
    ]
    item.series_visits = [
        SeriesVisit(id=peer.id, date=peer.booking_date, start=peer.start_time,
                    status=peer.booking_status) for peer in peers
    ]
    return item
@router.get("/bookings/{booking_id}", response_model=OwnerBooking)
async def get_owner_booking(
    booking_id: UUID, merchant: CurrentMerchant, db: DatabaseSession,
    clock: CurrentClock, response: Response,
) -> OwnerBooking:
    response.headers["Cache-Control"] = "no-store"
    row = (await db.execute(
        owner_booking_query(merchant.id).where(Booking.id == booking_id)
    )).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "Booking not found", 404)
    return await owner_booking_detail(row, merchant, db, clock())


@router.get("/bookings/{booking_id}/available-slots", response_model=AvailabilityResponse)
async def owner_move_slots(
    booking_id: UUID, date: date, merchant: CurrentMerchant, db: DatabaseSession,
    clock: CurrentClock, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    booking = await db.scalar(select(Booking).where(
        Booking.id == booking_id, Booking.merchant_id == merchant.id,
    ))
    if booking is None:
        raise AppError("NOT_FOUND", "Booking not found", 404)
    service = await db.scalar(select(Service).where(
        Service.id == booking.service_id, Service.merchant_id == merchant.id,
    ))
    if (
        booking.booking_status != BookingStatus.CONFIRMED
        or service is None
        or not service.is_active
    ):
        raise AppError("SLOT_UNAVAILABLE", "This booking cannot be moved.", 409)
    slots = await booking_move_availability(
        db, merchant, service, booking, date, clock(), customer=False,
    )
    return AvailabilityResponse(
        service_id=service.id, booking_mode=service.booking_mode, date=date, available_slots=slots,
    )


@router.get("/bookings", response_model=BookingPage)
async def list_owner_bookings(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
    period: Literal["today", "upcoming", "past", "all"] = "today",
    booking_status: BookingStatus | None = None,
    search: str = Query(default="", max_length=120),
    needs_verification: bool = False,
    refund_due: bool = False,
    class_schedule_id: UUID | None = None,
    class_date: date | None = None,
    booking_date: Annotated[date | None, Query(alias="date")] = None,
    future_staff_id: UUID | None = None,
    offset: int = Query(default=0, ge=0, le=1_000_000),
    limit: int = Query(default=25, ge=1, le=100),
) -> BookingPage:
    response.headers["Cache-Control"] = "no-store"
    today = require_aware_utc(clock()).astimezone(ZoneInfo(merchant.timezone)).date()
    query = owner_booking_query(merchant.id)
    if class_schedule_id is not None:
        query = query.where(Booking.batch_schedule_id == class_schedule_id)
    if class_date is not None:
        query = query.where(Booking.booking_date == class_date)
    if booking_date is not None:
        query = query.where(Booking.booking_date == booking_date)
    if future_staff_id is not None:
        query = query.where(future_staff_bookings(merchant, future_staff_id, clock()))
    if period == "today":
        query = query.where(Booking.booking_date == today)
    elif period == "upcoming":
        query = query.where(Booking.booking_date > today)
    elif period == "past":
        query = query.where(Booking.booking_date < today)
    if booking_status is not None:
        expired_hold = and_(
            Booking.booking_status == BookingStatus.PENDING_PAYMENT,
            Booking.hold_expires_at <= require_aware_utc(clock()),
        )
        if booking_status == BookingStatus.EXPIRED:
            query = query.where(or_(Booking.booking_status == BookingStatus.EXPIRED, expired_hold))
        elif booking_status == BookingStatus.PENDING_PAYMENT:
            query = query.where(
                Booking.booking_status == booking_status,
                Booking.hold_expires_at > require_aware_utc(clock()),
            )
        else:
            query = query.where(Booking.booking_status == booking_status)
    if needs_verification:
        query = query.where(Booking.payment_review_required.is_(True))
    if refund_due:
        query = query.where(Booking.refund_due.is_(True))
    if search.strip():
        pattern = literal_search(search)
        query = query.where(
            or_(
                *[
                    column.ilike(pattern, escape="\\")
                    for column in (
                        Booking.booking_reference,
                        func.coalesce(Booking.service_title, Service.title),
                        func.coalesce(Booking.customer_display_name, Customer.full_name),
                        Customer.phone_number,
                    )
                ]
            )
        )
    total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    ordering = (Booking.booking_date, Booking.start_time, Booking.id)
    if period == "past":
        ordering = tuple(column.desc() for column in ordering)
    rows = await db.execute(query.order_by(*ordering).offset(offset).limit(limit))
    return BookingPage(
        items=[owner_booking(row, clock(), merchant) for row in rows.all()],
        total=total,
        offset=offset,
        limit=limit,
        timezone=merchant.timezone,
        merchant_slug=merchant.slug,
    )


def require_single_guest_attendance(booking):
    if (getattr(booking, "seats", None) or 1) > 1:
        raise AppError("GROUP_ATTENDANCE", "Mark each person's attendance on the class page", 409)


@router.post("/bookings/{booking_id}/attendance")
async def mark_attendance(
    booking_id: UUID,
    payload: AttendanceRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
) -> dict[str, str]:
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    booking = await db.scalar(
        select(Booking)
        .where(
            Booking.id == booking_id,
            Booking.merchant_id == merchant.id,
        )
        .with_for_update()
    )
    if booking is None:
        raise AppError("NOT_FOUND", "Booking not found", 404)
    require_single_guest_attendance(booking)
    target = BookingStatus.COMPLETED if payload.attended else BookingStatus.NO_SHOW
    if booking.booking_status == target:
        return {"booking_status": target.value}
    correction = booking.booking_status != BookingStatus.CONFIRMED
    if correction and not (payload.confirm_correction and can_correct(booking, clock())):
        raise AppError(
            "INVALID_STATE", "Confirm a correction within 24 hours of marking attendance.", 409
        )
    now = require_aware_utc(clock())
    starts_at = local_datetime(booking.booking_date, booking.start_time, merchant.timezone)
    if starts_at > now:
        raise AppError("INVALID_STATE", "Attendance can be marked after the booking starts", 409)
    customer = await db.scalar(
        select(Customer)
        .where(
            Customer.id == booking.customer_id,
            Customer.merchant_id == merchant.id,
        )
        .with_for_update()
    )
    if not correction:
        booking.attendance_marked_at = now
    booking.booking_status = target
    await adjust_booking_session(db, booking, target)
    await supersede_message_tasks(db, booking, now)
    await db.flush()
    if customer is not None and (payload.attended or correction):
        customer.last_visit_date = await db.scalar(
            select(func.max(Booking.booking_date)).where(
                Booking.customer_id == customer.id,
                Booking.merchant_id == merchant.id,
                Booking.booking_status == BookingStatus.COMPLETED,
            )
        )
    await db.commit()
    return {"booking_status": target.value}


async def owned_booking(db, merchant, booking_id):
    await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
    row = (
        await db.execute(
            select(Booking, Service)
            .join(
                Service,
                and_(
                    Service.id == Booking.service_id,
                    Service.merchant_id == Booking.merchant_id,
                ),
            )
            .where(Booking.id == booking_id, Booking.merchant_id == merchant.id)
            .with_for_update(of=Booking)
        )
    ).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "Booking not found", 404)
    return row[0], row[1]


@router.post("/bookings/{booking_id}/finish")
async def finish_owner_visit(
    booking_id: UUID, payload: FinishVisitRequest, merchant: CurrentMerchant,
    db: DatabaseSession, clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    require_single_guest_attendance(booking)
    await finish_visit(db, merchant, booking, payload, require_aware_utc(clock()))
    await db.commit()
    return {"booking_status": booking.booking_status, "amount_paid": booking.amount_paid}


@router.post("/bookings/{booking_id}/attendance/undo")
async def undo_owner_visit(
    booking_id: UUID, merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    require_single_guest_attendance(booking)
    await undo_visit(db, booking, require_aware_utc(clock()))
    await db.commit()
    return {"booking_status": booking.booking_status}


@router.post("/bookings/{booking_id}/money/{entry_id}/void")
async def void_owner_money(
    booking_id: UUID, entry_id: UUID, merchant: CurrentMerchant,
    db: DatabaseSession, clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    entry = await db.scalar(select(MoneyEntry).where(
        MoneyEntry.merchant_id == merchant.id, MoneyEntry.booking_id == booking.id,
        MoneyEntry.id == entry_id,
    ).with_for_update())
    if entry is None:
        raise AppError("NOT_FOUND", "Payment entry not found", 404)
    now = require_aware_utc(clock())
    if not entry.voided_at and now - entry.created_at > timedelta(hours=24):
        raise AppError("INVALID_STATE", "Payment can only be corrected within 24 hours", 409)
    await void_visit_money(db, booking, entry, now)
    await db.commit()
    return {"amount_paid": booking.amount_paid}


@router.post("/bookings/{booking_id}/cancel")
async def cancel_owner_booking(
    booking_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    payload: OwnerCancelRequest | None = None,
):
    booking, service = await owned_booking(db, merchant, booking_id)
    if booking.booking_status == BookingStatus.CANCELLED:
        return {"booking_status": "CANCELLED", "refund_due": booking.refund_due}
    if booking.booking_status not in {
        BookingStatus.CONFIRMED,
        BookingStatus.PAYMENT_UNDER_REVIEW,
        BookingStatus.PENDING_PAYMENT,
    }:
        raise AppError("INVALID_STATE", "Only open bookings can be cancelled", 409)
    customer_requested = payload is not None and payload.reason == "CUSTOMER_REQUEST"
    now = clock()
    visits = [booking]
    if payload and payload.this_and_later:
        if booking.series_id is None:
            raise AppError("NO_SERIES", "This booking is not part of a series", 400)
        visits = list(await db.scalars(select(Booking).where(
            Booking.merchant_id == merchant.id, Booking.series_id == booking.series_id,
            or_(Booking.booking_date > booking.booking_date, and_(
                Booking.booking_date == booking.booking_date,
                Booking.start_time >= booking.start_time,
            )),
            Booking.booking_status.in_((BookingStatus.CONFIRMED,
                BookingStatus.PAYMENT_UNDER_REVIEW, BookingStatus.PENDING_PAYMENT)),
        ).order_by(Booking.booking_date, Booking.start_time).with_for_update()))
    for visit in visits:
        visit.cancelled_by_customer = customer_requested
        cancel_booking(visit, now=now)
        await next_visit_cancelled(db, visit, merchant, now)
        if visit.id != booking.id:
            await supersede_message_tasks(db, visit, now)
    kind = "CANCELLED_AS_ASKED" if customer_requested else "CANCELLED_BY_BUSINESS"
    await add_message_task(db, booking, kind, now)
    await db.commit()
    return {"booking_status": "CANCELLED", "refund_due": booking.refund_due}


@router.post("/bookings/{booking_id}/reschedule")
async def reschedule_owner_booking(
    booking_id: UUID,
    payload: OwnerRescheduleRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    booking, service = await owned_booking(db, merchant, booking_id)
    if booking.booking_status != BookingStatus.CONFIRMED:
        raise AppError("INVALID_STATE", "Only confirmed bookings can be rescheduled", 409)
    if (booking.booking_date, booking.start_time) == (
        payload.new_booking_date,
        payload.new_start_time,
    ):
        return {"booking_status": "CONFIRMED"}
    now = require_aware_utc(clock())
    await move_booking(db, booking, service, merchant, payload, now, customer=False)
    await add_message_task(db, booking, "MOVED", now)
    await db.commit()
    return {"booking_status": "CONFIRMED"}


@router.post("/bookings/{booking_id}/payment/received")
async def record_received(
    booking_id: UUID,
    payload: ReceiptRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    if booking.advance_status == "RECEIVED":
        return {"advance_status": "RECEIVED", "refund_due": booking.refund_due}
    now = require_aware_utc(clock())
    is_active_hold = (
        booking.booking_status == BookingStatus.PENDING_PAYMENT
        and booking.advance_status == "AWAITING"
        and booking.hold_expires_at is not None
        and effective_booking_status(booking, now) != BookingStatus.EXPIRED
    )
    is_active_hold = is_active_hold or (
        booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW
        and booking.advance_status == "CLAIMED"
    )
    is_confirmed = booking.booking_status == BookingStatus.CONFIRMED and booking.advance_status in {
        "CLAIMED",
        "PAY_AT_VENUE",
    }
    is_cancelled_claim = (
        booking.booking_status == BookingStatus.CANCELLED
        and booking.advance_status == "CLAIMED"
        and booking.refund_due
    )
    is_late_receipt = (
        effective_booking_status(booking, now) in {BookingStatus.EXPIRED, BookingStatus.CANCELLED}
        and booking.advance_status in {"AWAITING", "NOT_RECEIVED"}
        and booking.amount_to_pay > 0
    )
    if not (is_active_hold or is_confirmed or is_cancelled_claim or is_late_receipt):
        raise AppError(
            "INVALID_STATE",
            "This payment cannot be recorded here. Contact the customer.",
            409,
        )
    if is_late_receipt:
        # Same booking-row lock serializes receipt versus expiry/claim. No capacity
        # restoration, eligibility count, alias, confirmation or owner alert here.
        booking.booking_status = effective_booking_status(booking, now)
        booking.refund_due = True
    if is_active_hold:
        customer = await db.scalar(
            select(Customer)
            .where(
                Customer.id == booking.customer_id,
                Customer.merchant_id == merchant.id,
            )
            .with_for_update()
        )
        if customer is None:
            raise AppError("INVALID_STATE", "Customer record is unavailable", 409)
        customer.total_bookings_count += 1
        booking.booking_status = BookingStatus.CONFIRMED
        booking.hold_expires_at = None
    paid = (
        booking.total_amount if booking.advance_status == "PAY_AT_VENUE" else booking.amount_to_pay
    )
    if paid <= 0:
        raise AppError("INVALID_STATE", "No payment is due for this booking", 409)
    kind = "VISIT" if booking.advance_status == "PAY_AT_VENUE" else "ADVANCE"
    before = visit_snapshot(booking) if kind == "VISIT" else None
    await record_booking_money(
        db, booking, merchant, now, amount=paid, kind=kind,
        method=payload.method or ("UPI" if kind == "ADVANCE" else "OTHER"), before=before,
    )
    booking.advance_status = "RECEIVED"
    booking.payment_received_at = now
    booking.payment_review_required = False
    if is_active_hold:
        await next_visit_booked(db, booking)
        await add_message_task(db, booking, "CONFIRMED", now)
    await db.commit()
    return {"advance_status": "RECEIVED", "refund_due": booking.refund_due}


@router.post("/bookings/{booking_id}/payment/not-received")
async def record_not_received(
    booking_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    booking, service = await owned_booking(db, merchant, booking_id)
    if booking.advance_status == "NOT_RECEIVED":
        return {"booking_status": booking.booking_status, "refund_due": False}
    if booking.advance_status not in {"AWAITING", "CLAIMED"} or booking.booking_status not in {
        BookingStatus.PENDING_PAYMENT,
        BookingStatus.PAYMENT_UNDER_REVIEW,
        BookingStatus.CONFIRMED,
        BookingStatus.CANCELLED,
        BookingStatus.EXPIRED,
    }:
        raise AppError("INVALID_STATE", "This advance cannot be marked not received", 409)
    already_closed = booking.booking_status in {BookingStatus.CANCELLED, BookingStatus.EXPIRED}
    now = clock()
    cancel_booking(booking, now=now, payment_not_received=True)
    await next_visit_cancelled(db, booking, merchant, now)
    booking.payment_review_required = False
    if already_closed:
        booking.refund_resolution = "not_received"
    if not already_closed:
        await add_message_task(db, booking, "PAYMENT_NOT_RECEIVED", now)
    await db.commit()
    return {"booking_status": booking.booking_status, "refund_due": False}


@router.post("/bookings/{booking_id}/refund-resolution")
async def resolve_refund_review(
    booking_id: UUID,
    payload: RefundResolutionRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    if not booking.refund_due or booking.booking_status not in {
        BookingStatus.CANCELLED,
        BookingStatus.EXPIRED,
    }:
        raise AppError("INVALID_STATE", "No closed-booking refund review is pending", 409)
    if payload.outcome == "retained":
        if not can_retain(booking, merchant.timezone):
            raise AppError("INVALID_STATE", "Return the payment to the customer.", 409)
        booking.refund_note = payload.note
    if payload.outcome == "not_received" and booking.advance_status != "CLAIMED":
        raise AppError("INVALID_STATE", "A recorded receipt requires an offline refund", 409)
    if payload.outcome == "not_received":
        booking.advance_status = "NOT_RECEIVED"
    if payload.outcome == "refunded" and booking.amount_paid > 0:
        await record_booking_money(
            db, booking, merchant, clock(), amount=-booking.amount_paid, kind="REFUND",
            method=payload.method or ("UPI" if booking.amount_to_pay > 0 else "OTHER"),
        )
    booking.refund_due = False
    booking.payment_review_required = False
    booking.refund_resolution = payload.outcome
    await db.commit()
    return {"refund_due": False, "outcome": payload.outcome}


@router.get("/share")
async def share_booking_page(merchant: CurrentMerchant, response: Response):
    response.headers["Cache-Control"] = "no-store"
    url = f"{get_settings().public_storefront_url.rstrip('/')}/{merchant.slug}"
    return {"url": url, "qr_image": qr_data_uri(url)}


def customer_query(merchant_id: UUID, search: str, today):
    # Reporting is deliberately independent of the rolling abuse cap, which
    # also counts cancellations. Never use Customer.total_bookings_count here.
    count = func.count(Booking.id).filter(
        Booking.booking_status.in_(
            (
                BookingStatus.CONFIRMED,
                BookingStatus.COMPLETED,
                BookingStatus.NO_SHOW,
            )
        )
    )
    last_visit = func.max(Booking.booking_date).filter(
        and_(
            Booking.booking_status == BookingStatus.COMPLETED,
            Booking.booking_date <= today,
        )
    )
    query = (
        select(
            Customer,
            count,
            last_visit,
            func.count(Booking.id).filter(Booking.booking_status == BookingStatus.COMPLETED),
            func.count(Booking.id).filter(Booking.booking_status == BookingStatus.NO_SHOW),
        )
        .outerjoin(
            Booking,
            and_(
                Booking.customer_id == Customer.id,
                Booking.merchant_id == Customer.merchant_id,
            ),
        )
        .where(Customer.merchant_id == merchant_id)
        .group_by(Customer.id)
    )
    if search.strip():
        pattern = literal_search(search)
        query = query.where(
            or_(
                Customer.full_name.ilike(pattern, escape="\\"),
                Customer.phone_number.ilike(pattern, escape="\\"),
            )
        )
    return query


@router.get("/customers", response_model=CustomerPage)
async def list_customers(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    response: Response,
    clock: CurrentClock,
    search: str = Query(default="", max_length=120),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    limit: int = Query(default=25, ge=1, le=100),
) -> CustomerPage:
    response.headers["Cache-Control"] = "no-store"
    today = require_aware_utc(clock()).astimezone(ZoneInfo(merchant.timezone)).date()
    query = customer_query(merchant.id, search, today)
    total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = await db.execute(
        query.order_by(Customer.full_name, Customer.id).offset(offset).limit(limit)
    )
    return CustomerPage(
        items=[
            CustomerItem(
                id=row.id,
                full_name=row.full_name,
                phone_number=row.phone_number,
                booking_count=count,
                attended_count=attended,
                no_show_count=missed,
                last_visit_date=last_visit,
            )
            for row, count, last_visit, attended, missed in rows.all()
        ],
        total=total,
        offset=offset,
        limit=limit,
    )


def csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text.lstrip(" \t\r\n\v\f").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get("/customers/export.csv")
async def export_customers(
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    search: str = Query(default="", max_length=120),
) -> StreamingResponse:
    async def content():
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
        writer.writerow(
            [
                "Name",
                "Phone",
                "Confirmed/attended/no-show bookings",
                "Attended",
                "No-show",
                "Last attended visit",
            ]
        )
        yield buffer.getvalue()
        today = require_aware_utc(clock()).astimezone(ZoneInfo(merchant.timezone)).date()
        result = await db.stream(
            customer_query(merchant.id, search, today)
            .order_by(
                Customer.full_name,
                Customer.id,
            )
            .execution_options(yield_per=500)
        )
        try:
            async for row, count, last_visit, attended, missed in result:
                buffer.seek(0)
                buffer.truncate(0)
                writer.writerow(
                    [
                        csv_cell(row.full_name),
                        csv_cell(row.phone_number),
                        str(count),
                        str(attended),
                        str(missed),
                        csv_cell(last_visit),
                    ]
                )
                yield buffer.getvalue()
        finally:
            await result.close()

    return StreamingResponse(
        content(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": 'attachment; filename="customers.csv"',
        },
    )


@router.post("/bookings/{booking_id}/payment/balance")
async def record_balance(
    booking_id: UUID,
    payload: ReceiptRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    if (
        booking.booking_status not in (BookingStatus.CONFIRMED, BookingStatus.COMPLETED)
        or booking.advance_status != "RECEIVED"
        or not 0 < booking.amount_paid < booking.total_amount
    ):
        raise AppError("INVALID_STATE", "No verified balance is due.", 409)
    now = clock()
    await record_booking_money(
        db, booking, merchant, now, amount=booking.total_amount - booking.amount_paid,
        kind="VISIT", method=payload.method or "OTHER", before=visit_snapshot(booking),
    )
    booking.balance_received_at = now
    await db.commit()
    return {"payment_status": "FULLY_PAID"}


@router.post("/bookings/{booking_id}/manage-link")
async def issue_link(
    booking_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    return await _issue_link(booking_id, merchant, db, clock(), response)


@router.post("/bookings/{booking_id}/manage-link/reset")
async def reset_link(
    booking_id: UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
):
    return await _issue_link(booking_id, merchant, db, clock(), response, reset=True)


async def _issue_link(booking_id, merchant, db, now, response, *, reset=False):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    booking, _ = await owned_booking(db, merchant, booking_id)
    if effective_booking_status(booking, now) not in {
        BookingStatus.PENDING_PAYMENT,
        BookingStatus.PAYMENT_UNDER_REVIEW,
        BookingStatus.CONFIRMED,
    }:
        raise AppError("INVALID_STATE", "This booking is closed.", 409)
    if reset:
        booking.management_token_hash = None
        await db.execute(delete(BookingManagementLink).where(
            BookingManagementLink.booking_id == booking.id,
            BookingManagementLink.merchant_id == merchant.id,
        ))
    raw, digest = new_management_token()
    db.add(BookingManagementLink(token_hash=digest, booking_id=booking.id, merchant_id=merchant.id))
    await db.commit()
    return {"url": f"{get_settings().public_storefront_url.rstrip('/')}/manage/{raw}"}


class MessagePreviewRequest(BaseModel):
    kind: MessageKind


class MessageTaskStatusRequest(BaseModel):
    status: Literal["OPENED", "DISMISSED"]


@router.get("/message-tasks")
async def list_message_tasks(
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock, response: Response,
    limit: int = Query(default=20, ge=1, le=100),
):
    response.headers["Cache-Control"] = "no-store"
    query = task_query(merchant, clock())
    total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = await db.execute(query.order_by(
        CustomerMessageTask.created_at.desc(), CustomerMessageTask.id.desc()
    ).limit(limit))
    return {"total": total, "items": [{
        "id": task.id, "booking_id": booking.id, "kind": task.kind,
        "customer_name": booking.customer_display_name or name,
        "service_title": booking.service_title or title,
        "when": when_text(booking.booking_date, booking.start_time), "created_at": task.created_at,
    } for task, booking, name, title in rows.all()]}


@router.post("/bookings/{booking_id}/message-preview")
async def preview_booking_message(
    booking_id: UUID, payload: MessagePreviewRequest, merchant: CurrentMerchant,
    db: DatabaseSession, clock: CurrentClock, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    booking, service = await owned_booking(db, merchant, booking_id)
    if not message_allowed(payload.kind, booking, merchant, clock()):
        raise AppError("INVALID_STATE", "This message does not match the booking any more.", 409)
    customer = await db.scalar(select(Customer).where(
        Customer.id == booking.customer_id, Customer.merchant_id == merchant.id,
    ))
    if customer is None:
        raise AppError("NOT_FOUND", "Booking not found", 404)
    allowed = offers_consent(customer) if payload.kind in COME_BACK else message_consent(customer)
    if not allowed:
        raise AppError("NO_CONSENT", "No permission for this message yet", 409)
    if payload.kind in COME_BACK:
        data = await come_back_draft(
            db, merchant, booking, service, customer, payload.kind, clock(),
        )
        await db.commit()
        return data
    db.add(ClientMessage(
        merchant_id=merchant.id, customer_id=customer.id, kind=payload.kind,
        ref_id=booking.id, opened_at=clock(),
    ))
    task = await db.scalar(select(CustomerMessageTask).where(
        CustomerMessageTask.booking_id == booking.id,
        CustomerMessageTask.merchant_id == merchant.id,
        CustomerMessageTask.status == "PENDING", CustomerMessageTask.kind == payload.kind,
    ))
    cancelled_dates = []
    if booking.series_id and payload.kind in {"CANCELLED_AS_ASKED", "CANCELLED_BY_BUSINESS"}:
        cancelled_dates = (await db.execute(select(Booking.booking_date, Booking.start_time).where(
            Booking.merchant_id == merchant.id, Booking.series_id == booking.series_id,
            Booking.booking_status == BookingStatus.CANCELLED,
            Booking.cancelled_at == booking.cancelled_at, Booking.id != booking.id,
        ).order_by(Booking.booking_date, Booking.start_time))).all()
    person_name = None
    if booking.person_id:
        person_name = await db.scalar(select(Person.name).where(
            Person.id == booking.person_id, Person.merchant_id == merchant.id,
            Person.customer_id == booking.customer_id,
        ))
    data = preview(
        db, payload.kind, booking, merchant, service.title, customer, task,
        can_retain=can_retain(booking, merchant.timezone, include_pending_claim=True),
        cancelled_dates=cancelled_dates, person_name=person_name,
        before_visit_note=service.before_visit_note,
    )
    await db.commit()
    return data


async def come_back_draft(db, merchant, booking, service, customer, kind, now):
    first = first_name(customer.full_name)
    business = merchant.business_name
    reference = booking.id
    if kind == "REVIEW":
        if not merchant.review_url:
            raise AppError("NO_REVIEW_LINK", "Add a review link in Settings first", 409)
        draft = (
            f"Hi {first}, thank you for visiting {business}. "
            f"Would you share a quick Google review?\n\n{merchant.review_url}"
        )
    elif kind == "TRIAL_FOLLOW_UP":
        draft = (
            f"Hi {first}, thank you for coming to the trial at {business}.\n\n"
            f"See plans and join: {store_url(merchant)}#plans\n\n"
            "Reply STOP if you do not want these messages."
        )
    else:
        visit = await db.scalar(select(NextVisit).where(
            NextVisit.merchant_id == merchant.id, NextVisit.from_booking_id == booking.id,
            NextVisit.status == "WAITING",
        ))
        if visit is None:
            raise AppError("INVALID_STATE", "There is no next visit waiting", 409)
        reference = visit.id
        if is_clinic(merchant):
            day = date_text(visit.due_on, business_date(merchant, now))
            start = f"Hi {first}, your follow-up visit at {business} is due around {day}."
            link = store_url(merchant)
        else:
            label = service_words(merchant, service.title)
            start = f"Hi {first}, it is time for your next {label} at {business}."
            link = again_url(
                merchant, service.id, staff=visit.staff_member_id, items=booking.appointment_items,
            )
        draft = (
            f"{start}\n\nChoose a time: {link}\n\n"
            "Reply STOP if you do not want these reminders."
        )
    db.add(ClientMessage(
        merchant_id=merchant.id, customer_id=customer.id, kind=kind,
        ref_id=reference, opened_at=now,
    ))
    return {"kind": kind, "text": draft, "whatsapp_url": wa_link(customer.phone_number, draft),
            "task_id": None, "customer_phone": customer.phone_number}


class BookingPersonChange(BaseModel):
    person_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=160)


@router.patch("/bookings/{booking_id}/person")
async def change_booking_person(
    booking_id: UUID, payload: BookingPersonChange, merchant: CurrentMerchant,
    db: DatabaseSession, clock: CurrentClock,
):
    booking, _ = await owned_booking(db, merchant, booking_id)
    if booking.client_plan_id or booking.booking_status not in (
        BookingStatus.PENDING_PAYMENT, BookingStatus.PAYMENT_UNDER_REVIEW, BookingStatus.CONFIRMED
    ):
        raise AppError("INVALID_STATE", "This booking's guest cannot be changed", 409)
    if bool(payload.person_id) == bool(payload.name):
        raise AppError("INVALID_PERSON", "Choose one person", 400)
    customer = await db.scalar(select(Customer).where(
        Customer.id == booking.customer_id, Customer.merchant_id == merchant.id,
    ))
    person = await resolve_person(
        db, merchant.id, customer, person_id=payload.person_id, name=payload.name or "",
    )
    if booking.person_id != person.id:
        if booking.is_demo:
            from app.services.booking_service import require_demo_eligibility

            await require_demo_eligibility(db, merchant.id, booking.customer_id, person.id)
        await next_visit_cancelled(db, booking, merchant, clock())
        booking.person_id = person.id
        await db.execute(update(BookingGuest).where(
            BookingGuest.merchant_id == merchant.id, BookingGuest.booking_id == booking.id,
            BookingGuest.sort_order == 0,
        ).values(person_id=person.id, name=person.name))
        if booking.booking_status == BookingStatus.CONFIRMED:
            await next_visit_booked(db, booking)
    await db.commit()
    return {"person_id": person.id, "name": person.name}


@router.post("/message-tasks/{task_id}/status")
async def set_message_task_status(
    task_id: UUID, payload: MessageTaskStatusRequest, merchant: CurrentMerchant,
    db: DatabaseSession, clock: CurrentClock, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    task = await db.scalar(select(CustomerMessageTask).where(
        CustomerMessageTask.id == task_id, CustomerMessageTask.merchant_id == merchant.id,
    ).with_for_update())
    if task is None:
        raise AppError("NOT_FOUND", "Message task not found", 404)
    if task.status == "PENDING":
        task.status = payload.status
        task.closed_at = clock()
        await db.commit()
    return {"status": task.status}
