"""Merchant-facing upcoming booking agenda."""

from datetime import date, time
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import BookingStatus


class AgendaBooking(BaseModel):
    id: UUID
    booking_reference: str
    booking_date: date
    start_time: time
    end_time: time
    booking_status: BookingStatus
    staff_name: str | None = None
    advance_status: str | None = None
    has_answers: bool = False
    service_title: str
    customer_name: str
    customer_phone: str


class AgendaResponse(BaseModel):
    today: date
    tomorrow: date
    timezone: str
    bookings: list[AgendaBooking]
