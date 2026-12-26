from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.enums import BookingStatus
from app.schemas.api import ServiceValues
from app.schemas.appointments import AppointmentSelection
from app.services.appointments import resolve_appointment
from app.services.payment_policy import can_retain, effective_advance_rule


def service(**overrides):
    return ServiceValues.model_validate({
        "title": "Test appointment", "category": "Services", "booking_mode": "APPOINTMENT",
        "price": "100.00", "duration_minutes": 60, **overrides,
    })


@pytest.mark.parametrize(("values", "mode", "amount"), [
    ({}, "NONE", 0),
    ({"advance_token_amount": 40}, "ADVANCE", 40),
    ({"advance_token_amount": 100}, "FULL", 100),
    ({"payment_mode": "NONE", "advance_token_amount": 40}, "NONE", 0),
    ({"payment_mode": "FULL", "price": 160, "advance_token_amount": 100}, "FULL", 160),
    ({"payment_mode": "FULL", "is_free_demo": True}, "NONE", 0),
])
def test_modes_normalize_input_and_keep_legacy_requests(values, mode, amount):
    current = service(**values)
    assert current.payment_mode == mode
    assert current.advance_token_amount == Decimal(amount)


def test_full_requires_nonzero_base_and_only_fixed_advance_needs_variant_floor():
    with pytest.raises(ValidationError, match="Set a price before asking for full payment"):
        service(price=0, payment_mode="FULL")
    variant = {"variants": [{"id": uuid4(), "label": "Short", "price": 20}]}
    with pytest.raises(ValidationError, match="Each variant price"):
        service(payment_mode="ADVANCE", advance_token_amount=40, appointment_options=variant)
    assert service(payment_mode="FULL", appointment_options=variant).payment_mode == "FULL"


@pytest.mark.parametrize(("rule", "hours", "remaining", "by_customer", "retained"), [
    ("REFUND_UNTIL", 24, 25, True, False),
    ("REFUND_UNTIL", 24, 24, True, True),
    ("REFUND_UNTIL", 24, 23, True, True),
    ("REFUND_UNTIL", 0, -1, True, False),
    ("KEEP", 0, 30, True, True),
    ("KEEP", 0, 0, False, False),
    ("REFUND_UNTIL", 24, 23, False, False),
])
def test_agreed_refund_boundary_uses_merchant_local_start(rule, hours, remaining, by_customer,
                                                         retained):
    booking = SimpleNamespace(
        booking_status=BookingStatus.CANCELLED, booking_date=date(2030, 1, 7),
        start_time=time(10), cancelled_at=(
            datetime(2030, 1, 7, 4, 30, tzinfo=UTC) - timedelta(hours=remaining)
        ), advance_rule=rule, advance_refund_hours=hours,
        retention_disclosed=True, cancelled_by_customer=by_customer, refund_due=True,
        advance_status="RECEIVED", amount_paid=50, amount_to_pay=50,
    )
    assert can_retain(booking, "Asia/Kolkata") is retained
    assert effective_advance_rule(SimpleNamespace(retain_advance=True)) == ("KEEP", 0)
    assert effective_advance_rule(SimpleNamespace(retain_advance=False)) == ("REFUND_UNTIL", 0)


@pytest.mark.parametrize(("base_mode", "amount"), [("FULL", 96), ("ADVANCE", 56), ("NONE", 36)])
async def test_combined_quote_counts_variant_and_addon_only_when_full(base_mode, amount):
    variant, add_on, primary_id, extra_id = (uuid4() for _ in range(4))
    primary = service(payment_mode=base_mode, advance_token_amount=20, appointment_options={
        "variants": [{"id": variant, "label": "Short", "price": 45}],
        "add_ons": [{"id": add_on, "label": "Extra", "price": 15}],
        "allow_combination": True,
    })
    extra = service(price=36, payment_mode="FULL", appointment_options={"allow_combination": True})

    class Db:
        async def scalars(self, _statement):
            return [SimpleNamespace(id=extra_id, **extra.model_dump())]

        async def scalar(self, _statement):
            return None

        async def execute(self, _statement):
            return SimpleNamespace(all=lambda: [])

    quote = await resolve_appointment(
        Db(), uuid4(), SimpleNamespace(id=primary_id, **primary.model_dump()),
        AppointmentSelection(variant_id=variant, add_on_ids=[add_on],
                             additional_service_ids=[extra_id]),
    )
    assert quote.total.total_price == Decimal(96)
    assert quote.total.advance == Decimal(amount)

@pytest.mark.parametrize("mode", ("NONE", "ADVANCE", "FULL"))
@pytest.mark.parametrize("actor", ("online", "customer_through_owner", "business"))
@pytest.mark.parametrize("hours_before", (25, 24, 23))
def test_money_matrix(mode, actor, hours_before):
    from app.services.change_policy import cancel_booking
    from app.services.customer_messages import refund_text

    amount = {"NONE": 0, "ADVANCE": 25, "FULL": 100}[mode]
    now = datetime(2030, 1, 7, 4, 30, tzinfo=UTC) - timedelta(hours=hours_before)
    booking = SimpleNamespace(
        advance_status="RECEIVED" if amount else "PAY_AT_VENUE", booking_date=date(2030, 1, 7),
        booking_status=BookingStatus.CONFIRMED, start_time=time(10),
        advance_rule="REFUND_UNTIL" if amount else None,
        advance_refund_hours=24 if amount else 0, amount_paid=amount, amount_to_pay=amount,
        refund_due=False, retention_disclosed=bool(amount),
        cancelled_by_customer=actor != "business",
    )
    cancel_booking(booking, now=now)
    retained = can_retain(booking, "Asia/Kolkata")
    assert retained is bool(amount and actor != "business" and hours_before <= 24)
    if not amount:
        assert not booking.refund_due and not refund_text(booking, retained)
    else:
        assert booking.refund_due
        assert refund_text(booking, retained) == (
            "As per the rule you accepted, the payment is not returned."
            if retained else f"We will return your ₹{amount}."
        )

@pytest.mark.parametrize(("offset", "closed_hold", "retained"), [
    (-1, False, True), (0, False, True), (0, True, False), (1, True, False), (1, False, False),
])
def test_customer_cancel_with_tied_payment_timestamp_uses_the_hold(offset, closed_hold, retained):
    instant = datetime(2030, 1, 7, 4, tzinfo=UTC)
    booking = SimpleNamespace(
        booking_status=BookingStatus.CANCELLED, cancelled_at=instant, cancelled_by_customer=True,
        retention_disclosed=True, refund_due=True, advance_status="RECEIVED", advance_rule="KEEP",
        amount_paid=25, amount_to_pay=25, payment_claimed_at=None,
        payment_received_at=instant + timedelta(seconds=offset),
        hold_expires_at=instant + timedelta(minutes=15) if closed_hold else None,
    )
    assert can_retain(booking, "Asia/Kolkata") is retained
