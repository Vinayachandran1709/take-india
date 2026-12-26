"""One merchant policy, with a deliberate compatibility period for legacy conflicts."""

from datetime import timedelta

from app.core.clock import require_aware_utc
from app.models.enums import BookingStatus
from app.services.availability_service import local_datetime


def customer_permissions(booking, service, merchant, now):
    remaining = local_datetime(
        booking.booking_date,
        booking.start_time,
        merchant.timezone,
    ) - require_aware_utc(now)
    confirmed = booking.booking_status == BookingStatus.CONFIRMED
    cutoff = getattr(merchant, "change_cutoff_hours", None)
    if cutoff is not None:
        allowed = confirmed and remaining > timedelta(hours=cutoff)
        return allowed and getattr(
            merchant, "customer_cancellations_allowed", True
        ) is not False, allowed
    # Owner explicitly chose preservation until a conflicting legacy policy is resolved.
    return (
        confirmed
        and getattr(merchant, "customer_cancellations_allowed", True) is not False
        and service.allow_cancellations
        and remaining > timedelta(hours=service.cancel_cutoff_hours),
        confirmed
        and service.reschedule_cutoff_hours is not None
        and remaining > timedelta(hours=service.reschedule_cutoff_hours),
    )


def cancel_booking(booking, *, now, payment_not_received=False):
    if booking.booking_status != BookingStatus.CANCELLED:
        booking.cancelled_at = require_aware_utc(now)
    booking.booking_status = BookingStatus.CANCELLED
    if payment_not_received:
        booking.advance_status = "NOT_RECEIVED"
        booking.refund_due = False
        return
    if getattr(booking, "advance_status", "PAY_AT_VENUE") in {"CLAIMED", "RECEIVED"}:
        # CLAIMED creates a review flag, not a statement that money was received.
        booking.refund_due = True
