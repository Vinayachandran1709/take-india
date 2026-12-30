"""Stage 2 plan inputs and public request limits."""

from datetime import date, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, SecretStr, field_validator, model_validator

from app.schemas.api import ApiModel, normalized_phone

METHOD = Literal["UPI", "CASH", "CARD", "OTHER"]


class PlanOfferInput(ApiModel):
    name: str = Field(min_length=2, max_length=120)
    kind: Literal["MONTHLY", "SESSIONS"]
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    months: Literal[1, 3, 6, 12] | None = None
    sessions: int | None = Field(default=None, ge=1, le=200)
    valid_days: int | None = Field(default=None, ge=1, le=730)
    no_show_counts: bool = False
    show_on_store: bool = True
    is_active: bool = True
    service_ids: list[UUID] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def validate_terms(self):
        if self.kind == "MONTHLY" and (
            self.months is None or self.sessions or self.valid_days
        ):
            raise ValueError("Select the monthly billing period")
        if self.kind == "SESSIONS" and (
            self.months or not self.sessions or not self.valid_days
        ):
            raise ValueError("Enter the number of sessions and the days they are valid")
        if len(set(self.service_ids)) != len(self.service_ids):
            raise ValueError("Choose each service only once")
        return self


class PlanOfferCreate(PlanOfferInput):
    request_id: UUID | None = None


class PlanReceipt(ApiModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    method: METHOD
    covers_till: date | None = None
    request_id: UUID | None = None


class PlanAssignment(ApiModel):
    offer_id: UUID
    person_id: UUID
    starts_on: date
    request_id: UUID
    batch_ids: list[UUID] = Field(default_factory=list, max_length=28)
    payment: PlanReceipt | None = None
    over_capacity: bool = False


class PublicPlanInput(ApiModel):
    @model_validator(mode="before")
    @classmethod
    def refuse_owner_options(cls, value):
        if isinstance(value, dict) and value.keys() & {"any_time", "over_capacity"}:
            raise ValueError("These options are available only to the business")
        return value


class PublicPlanJoin(PublicPlanInput):
    customer_name: str = Field(min_length=2, max_length=160)
    customer_phone: str
    for_other_name: str | None = Field(default=None, min_length=2, max_length=160)
    starts_on: date
    batch_ids: list[UUID] = Field(default_factory=list, max_length=28)
    whatsapp_consent: bool = True
    offers_consent: bool = False
    turnstile_token: SecretStr | None = Field(default=None, max_length=2048)
    _normalize_phone = field_validator("customer_phone")(normalized_phone)


class PlanDecision(ApiModel):
    action: Literal["RECEIVED", "NOT_RECEIVED", "ACTIVATE", "DECLINE"]
    due_id: UUID | None = None
    payment: PlanReceipt | None = None
    over_capacity: bool = False


class SessionAdjustment(ApiModel):
    request_id: UUID
    change: Literal[-1, 1]
    reason: str = Field(min_length=2, max_length=120)


class PlanEnd(ApiModel):
    last_day: date
    keep: list[UUID] = Field(default_factory=list, max_length=100)
    cancel: list[UUID] = Field(default_factory=list, max_length=100)


class PrivatePlanBooking(PublicPlanInput):
    token: SecretStr = Field(min_length=43, max_length=43)
    service_id: UUID
    booking_date: date
    start_time: time | None = None
    end_time: time | None = None
    batch_schedule_id: UUID | None = None
    staff_member_id: UUID | None = None
    customer_note: str | None = Field(default=None, max_length=500)
    custom_field_responses: dict = Field(default_factory=dict)
    request_id: UUID | None = None
