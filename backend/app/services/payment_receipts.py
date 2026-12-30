"""Record a customer payment on a locked booking. The caller holds the locks and commits."""

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models import Customer
from app.models.enums import BookingStatus
from app.services.customer_messages import add_message_task
from app.services.money_entries import record_booking_money, visit_snapshot
from app.services.next_visits import next_visit_booked


async def receive_booking_payment(db, booking, merchant, now, *, confirms, method=None):
    if confirms:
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
        method=method or ("UPI" if kind == "ADVANCE" else "OTHER"), before=before,
    )
    booking.advance_status = "RECEIVED"
    booking.payment_received_at = now
    booking.payment_review_required = False
    if confirms:
        await next_visit_booked(db, booking)
        await add_message_task(db, booking, "CONFIRMED", now)
