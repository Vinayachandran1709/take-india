"""Tenant dashboard contracts; private management tokens are never included."""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.enums import BookingStatus, PaymentStatus
from app.schemas.manage import ManageRescheduleRequest


class CalendarDay(BaseModel):
    date: date
    visits: int
    closed: bool


class BookingCalendar(BaseModel):
    today: date
    days: list[CalendarDay]


class BookingMoney(BaseModel):
    id: UUID
    amount: Decimal
    received_on: date
    method: str
    kind: str
    can_void: bool = False


class SeriesVisit(BaseModel):
    id: UUID
    date: date
    start: time
    status: BookingStatus


class OwnerBooking(BaseModel):
    client_name: str | None = None
    person_name: str | None = None
    customer_id: UUID | None = None
    person_id: UUID | None = None
    repeat_after_days: int | None = None
    offers_consent: bool = False
    again_url: str | None = None
    can_request_review: bool = False
    plan_sessions_left: int | None = None
    plan_no_show_counts: bool = False
    plan_name: str | None = None
    next_visit_on: date | None = None
    money: list[BookingMoney] = Field(default_factory=list)
    auto_message: dict | None = None
    series_visits: list[SeriesVisit] = Field(default_factory=list)
    appointment_items: list[dict] | None = None
    is_demo: bool = False
    client_plan_id: UUID | None = None
    source: Literal["STORE", "OWNER", "PLAN"] = "STORE"
    seats: int = 1
    batch_schedule_id: UUID | None = None
    series_id: UUID | None = None
    id: UUID
    booking_reference: str
    service_id: UUID
    service_title: str
    customer_note: str | None = None
    staff_requested: bool | None = None
    can_mark_attendance: bool = False
    can_correct: bool = False
    staff_name: str | None = None
    intake_responses: dict[str, object] = Field(default_factory=dict)
    can_retain: bool = False
    review_may_retain: bool = False
    can_message: bool = False
    last_message_kind: str | None = None
    pending_message_kind: str | None = None
    can_send_reminder: bool = False
    payment_claimed_at: datetime | None = None
    can_send_payment_link: bool = False
    refund_resolution: str | None = None
    staff_member_id: UUID | None = None
    customer_name: str
    customer_phone: str
    booking_date: date
    start_time: time
    end_time: time
    booking_status: BookingStatus
    payment_status: PaymentStatus
    total_amount: Decimal
    amount_paid: Decimal
    payment_review_required: bool
    refund_due: bool = False
    advance_status: str = "PAY_AT_VENUE"
    amount_to_pay: Decimal = Decimal("0")
    hold_expires_at: datetime | None = None
    reference_used_before: bool = False
    payment_txn_ref: str | None = None


class BookingPage(BaseModel):
    items: list[OwnerBooking]
    total: int
    offset: int
    limit: int
    timezone: str
    merchant_slug: str


class CustomerItem(BaseModel):
    id: UUID
    full_name: str
    phone_number: str
    attended_count: int = 0
    no_show_count: int = 0
    booking_count: int
    last_visit_date: date | None


class CustomerPage(BaseModel):
    items: list[CustomerItem]
    total: int
    offset: int
    limit: int


class AttendanceRequest(BaseModel):
    confirm_correction: bool = False
    attended: bool


class FinishVisitRequest(BaseModel):
    attended: bool = True
    received: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    method: Literal["CASH", "UPI", "CARD", "OTHER"] | None = None
    total: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    next_visit_on: date | None = None
    offers_consent: bool = False

    @model_validator(mode="after")
    def payment_method(self):
        if self.received > 0 and self.method is None:
            raise ValueError("Choose a payment method")
        if not self.attended and (self.next_visit_on or self.offers_consent):
            raise ValueError("Set the next visit after a completed visit")
        return self


class OwnerCancelRequest(BaseModel):
    reason: Literal["BUSINESS", "CUSTOMER_REQUEST"] = "BUSINESS"
    this_and_later: bool = False


class OwnerRescheduleRequest(ManageRescheduleRequest):
    customer_agreed: Literal[True]


class ReceiptRequest(BaseModel):
    received: Literal[True]
    method: Literal["CASH", "UPI", "CARD", "OTHER"] | None = None


class RefundResolutionRequest(BaseModel):
    outcome: Literal["refunded", "not_received", "retained"]
    note: str | None = Field(default=None, max_length=300)
    owner_attested: Literal[True]
    method: Literal["CASH", "UPI", "CARD", "OTHER"] | None = None
