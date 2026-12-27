from decimal import Decimal

from pydantic import Field, field_validator, model_validator

from app.core.verticals import VERTICAL_TYPES
from app.schemas.api import (
    ApiModel,
    BatchScheduleCreate,
    OperatingHoursPut,
    ServiceCreate,
    normalized_phone,
)
from app.services.upi import validate_upi_id


class BusinessIdentity(ApiModel):
    business_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=120)
    business_vertical: str
    phone_number: str
    city: str = Field(min_length=2, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=30)
    _normalize_phone = field_validator("phone_number")(normalized_phone)

    @field_validator("business_vertical")
    @classmethod
    def supported_vertical(cls, value):
        if value not in VERTICAL_TYPES:
            raise ValueError("Choose a supported business type")
        return value


class FirstService(ApiModel):
    owner_provides_services: bool = False
    upi_id: str | None = None
    upi_payee_name: str | None = Field(default=None, min_length=2, max_length=120)
    _validate_upi = field_validator("upi_id")(validate_upi_id)
    service: ServiceCreate
    classes: list[BatchScheduleCreate] = Field(default_factory=list, max_length=7)
    teacher_name: str | None = Field(default=None, min_length=2, max_length=120)
    hours: OperatingHoursPut | None = None
    monthly_fee: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def validate_classes(self):
        if self.service.booking_mode == "BATCH" and not self.classes:
            raise ValueError("Choose at least one class session")
        if self.service.booking_mode != "BATCH" and (
            self.classes or self.teacher_name or self.monthly_fee
        ):
            raise ValueError("Class sessions and teacher are for class services")
        if self.service.booking_mode == "CUSTOM_ORDER":
            raise ValueError("Pilot setup supports appointments and classes")
        identity = [(item.day_of_week, item.start_time) for item in self.classes]
        if len(set(identity)) != len(identity):
            raise ValueError("Class sessions cannot be duplicated")
        return self


class FinishPolicy(ApiModel):
    customer_cancellations_allowed: bool = True
    show_staff_to_customers: bool = True
    change_cutoff_hours: int = Field(ge=0, le=2_147_483_647)
