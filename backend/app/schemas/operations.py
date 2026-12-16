"""Tenant dashboard contracts; private management tokens are never included."""

from datetime import date, time
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import BookingStatus, PaymentStatus


class OwnerBooking(BaseModel):
    id: UUID
    booking_reference: str
    service_id: UUID
    service_title: str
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


class BookingPage(BaseModel):
    items: list[OwnerBooking]
    total: int
    offset: int
    limit: int
    timezone: str


class CustomerItem(BaseModel):
    id: UUID
    full_name: str
    phone_number: str
    booking_count: int
    last_visit_date: date | None


class CustomerPage(BaseModel):
    items: list[CustomerItem]
    total: int
    offset: int
    limit: int


class AttendanceRequest(BaseModel):
    attended: bool
