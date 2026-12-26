"""Payment modes and cancellation terms, including records written before Stage 1."""

from datetime import timedelta
from decimal import Decimal

from app.models.enums import BookingStatus
from app.services.availability_service import local_datetime


def effective_payment_mode(service):
    if getattr(service, "is_free_demo", False):
        return "NONE"
    mode = getattr(service, "payment_mode", None)
    if mode is not None:
        return mode
    if service.advance_token_amount == 0:
        return "NONE"
    return "FULL" if service.advance_token_amount == service.price else "ADVANCE"


def amount_due_now(service, price):
    mode = effective_payment_mode(service)
    if mode == "FULL":
        return price
    if mode == "ADVANCE":
        return service.advance_token_amount
    return Decimal("0.00")


def effective_advance_rule(merchant):
    rule = getattr(merchant, "advance_rule", None)
    if rule is None:
        return ("KEEP" if getattr(merchant, "retain_advance", False) else "REFUND_UNTIL"), 0
    hours = getattr(merchant, "advance_refund_hours", None) or 0
    return rule, hours if rule == "REFUND_UNTIL" else 0


def can_retain(booking, timezone, *, include_pending_claim=False):
    status = getattr(booking, "advance_status", None)
    cancelled = getattr(booking, "cancelled_at", None)
    claimed = getattr(booking, "payment_claimed_at", None)
    pending_claim = (
        include_pending_claim and status == "CLAIMED" and claimed is not None
        and cancelled is not None and claimed <= cancelled
    )
    if not (
        getattr(booking, "refund_due", False)
        and booking.booking_status == BookingStatus.CANCELLED
        and getattr(booking, "cancelled_by_customer", False)
        and getattr(booking, "retention_disclosed", False)
        and (
            (pending_claim and booking.amount_to_pay > 0)
            or (status == "RECEIVED" and 0 < booking.amount_paid <= booking.amount_to_pay)
        )
    ):
        return False
    received = getattr(booking, "payment_received_at", None)
    closed_hold = getattr(booking, "hold_expires_at", None) is not None
    # A timely recorded receipt clears the hold. Its timestamp can tie with cancellation.
    # An unpaid hold that closes retains its expiry, so a late receipt can be distinguished.
    if getattr(booking, "refund_resolution", None) == "not_received" or (
        cancelled is not None and received is not None
        and (received > cancelled or (received == cancelled and closed_hold))
        and (closed_hold or claimed is None or claimed > cancelled)
    ):
        return False
    rule = getattr(booking, "advance_rule", None)
    if rule in {None, "KEEP"}:
        return True
    hours = getattr(booking, "advance_refund_hours", None) or 0
    if rule != "REFUND_UNTIL" or hours <= 0 or cancelled is None:
        return False
    start = local_datetime(booking.booking_date, booking.start_time, timezone)
    return start - cancelled <= timedelta(hours=hours)
