"""Public, token-authorized booking management contracts."""

from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.enums import BookingMode, BookingStatus


class ManageBookingResponse(BaseModel):
    appointment_items: list[dict] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    booking_reference: str
    service_id: UUID
    merchant_id: UUID
    merchant_slug: str
    booking_mode: BookingMode
    booking_date: date
    start_time: time
    end_time: time
    booking_status: BookingStatus
    service_title: str
    business_name: str
    timezone: str
    can_cancel: bool
    customer_cancellations_allowed: bool = True
    can_reschedule: bool
    change_cutoff_hours: int | None = None
    policy_transition: bool = False
    refund_due: bool = False
    advance_status: str = "PAY_AT_VENUE"
    amount_to_pay: Decimal = Decimal("0")
    total_amount: Decimal = Decimal("0")
    refund_resolution: str | None = None
    amount_paid: Decimal = Decimal("0")
    hold_expires_at: datetime | None = None
    server_now: datetime | None = None
    payment: dict[str, str] | None = None


class PaymentClaimRequest(BaseModel):
    transaction_reference: str | None = None

    @field_validator("transaction_reference")
    @classmethod
    def valid_reference(cls, value):
        if value is not None:
            value = value.strip()
            if len(value) > 120 or any(ord(char) < 32 for char in value):
                raise ValueError("Enter a transaction reference of up to 120 printable characters")
        return value or None


class ManageRescheduleRequest(BaseModel):
    new_batch_schedule_id: UUID | None = None
    new_booking_date: date
    new_start_time: time

    @field_validator("new_start_time")
    @classmethod
    def require_local_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Enter a local time without a timezone offset")
        return value
