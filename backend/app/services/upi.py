"""Merchant-direct UPI instructions and honest, unverified claim states."""

import re
from decimal import Decimal
from urllib.parse import urlencode

from app.core.clock import require_aware_utc
from app.models.enums import BookingStatus
from app.services.qr import qr_data_uri

_VPA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}@[A-Za-z][A-Za-z0-9.-]{0,63}\Z")


def validate_upi_id(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not _VPA.fullmatch(value) or len(value) > 255:
        raise ValueError("Enter a valid UPI ID")
    return value


def ensure_advance_ready(merchant, amount, active=True):
    from app.core.exceptions import AppError

    if active and amount > 0:
        try:
            valid = validate_upi_id(getattr(merchant, "upi_id", None))
        except ValueError:
            valid = None
        if not valid or len((getattr(merchant, "upi_payee_name", None) or "").strip()) < 2:
            raise AppError("UPI_REQUIRED", "Save a valid UPI ID and payee name first.", 400)


def upi_uri(
    vpa: str, payee: str, amount: Decimal, reference: str,
    transaction_reference: str | None = None,
) -> str:
    validate_upi_id(vpa)
    if not payee.strip() or amount <= 0:
        raise ValueError("Payment instructions are incomplete")
    params = {"pa": vpa, "pn": payee, "am": f"{amount:.2f}", "cu": "INR", "tn": reference}
    if transaction_reference is not None:
        params["tr"] = re.sub(r"[^A-Za-z0-9]", "", transaction_reference)
    return "upi://pay?" + urlencode(params)


def effective_booking_status(booking, now):
    if (
        booking.booking_status == BookingStatus.PENDING_PAYMENT
        and booking.hold_expires_at is not None
        and booking.hold_expires_at <= require_aware_utc(now)
    ):
        return BookingStatus.EXPIRED
    return booking.booking_status


def payment_instructions(booking, merchant):
    if (
        getattr(booking, "advance_status", None) != "AWAITING"
    ):
        return None
    if getattr(merchant, "is_demo_store", False) is True:
        return {"mode": "DEMO", "amount": f"{booking.amount_to_pay:.2f}",
                "reference": booking.booking_reference}
    if (
        not getattr(booking, "payment_upi_id", None)
        or not getattr(booking, "payment_payee_name", None)
    ):
        return None
    uri = upi_uri(
        booking.payment_upi_id,
        booking.payment_payee_name,
        booking.amount_to_pay,
        booking.booking_reference,
    )
    app_uri = None
    if (getattr(merchant, "upi_button_enabled", False)
            and booking.payment_upi_id == getattr(merchant, "upi_id", None)):
        app_uri = upi_uri(
            booking.payment_upi_id, booking.payment_payee_name, booking.amount_to_pay,
            booking.booking_reference, transaction_reference=booking.booking_reference,
        )
    return {
        "upi_id": booking.payment_upi_id,
        "payee_name": booking.payment_payee_name,
        "amount": f"{booking.amount_to_pay:.2f}",
        "reference": booking.booking_reference,
        "upi_uri": app_uri,
        "qr_image": qr_data_uri(uri),
    }
