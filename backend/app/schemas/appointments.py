from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Variant(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: UUID
    label: str = Field(min_length=1, max_length=100)
    price: Decimal = Field(ge=0, decimal_places=2, max_digits=10)
    minutes: int | None = Field(default=None, ge=1, le=720)


class AddOn(Variant):
    minutes: int = Field(default=0, ge=0, le=720)
    exclusive_group: str | None = Field(default=None, min_length=1, max_length=64)


class AppointmentOptions(BaseModel):
    variants: list[Variant] = Field(default_factory=list, max_length=12)
    add_ons: list[AddOn] = Field(default_factory=list, max_length=12)
    allow_combination: bool = False

    @model_validator(mode="after")
    def unique_options(self):
        ids = [item.id for item in [*self.variants, *self.add_ons]]
        if len(ids) != len(set(ids)):
            raise ValueError("Appointment option identifiers must be unique")
        return self


class AppointmentSelection(BaseModel):
    variant_id: UUID | None = None
    add_on_ids: list[UUID] = Field(default_factory=list, max_length=3)
    additional_service_ids: list[UUID] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def unique_selection(self):
        for values in [self.add_on_ids, self.additional_service_ids]:
            if len(set(values)) != len(values):
                raise ValueError("Select each option or service only once")
        return self


class AppointmentItem(BaseModel):
    service_id: UUID
    label: str
    price: Decimal
    minutes: int
    kind: str
    option_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)


class AppointmentTotal(BaseModel):
    items: list[AppointmentItem]
    total_price: Decimal
    advance: Decimal
    duration_minutes: int
