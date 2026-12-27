"""Finish an attended or missed visit while its booking row is locked."""

from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update

from app.core.exceptions import AppError
from app.models import Booking, ClientPlan, Customer, NextVisit, PlanUse
from app.models.enums import BookingStatus
from app.services.availability_service import local_datetime
from app.services.customer_messages import supersede_message_tasks
from app.services.money_entries import (
    ZERO,
    record_booking_money,
    sync_booking_balance,
    visit_snapshot,
)


async def visit_customer(db, booking):
    return await db.scalar(select(Customer).where(
        Customer.id == booking.customer_id, Customer.merchant_id == booking.merchant_id,
    ))


async def update_last_visit(db, booking):
    await db.flush()
    customer = await visit_customer(db, booking)
    if customer is not None:
        customer.last_visit_date = await db.scalar(select(func.max(Booking.booking_date)).where(
            Booking.merchant_id == booking.merchant_id, Booking.customer_id == booking.customer_id,
            Booking.booking_status == BookingStatus.COMPLETED,
        ))


async def adjust_booking_session(db, booking, status):
    if booking.client_plan_id is None:
        return
    plan = await db.scalar(select(ClientPlan).where(
        ClientPlan.merchant_id == booking.merchant_id, ClientPlan.id == booking.client_plan_id,
    ).with_for_update())
    if plan is None or plan.kind != "SESSIONS":
        return
    should_use = status == BookingStatus.COMPLETED or (
        status == BookingStatus.NO_SHOW and plan.no_show_counts
    )
    used = await db.scalar(select(PlanUse).where(
        PlanUse.merchant_id == booking.merchant_id, PlanUse.booking_id == booking.id,
    ))
    if should_use and used is None:
        db.add(PlanUse(
            merchant_id=booking.merchant_id, client_plan_id=plan.id, booking_id=booking.id,
            sessions=1, used_on=booking.booking_date,
        ))
    elif not should_use and used is not None:
        await db.delete(used)


async def save_next_visit(db, booking, due, now):
    if due is None:
        return
    if booking.person_id is None:
        raise AppError("INVALID_PERSON", "Choose who comes before setting a next visit", 409)
    await db.execute(update(NextVisit).where(
        NextVisit.merchant_id == booking.merchant_id, NextVisit.person_id == booking.person_id,
        NextVisit.service_id == booking.service_id, NextVisit.status == "WAITING",
    ).values(status="CLOSED", closed_at=now))
    db.add(NextVisit(
        merchant_id=booking.merchant_id, customer_id=booking.customer_id,
        person_id=booking.person_id, service_id=booking.service_id,
        staff_member_id=booking.staff_member_id, due_on=due, status="WAITING",
        from_booking_id=booking.id,
    ))


async def finish_visit(db, merchant, booking, payload, now):
    target = BookingStatus.COMPLETED if payload.attended else BookingStatus.NO_SHOW
    if booking.booking_status == target:
        return
    if booking.booking_status != BookingStatus.CONFIRMED:
        raise AppError("INVALID_STATE", "Only confirmed bookings can be finished", 409)
    if local_datetime(booking.booking_date, booking.start_time, merchant.timezone) > now:
        raise AppError("INVALID_STATE", "Attendance can be marked after the booking starts", 409)
    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    if payload.next_visit_on and not today < payload.next_visit_on <= today + timedelta(days=730):
        raise AppError("INVALID_DATE", "Choose a next visit within the next two years", 400)
    if payload.attended and booking.client_plan_id is None:
        before = visit_snapshot(booking)
        final_total = payload.total if payload.total is not None else booking.total_amount
        if final_total < max(booking.amount_paid, booking.amount_to_pay):
            raise AppError(
                "INVALID_AMOUNT", "The total cannot be below the advance or receipts", 400,
            )
        if payload.received > final_total - booking.amount_paid:
            raise AppError("INVALID_AMOUNT", "The amount exceeds the remaining balance", 400)
        if final_total != booking.total_amount:
            if booking.original_total is None:
                booking.original_total = booking.total_amount
            booking.total_amount = final_total
        if payload.received:
            booking.advance_status = "RECEIVED"
            if booking.payment_received_at is None:
                booking.payment_received_at = now
            else:
                booking.balance_received_at = now
            await record_booking_money(
                db, booking, merchant, now, amount=payload.received,
                method=payload.method, kind="VISIT", before=before,
            )
        elif final_total != Decimal(before["total_amount"]):
            await sync_booking_balance(db, booking)
    elif payload.total is not None or payload.received > ZERO:
        raise AppError("INVALID_AMOUNT", "This visit cannot record a payment here", 400)
    booking.attendance_marked_at = now
    booking.booking_status = target
    await adjust_booking_session(db, booking, target)
    await supersede_message_tasks(db, booking, now)
    if payload.attended:
        await save_next_visit(db, booking, payload.next_visit_on, now)
        if payload.offers_consent:
            customer = await visit_customer(db, booking)
            customer.offers_opt_in_at = now
            customer.offers_opt_in_version = "stage-2-owner"
            customer.offers_opt_out_at = None
    await update_last_visit(db, booking)


async def undo_visit(db, booking, now):
    if booking.booking_status == BookingStatus.CONFIRMED:
        return
    if booking.booking_status not in (BookingStatus.COMPLETED, BookingStatus.NO_SHOW) or (
        booking.attendance_marked_at is None
        or now - booking.attendance_marked_at > timedelta(hours=24)
    ):
        raise AppError("INVALID_STATE", "Attendance can only be undone within 24 hours", 409)
    booking.booking_status = BookingStatus.CONFIRMED
    booking.attendance_marked_at = None
    await adjust_booking_session(db, booking, booking.booking_status)
    await db.execute(update(NextVisit).where(
        NextVisit.merchant_id == booking.merchant_id, NextVisit.from_booking_id == booking.id,
        NextVisit.status == "WAITING",
    ).values(status="CLOSED", closed_at=now))
    await update_last_visit(db, booking)
