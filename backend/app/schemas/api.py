import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.core.phone import InvalidPhoneNumber, normalize_phone_number
from app.core.verticals import VERTICAL_TYPES
from app.models.enums import BookingMode, BusinessType, CustomFieldType
from app.schemas.appointments import AppointmentOptions, AppointmentSelection, AppointmentTotal
from app.schemas.billing import BillingSummary
from app.schemas.faqs import PublicFaq
from app.services.payment_policy import effective_payment_mode
from app.services.upi import validate_upi_id


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


# No Indian mobile number starts with 0, so this can never reach a real person.
DEMO_PHONE = "+910000000000"


def public_phone(value: str) -> str:
    """The booking service refuses the demo number in every store that is not a demo store."""
    digits = "".join(char for char in value if char.isdigit())
    return DEMO_PHONE if digits in {"0000000000", "910000000000"} else normalized_phone(value)


def normalized_phone(value: str) -> str:
    try:
        return normalize_phone_number(value)
    except InvalidPhoneNumber as exc:
        raise ValueError(str(exc)) from exc


class SignupRequest(ApiModel):
    business_name: str | None = Field(default=None, min_length=2, max_length=160)
    slug: str | None = Field(
        default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=30
    )
    business_type: BusinessType | None = None
    owner_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone_number: str | None = None
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    timezone: str = "Asia/Kolkata"
    # Any value is allowed here: a wrong partner code is ignored and never stops a sign-up.
    referral_code: Any = None
    referral_captured_at: Any = None

    @field_validator("phone_number")
    @classmethod
    def optional_phone(cls, value):
        return normalized_phone(value) if value is not None else None

    @model_validator(mode="after")
    def legacy_profile_complete(self):
        fields = (
            self.business_name,
            self.slug,
            self.business_type,
            self.owner_name,
            self.phone_number,
        )
        if any(value is not None for value in fields) and not all(fields):
            raise ValueError("Provide the complete business profile, or just email and password")
        return self

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).lower()

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Enter a valid IANA timezone") from exc
        return value


class LoginRequest(ApiModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).lower()


class TokenResponse(ApiModel):
    access_token: str
    token_type: str = "bearer"


class MerchantOut(ApiModel):
    instagram_dm_allowed: bool = False
    customer_messages_allowed: bool = False
    morning_message_hour: int | None = 8
    monthly_report_email: bool = True
    settings_pin_set: bool = False
    email_verified: bool = False
    alert_phone: str = ""
    alert_phone_verified: bool = Field(default=False, validation_alias="alert_phone_is_verified")
    customer_cancellations_allowed: bool = True
    show_staff_to_customers: bool = True
    owner_alert_phone: str | None = None
    area: str | None = None
    maps_url: str | None = None
    retain_advance: bool | None = False
    advance_rule: Literal["REFUND_UNTIL", "KEEP"] | None = None
    advance_refund_hours: int | None = 0
    business_vertical: str | None = None
    city: str | None = None
    onboarding_status: str = "complete"
    onboarding_first_service_id: uuid.UUID | None = None
    id: uuid.UUID
    business_name: str
    slug: str
    business_type: BusinessType
    owner_name: str
    phone_number: str
    email: EmailStr
    logo_url: str | None
    cover_image_url: str | None
    address: str | None
    google_place_id: str | None
    timezone: str
    is_active: bool
    change_cutoff_hours: int | None = None
    upi_button_enabled: bool = False
    public_booking_limit: Literal[3, 5, 10] = 5
    review_url: str | None = None
    station_limit: int | None = None
    slot_interval_minutes: int | None = 30
    min_notice_minutes: int | None = 60
    buffer_minutes: int | None = 0
    booking_window_days: int | None = 90
    upi_id: str | None = None
    upi_payee_name: str | None = None
    created_at: datetime
    updated_at: datetime
    billing: BillingSummary | None = None

    @field_validator("upi_button_enabled", mode="before")
    @classmethod
    def default_upi_button(cls, value):
        return False if value is None else value


class AuthResponse(TokenResponse):
    csrf_token: str | None = None
    merchant: MerchantOut


class ForgotPasswordRequest(ApiModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return str(value).lower()


class VerifyEmailRequest(ApiModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class ResetPasswordRequest(ApiModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    password: str = Field(min_length=8, max_length=128)


class MerchantUpdate(ApiModel):
    morning_message_hour: int | None = Field(default=8, ge=6, le=11)
    monthly_report_email: bool = True
    customer_cancellations_allowed: bool = True
    show_staff_to_customers: bool = True
    area: str | None = Field(default=None, max_length=120)
    owner_alert_phone: str | None = None
    slug: str | None = Field(
        default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=30
    )
    maps_url: str | None = Field(default=None, max_length=2048)
    retain_advance: bool | None = None
    advance_rule: Literal["REFUND_UNTIL", "KEEP"] | None = None
    advance_refund_hours: int = Field(default=0, ge=0, le=720)

    @field_validator("maps_url")
    @classmethod
    def directions(cls, value):
        from urllib.parse import urlsplit

        if value is None:
            return None
        parts = urlsplit(value)
        host = parts.netloc.lower()
        long = host in {"google.com", "www.google.com", "google.co.in", "www.google.co.in"}
        if (
            parts.scheme != "https"
            or "\\" in value
            or not (
                (long and (parts.path == "/maps" or parts.path.startswith("/maps/")))
                or (
                    host in {"maps.google.com", "maps.google.co.in", "maps.app.goo.gl"}
                    and bool(parts.path.strip("/") or parts.query)
                )
                or (host == "goo.gl" and parts.path.startswith("/maps/"))
            )
        ):
            raise ValueError("Paste a Google Maps share URL")
        return value

    google_place_id: str | None = Field(
        default=None, min_length=1, max_length=255, pattern=r"^[A-Za-z0-9_-]+$"
    )
    city: str | None = Field(default=None, min_length=2, max_length=120)
    business_vertical: str | None = None
    business_name: str | None = Field(default=None, min_length=2, max_length=160)
    owner_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone_number: str | None = None
    logo_url: str | None = Field(default=None, max_length=500)
    cover_image_url: str | None = Field(default=None, max_length=500)
    address: str | None = None
    timezone: str | None = None
    change_cutoff_hours: int | None = Field(default=None, ge=0, le=2_147_483_647)
    upi_button_enabled: bool = False
    public_booking_limit: Literal[3, 5, 10] = 5
    review_url: str | None = Field(default=None, max_length=2048)
    station_limit: int | None = Field(default=None, ge=1, le=50)
    slot_interval_minutes: Literal[15, 30, 60] = 30
    min_notice_minutes: Literal[0, 60, 120, 240, 720, 1440, 2880] = 60
    buffer_minutes: Literal[0, 5, 10, 15, 20, 30, 45, 60] = 0
    booking_window_days: Literal[14, 30, 60, 90, 180, 365] = 90
    upi_id: str | None = None
    upi_payee_name: str | None = Field(default=None, min_length=2, max_length=120)

    _validate_upi = field_validator("upi_id")(validate_upi_id)

    @field_validator("logo_url", "cover_image_url")
    @classmethod
    def public_image_url(cls, value):
        if value is None:
            return value
        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            raise ValueError("Use a public HTTPS image URL without sign-in credentials")
        return value

    @model_validator(mode="after")
    def require_explicit_policy(self):
        for name in (
            "business_name",
            "owner_name",
            "phone_number",
            "timezone",
            "business_vertical",
            "retain_advance",
            "slug",
        ):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be empty")
        if "change_cutoff_hours" in self.model_fields_set and self.change_cutoff_hours is None:
            raise ValueError("Choose a non-negative cutoff to activate the unified policy")
        return self

    @field_validator("review_url")
    @classmethod
    def verify_review_url(cls, value):
        if value is None:
            return None
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Enter an HTTPS review link")
        return value

    @field_validator("business_vertical")
    @classmethod
    def supported_vertical(cls, value):
        if value is not None and value not in VERTICAL_TYPES:
            raise ValueError("Choose a supported business type")
        return value

    @field_validator("phone_number", "owner_alert_phone")
    @classmethod
    def normalize_optional_phone(cls, value: str | None) -> str | None:
        return normalized_phone(value) if value is not None else None

    @field_validator("timezone")
    @classmethod
    def validate_optional_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Enter a valid IANA timezone") from exc
        return value


class TimeWindow(ApiModel):
    start: time
    end: time

    @model_validator(mode="after")
    def ordered_local_time(self) -> "TimeWindow":
        if self.start.tzinfo or self.end.tzinfo or self.start >= self.end:
            raise ValueError("Enter local opening and closing times in order")
        if any(value.second or value.microsecond for value in (self.start, self.end)):
            raise ValueError("Use whole minutes")
        return self


def validate_windows(windows: list[TimeWindow]) -> None:
    if len(windows) > 4:
        raise ValueError("Use at most four windows per day")
    if any(left.end > right.start for left, right in zip(windows, windows[1:], strict=False)):
        raise ValueError("List operating windows in order without overlaps")


class StaffCreate(ApiModel):
    name: str = Field(min_length=1, max_length=120)


class StaffUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None
    weekly_hours: dict[str, list[TimeWindow]] | None = None

    @field_validator("weekly_hours")
    @classmethod
    def valid_weekly_hours(cls, value):
        for day, windows in (value or {}).items():
            if day not in {"0", "1", "2", "3", "4", "5", "6"}:
                raise ValueError("Use weekday keys 0 through 6, starting Sunday")
            validate_windows(windows)
        return value or None


class StaffOut(ApiModel):
    id: uuid.UUID
    name: str
    is_active: bool
    created_at: datetime
    weekly_hours: dict[str, list[TimeWindow]] | None = None


class ServiceValues(ApiModel):
    repeat_after_days: int | None = Field(default=None, ge=1, le=730)
    before_visit_note: str | None = Field(default=None, max_length=300)
    demo_seats_per_session: int | None = Field(default=None, ge=1, le=20)
    appointment_options: AppointmentOptions | None = None
    is_free_demo: bool = False
    title: str = Field(min_length=2, max_length=160)
    description: str | None = None
    category: str = Field(min_length=1, max_length=100)
    booking_mode: BookingMode
    price: Decimal = Field(ge=0, decimal_places=2, max_digits=12)
    payment_mode: Literal["NONE", "ADVANCE", "FULL"] | None = None
    advance_token_amount: Decimal = Field(default=Decimal("0.00"), ge=0, decimal_places=2)
    duration_minutes: int | None = None
    max_capacity: int | None = None
    prep_lead_time_hours: int | None = None
    reschedule_cutoff_hours: int | None = Field(default=None, ge=0)
    allow_cancellations: bool = False
    cancel_cutoff_hours: int = Field(default=0, ge=0)
    is_active: bool = True
    staff_member_ids: list[uuid.UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_mode_fields(self) -> "ServiceValues":
        if self.demo_seats_per_session is not None and (
            self.booking_mode != BookingMode.BATCH or self.is_free_demo or self.price <= 0
        ):
            raise ValueError("Shared demo seats require a paid class")
        self.payment_mode = effective_payment_mode(self)
        if self.is_free_demo:
            self.price = Decimal("0.00")
        if self.payment_mode == "NONE":
            self.advance_token_amount = Decimal("0.00")
        elif self.payment_mode == "FULL":
            if self.price == 0:
                raise ValueError("Set a price before asking for full payment.")
            self.advance_token_amount = self.price
        elif not 0 < self.advance_token_amount <= self.price:
            if self.advance_token_amount > self.price:
                raise ValueError("advance_token_amount cannot exceed price")
            raise ValueError("Enter an advance amount above zero.")
        if self.appointment_options:
            if self.booking_mode != BookingMode.APPOINTMENT or self.is_free_demo:
                raise ValueError("Appointment options require a regular appointment service")
            if self.payment_mode == "ADVANCE" and any(
                item.price < self.advance_token_amount for item in self.appointment_options.variants
            ):
                raise ValueError("Each variant price must cover the configured advance")
        if self.booking_mode == BookingMode.APPOINTMENT:
            if self.duration_minutes is None or self.duration_minutes <= 0:
                raise ValueError("duration_minutes must be positive for appointments")
        elif self.booking_mode == BookingMode.BATCH:
            if self.max_capacity is None or self.max_capacity <= 0:
                raise ValueError("max_capacity must be positive for batch services")
        elif self.prep_lead_time_hours is None or self.prep_lead_time_hours < 0:
            raise ValueError("prep_lead_time_hours is required for custom orders")
        if len(set(self.staff_member_ids)) != len(self.staff_member_ids):
            raise ValueError("staff_member_ids cannot contain duplicates")
        return self


class ServiceCreate(ServiceValues):
    @model_validator(mode="after")
    def whole_rupee_inputs(self):
        validate_service_money(self)
        return self


class ServiceUpdate(ApiModel):
    repeat_after_days: int | None = Field(default=None, ge=1, le=730)
    before_visit_note: str | None = Field(default=None, max_length=300)
    demo_seats_per_session: int | None = Field(default=None, ge=1, le=20)
    appointment_options: AppointmentOptions | None = None
    is_free_demo: bool | None = None
    title: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = None
    category: str | None = Field(default=None, min_length=1, max_length=100)
    booking_mode: BookingMode | None = None
    price: Decimal | None = Field(default=None, ge=0, decimal_places=2, max_digits=12)
    payment_mode: Literal["NONE", "ADVANCE", "FULL"] | None = None
    advance_token_amount: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    duration_minutes: int | None = None
    max_capacity: int | None = None
    prep_lead_time_hours: int | None = None
    reschedule_cutoff_hours: int | None = Field(default=None, ge=0)
    allow_cancellations: bool | None = None
    cancel_cutoff_hours: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    staff_member_ids: list[uuid.UUID] | None = None

    @model_validator(mode="after")
    def whole_rupee_inputs(self):
        validate_service_money(self)
        return self


def validate_service_money(value):
    """Validate newly supplied prices, never round stored or booked legacy money."""
    amounts = [getattr(value, name, None) for name in ("price", "advance_token_amount")]
    options = getattr(value, "appointment_options", None)
    if options:
        amounts.extend(item.price for item in [*options.variants, *options.add_ons])
    if any(amount is not None and amount != amount.to_integral_value() for amount in amounts):
        raise ValueError("Enter prices and advances in whole rupees")


class PhotoOut(ApiModel):
    id: uuid.UUID
    url: str
    thumb_url: str
    width: int
    height: int


class ServiceOut(ApiModel):
    repeat_after_days: int | None = None
    before_visit_note: str | None = None
    photos: list[PhotoOut] = Field(default_factory=list)
    demo_seats_per_session: int | None = None
    appointment_options: AppointmentOptions | None = None
    is_free_demo: bool = False
    id: uuid.UUID
    title: str
    description: str | None
    category: str
    booking_mode: BookingMode
    price: Decimal
    payment_mode: Literal["NONE", "ADVANCE", "FULL"] | None = None
    advance_token_amount: Decimal
    duration_minutes: int | None
    max_capacity: int | None
    prep_lead_time_hours: int | None
    reschedule_cutoff_hours: int | None
    allow_cancellations: bool
    cancel_cutoff_hours: int
    is_active: bool
    staff_member_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CustomFieldCreate(ApiModel):
    field_label: str = Field(min_length=1, max_length=160)
    field_type: CustomFieldType
    options: list[str] | None = None
    is_required: bool = False
    display_order: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_field(self) -> "CustomFieldCreate":
        from app.services.custom_fields import generic_note

        if generic_note(self):
            self.is_required = False
        if self.field_type == CustomFieldType.DROPDOWN:
            if not self.options or any(not option.strip() for option in self.options):
                raise ValueError("Dropdown fields require non-empty options")
            if len(set(self.options)) != len(self.options):
                raise ValueError("Dropdown options must be unique")
        elif self.options:
            raise ValueError("Only dropdown fields may define options")
        if self.field_type == CustomFieldType.FILE_UPLOAD:
            raise ValueError("Choose a text, dropdown or checkbox question")
        return self


class CustomFieldUpdate(ApiModel):
    field_label: str | None = Field(default=None, min_length=1, max_length=160)
    field_type: CustomFieldType | None = None
    options: list[str] | None = None
    is_required: bool | None = None
    display_order: int | None = Field(default=None, ge=0)


class CustomFieldOut(ApiModel):
    id: uuid.UUID
    service_id: uuid.UUID
    field_label: str
    field_type: CustomFieldType
    options: list[str] | None
    is_required: bool
    display_order: int

    @model_validator(mode="after")
    def optional_generic_note(self):
        from app.services.custom_fields import generic_note

        if generic_note(self):
            self.is_required = False
        return self


class OperatingHourIn(ApiModel):
    day_of_week: int = Field(ge=0, le=6)
    open_time: time | None = None
    close_time: time | None = None
    is_closed: bool = False
    additional_windows: list[TimeWindow] | None = None

    @model_validator(mode="after")
    def validate_interval(self) -> "OperatingHourIn":
        if self.is_closed:
            self.open_time = None
            self.close_time = None
            self.additional_windows = None
        elif self.open_time is None or self.close_time is None or self.open_time >= self.close_time:
            raise ValueError("Open days require open_time before close_time")
        elif self.additional_windows:
            validate_windows([TimeWindow(start=self.open_time, end=self.close_time),
                              *self.additional_windows])
        else:
            self.additional_windows = None
        return self


class OperatingHourOut(OperatingHourIn):
    id: uuid.UUID


class OperatingHoursPut(ApiModel):
    days: list[OperatingHourIn] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def unique_days(self) -> "OperatingHoursPut":
        weekdays = [day.day_of_week for day in self.days]
        if len(set(weekdays)) != len(weekdays):
            raise ValueError("Each day_of_week may appear only once")
        return self


class BatchScheduleCreate(ApiModel):
    staff_member_id: uuid.UUID | None = None
    day_of_week: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    max_capacity: int = Field(gt=0)
    is_active: bool = True

    @model_validator(mode="after")
    def valid_interval(self) -> "BatchScheduleCreate":
        if self.start_time.tzinfo is not None or self.end_time.tzinfo is not None:
            raise ValueError("Use local class times without timezone offsets")
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time")
        return self


class BatchScheduleUpdate(ApiModel):
    group_ids: list[uuid.UUID] | None = Field(default=None, min_length=2, max_length=7)
    confirmed_student_move: bool = False
    staff_member_id: uuid.UUID | None = None
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    max_capacity: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class BatchScheduleOut(BatchScheduleCreate):
    students: int = 0
    one_off_date: date | None = None
    id: uuid.UUID
    service_id: uuid.UUID


class PublicMerchantOut(ApiModel):
    is_demo_store: bool = False
    today: date | None = None
    customer_cancellations_allowed: bool = True
    show_staff_to_customers: bool = True
    area: str | None = None
    maps_url: str | None = None
    advance_rule: Literal["REFUND_UNTIL", "KEEP"] | None = None
    advance_refund_hours: int | None = None
    min_notice_minutes: int | None = 60
    booking_window_days: int | None = 90
    booking_window_end: date | None = None
    business_name: str
    slug: str
    business_type: BusinessType
    logo_url: str | None
    cover_image_url: str | None
    address: str | None
    timezone: str
    accepting_bookings: bool = True
    phone_number: str = ""
    city: str | None = None
    business_vertical: str | None = None
    google_place_id: str | None = None
    change_cutoff_hours: int | None = None


class PublicStaffOut(ApiModel):
    id: uuid.UUID
    name: str


class PublicServiceOut(ApiModel):
    workshop_date: date | None = None
    photos: list[PhotoOut] = Field(default_factory=list)
    demo_seats_per_session: int | None = None
    appointment_options: AppointmentOptions | None = None
    is_free_demo: bool = False
    id: uuid.UUID
    title: str
    description: str | None
    category: str
    booking_mode: BookingMode
    price: Decimal
    payment_mode: Literal["NONE", "ADVANCE", "FULL"] | None = None
    advance_token_amount: Decimal
    duration_minutes: int | None
    max_capacity: int | None
    prep_lead_time_hours: int | None
    reschedule_cutoff_hours: int | None
    allow_cancellations: bool
    cancel_cutoff_hours: int
    custom_fields: list[CustomFieldOut]


class StorefrontResponse(ApiModel):
    merchant: PublicMerchantOut
    faqs: list[PublicFaq] = Field(default_factory=list)
    categories: list[str]
    services: list[PublicServiceOut]
    hours: list[OperatingHourIn] = Field(default_factory=list)


class AvailabilityResponse(ApiModel):
    appointment_total: AppointmentTotal | None = None
    service_id: uuid.UUID
    booking_mode: BookingMode
    date: date
    available_slots: list[dict[str, Any]]
    earliest_allowed_at: datetime | None = None


class BookingInitiateRequest(ApiModel):
    use_demo_seat: bool = False
    appointment: AppointmentSelection | None = None
    expected_appointment: AppointmentTotal | None = None
    customer_note: str | None = Field(default=None, max_length=500)
    retention_acknowledged: bool = False
    turnstile_token: SecretStr | None = Field(default=None, max_length=2048)
    service_id: uuid.UUID
    customer_name: str = Field(min_length=2, max_length=160)
    customer_phone: str
    for_other_name: str | None = Field(default=None, min_length=2, max_length=160)
    seat_count: int = Field(default=1, ge=1, le=6)
    attendee_names: list[str] = Field(default_factory=list, max_length=6)
    whatsapp_consent: bool = False
    offers_consent: bool = False
    booking_date: date
    start_time: time | None = None
    end_time: time | None = None
    staff_member_id: uuid.UUID | None = None
    batch_schedule_id: uuid.UUID | None = None
    custom_field_responses: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def refuse_owner_options(cls, value):
        if cls is BookingInitiateRequest and isinstance(value, dict) and value.keys() & {
            "request_id", "customer_id", "person_id", "person_name", "seats", "guest_names",
            "any_time", "over_capacity", "client_plan_id", "payment",
        }:
            raise ValueError("These options are available only to the business")
        return value

    @model_validator(mode="after")
    def attendee_selection(self):
        if self.seat_count == 1 and self.attendee_names:
            raise ValueError("Enter names only when booking more than one seat")
        if self.seat_count > 1 and (
            self.use_demo_seat or len(self.attendee_names) != self.seat_count
            or any(not 2 <= len(name.strip()) <= 160 for name in self.attendee_names)
        ):
            raise ValueError("Enter one name for each paid seat")
        return self

    _normalize_phone = field_validator("customer_phone")(public_phone)


class BookingInitiateResponse(ApiModel):
    seats: int = 1
    owner_booking_id: uuid.UUID | None = None
    # Owner bookings only: the connected number sends the message, so no draft is offered.
    sends_message: bool = False
    is_demo: bool = False
    public_booking_token: str | None = None
    management_token: str | None = None
    booking_reference: str
    booking_status: str
    payment_status: str
    booking_date: date
    start_time: time
    end_time: time
    staff_member_id: uuid.UUID | None
    batch_schedule_id: uuid.UUID | None
    amount_to_pay: Decimal
    currency: str = "INR"
    hold_expires_at: datetime | None
    payment: dict[str, str | None] | None = None
    advance_status: str = "PAY_AT_VENUE"
    server_now: datetime | None = None
