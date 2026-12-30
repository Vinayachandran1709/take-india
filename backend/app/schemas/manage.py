"""Public, token-authorized booking management contracts."""

import re
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.enums import BookingMode, BookingStatus


class DemoOwnerView(BaseModel):
    title: str
    when: str
    customer: str
    status: str
    money: str


class DemoPreviews(BaseModel):
    message: str | None = None
    owner: DemoOwnerView


class ManageBookingResponse(BaseModel):
    demo_previews: DemoPreviews | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    seats: int = 1
    person_name: str | None = None
    attendee_names: list[str] = Field(default_factory=list)
    plan_name: str | None = None
    before_visit_note: str | None = None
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
    business_phone: str | None = None
    business_vertical: str | None = None
    customer_name: str | None = None
    whatsapp_updates_enabled: bool = False
    timezone: str
    can_cancel: bool
    customer_cancellations_allowed: bool = True
    can_reschedule: bool
    change_cutoff_hours: int | None = None
    policy_transition: bool = False
    refund_due: bool = False
    refund_message: str | None = None
    advance_status: str = "PAY_AT_VENUE"
    amount_to_pay: Decimal = Decimal("0")
    advance_rule: str = "REFUND_UNTIL"
    advance_refund_hours: int = 0
    total_amount: Decimal = Decimal("0")
    refund_resolution: str | None = None
    amount_paid: Decimal = Decimal("0")
    hold_expires_at: datetime | None = None
    server_now: datetime | None = None
    booking_window_end: date | None = None
    payment: dict[str, str | None] | None = None


class PaymentClaimRequest(BaseModel):
    transaction_reference: str | None = None

    @field_validator("transaction_reference")
    @classmethod
    def valid_reference(cls, value):
        value = "".join(value.split()).upper() if value else ""
        if value and not re.fullmatch(r"[A-Z0-9]{6,35}", value):
            raise ValueError(
                "Enter the 12-digit UPI Ref No or UTR from your UPI app, or leave this empty."
            )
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
