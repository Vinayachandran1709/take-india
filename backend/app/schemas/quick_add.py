from datetime import date, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.api import ApiModel, BookingInitiateRequest


class OwnerPayment(ApiModel):
    mode: Literal["VISIT", "LINK", "RECEIVED"]
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    method: Literal["UPI", "CASH", "CARD", "OTHER"] | None = None

    @model_validator(mode="after")
    def validate_received(self):
        if self.mode == "RECEIVED" and (self.amount is None or self.method is None):
            raise ValueError("Enter the amount received and how it was paid")
        if self.mode != "RECEIVED" and (self.amount is not None or self.method is not None):
            raise ValueError("Enter a received amount only when it has been received")
        return self


class OwnerBookingRequest(BookingInitiateRequest):
    customer_id: UUID | None = None
    customer_phone: str = ""
    customer_name: str = Field(default="", min_length=2, max_length=160)
    request_id: UUID | None = None
    person_id: UUID | None = None
    person_name: str | None = Field(default=None, min_length=2, max_length=160)
    seats: int = Field(default=1, ge=1, le=6)
    guest_names: list[str] = Field(default_factory=list, max_length=6)
    any_time: bool = False
    over_capacity: bool = False
    client_plan_id: UUID | None = None
    payment: OwnerPayment | None = None

    @model_validator(mode="after")
    def validate_manual(self):
        if self.seat_count != 1 or self.attendee_names or self.for_other_name:
            raise ValueError("Use the owner booking fields")
        if self.customer_id is None and (not self.customer_name or not self.customer_phone):
            raise ValueError("Choose a client or enter their name and phone number")
        if self.person_id is not None and self.person_name is not None:
            raise ValueError("Choose one person")
        if self.guest_names and (
            len(self.guest_names) != self.seats
            or any(not name.strip() or len(name.strip()) > 160 for name in self.guest_names)
        ):
            raise ValueError("Enter one name for each seat")
        if self.seats > 1 and not self.guest_names:
            raise ValueError("Enter one name for each seat")
        if self.use_demo_seat and self.seats != 1:
            raise ValueError("A free trial uses one seat")
        return self


class SeriesDate(ApiModel):
    date: date
    start_time: time | None = None


class SeriesRequest(ApiModel):
    booking: OwnerBookingRequest
    request_id: UUID
    weekdays: list[int] = Field(min_length=1, max_length=7)
    count: int = Field(ge=2, le=24)
    choices: list[SeriesDate] | None = Field(default=None, min_length=1, max_length=24)

    @model_validator(mode="after")
    def validate_series(self):
        if len(set(self.weekdays)) != len(self.weekdays) or any(
            day not in range(7) for day in self.weekdays
        ):
            raise ValueError("Choose valid weekdays")
        if self.booking.payment and self.booking.payment.mode != "VISIT":
            raise ValueError("Repeat visits must be paid at the visit or with a plan")
        if self.choices and len({item.date for item in self.choices}) != len(self.choices):
            raise ValueError("Choose each date only once")
        return self
