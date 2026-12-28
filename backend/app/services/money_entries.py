"""Reconcile the booking's displayed balances with its recorded offline payments."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.core.exceptions import AppError
from app.models import Booking, MoneyEntry
from app.models.enums import PaymentStatus

ZERO = Decimal("0.00")


def visit_snapshot(booking: Booking) -> dict:
    return {
        "total_amount": str(booking.total_amount),
        "original_total": (
            str(booking.original_total) if booking.original_total is not None else None
        ),
        "advance_status": booking.advance_status,
        "payment_received_at": (
            booking.payment_received_at.isoformat() if booking.payment_received_at else None
        ),
        "balance_received_at": (
            booking.balance_received_at.isoformat() if booking.balance_received_at else None
        ),
    }


async def sync_booking_balance(db, booking, *, cached_legacy_amount=ZERO):
    await db.flush()
    amount, count = (await db.execute(select(
        func.coalesce(func.sum(MoneyEntry.amount), ZERO), func.count(MoneyEntry.id),
    ).where(
        MoneyEntry.merchant_id == booking.merchant_id, MoneyEntry.booking_id == booking.id,
        MoneyEntry.voided_at.is_(None),
    ))).one()
    booking.amount_paid = amount if count else cached_legacy_amount
    if booking.amount_paid == ZERO:
        booking.payment_status = PaymentStatus.PENDING
    elif booking.amount_paid >= booking.total_amount:
        booking.payment_status = PaymentStatus.FULLY_PAID
    else:
        booking.payment_status = PaymentStatus.ADVANCE_PAID


async def record_booking_money(db, booking, merchant, now, *, amount, method, kind, before=None):
    if amount == ZERO:
        return
    already_recorded = await db.scalar(select(MoneyEntry.id).where(
        MoneyEntry.merchant_id == booking.merchant_id, MoneyEntry.booking_id == booking.id,
    ).limit(1))
    if not already_recorded and booking.amount_paid > ZERO:
        prior_time = booking.payment_received_at
        db.add(MoneyEntry(
            merchant_id=booking.merchant_id, booking_id=booking.id, amount=booking.amount_paid,
            method="UPI" if booking.amount_to_pay > ZERO else "OTHER",
            kind="ADVANCE" if booking.amount_to_pay > ZERO else "VISIT",
            received_on=prior_time.astimezone(ZoneInfo(merchant.timezone)).date()
            if prior_time else booking.booking_date,
        ))
    db.add(MoneyEntry(
        merchant_id=booking.merchant_id, booking_id=booking.id, amount=amount, method=method,
        kind=kind, received_on=now.astimezone(ZoneInfo(merchant.timezone)).date(),
        before=before, created_at=now,
    ))
    await sync_booking_balance(db, booking)


async def void_visit_money(db, booking, entry, now):
    if entry.kind != "VISIT" or not entry.before:
        raise AppError("INVALID_STATE", "Only a recent visit payment can be corrected here", 409)
    if entry.voided_at is not None:
        return
    later = await db.scalar(select(MoneyEntry.id).where(
        MoneyEntry.merchant_id == booking.merchant_id, MoneyEntry.booking_id == booking.id,
        MoneyEntry.id != entry.id, MoneyEntry.voided_at.is_(None),
        MoneyEntry.created_at >= entry.created_at,
    ).limit(1))
    entry.voided_at = now
    if later is None:
        booking.total_amount = Decimal(entry.before["total_amount"])
        original = entry.before["original_total"]
        booking.original_total = Decimal(original) if original is not None else None
        booking.advance_status = entry.before["advance_status"]
        for name in ("payment_received_at", "balance_received_at"):
            value = entry.before[name]
            setattr(booking, name, datetime.fromisoformat(value) if value else None)
    await sync_booking_balance(db, booking)
    if booking.amount_paid < ZERO:
        raise AppError("INVALID_STATE", "This payment was already returned.", 409)
    if booking.amount_paid > booking.total_amount:
        raise AppError("INVALID_AMOUNT", "The total cannot be below the recorded payments.", 409)
