import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import (
    BookingMode,
    BookingStatus,
    BusinessType,
    CustomFieldType,
    PaymentStatus,
)


def enum_type(enum: type, name: str) -> Enum:
    return Enum(enum, name=name, values_callable=lambda values: [item.value for item in values])


class Merchant(TimestampMixin, Base):
    __tablename__ = "merchants"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_merchants_slug"),
        UniqueConstraint("email", name="uq_merchants_email"),
        ForeignKeyConstraint(
            ["onboarding_first_service_id", "id"],
            ["services.id", "services.merchant_id"],
            name="fk_merchant_onboarding_service_tenant",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "onboarding_status IN ('profile','service','policy','complete')",
            name="merchant_onboarding_status",
        ),
        CheckConstraint("auth_version >= 0", name="merchant_auth_version"),
        CheckConstraint(
            "business_vertical IS NULL OR business_vertical IN ('SALON',"
            "'BRIDAL_STUDIO','NAIL_STUDIO','YOGA_DANCE','BEAUTY_CLINIC','HEALTH_WELLNESS',"
            "'EDUCATION','GYM_FITNESS','PET_GROOMING','REPAIRS','PROFESSIONAL')",
            name="merchant_business_vertical",
        ),
        CheckConstraint(
            "change_cutoff_hours IS NULL OR change_cutoff_hours >= 0",
            name="merchant_change_cutoff_nonnegative",
        ),
        CheckConstraint(
            "subscription_status IN ('trialing', 'active', 'past_due', 'expired', 'cancelled')",
            name="merchant_subscription_status",
        ),
        CheckConstraint("advance_rule IN ('REFUND_UNTIL','KEEP')", name="advance_rule"),
        CheckConstraint("advance_refund_hours BETWEEN 0 AND 720", name="advance_refund_hours"),
        CheckConstraint("slot_interval_minutes IN (15,30,60)", name="slot_interval_minutes"),
        CheckConstraint("min_notice_minutes BETWEEN 0 AND 10080", name="min_notice_minutes"),
        CheckConstraint("buffer_minutes BETWEEN 0 AND 120", name="buffer_minutes"),
        CheckConstraint("booking_window_days BETWEEN 1 AND 365", name="booking_window_days"),
        CheckConstraint("station_limit BETWEEN 1 AND 50", name="station_limit"),
        CheckConstraint("public_booking_limit IN (3,5,10)", name="public_booking_limit"),
        CheckConstraint("morning_message_hour BETWEEN 6 AND 11", name="morning_message_hour"),
        CheckConstraint(
            "NOT is_demo_store OR (slug LIKE 'demo-%' AND upi_id IS NULL"
            " AND razorpay_subscription_id IS NULL AND owner_alert_phone IS NULL)",
            name="demo_store",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    business_vertical: Mapped[str | None] = mapped_column(String(24))
    area: Mapped[str | None] = mapped_column(String(120))
    owner_alert_phone: Mapped[str | None] = mapped_column(String(24))
    maps_url: Mapped[str | None] = mapped_column(String(2048))
    owner_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    city: Mapped[str | None] = mapped_column(String(120))
    auth_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    onboarding_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="profile", server_default=text("'profile'")
    )
    onboarding_first_service_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    onboarding_service_hash: Mapped[str | None] = mapped_column(String(64))
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    business_type: Mapped[BusinessType] = mapped_column(
        enum_type(BusinessType, "business_type"), nullable=False
    )
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    address: Mapped[str | None] = mapped_column(Text)
    google_place_id: Mapped[str | None] = mapped_column(String(255))
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # NULL preserves legacy per-service behavior until an explicit conflict choice.
    change_cutoff_hours: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=24, server_default=text("24")
    )
    upi_id: Mapped[str | None] = mapped_column(String(255))
    upi_payee_name: Mapped[str | None] = mapped_column(String(120))

    upi_button_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    advance_rule: Mapped[str | None] = mapped_column(String(16))
    advance_refund_hours: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    slot_interval_minutes: Mapped[int] = mapped_column(Integer, server_default=text("30"))
    min_notice_minutes: Mapped[int] = mapped_column(Integer, server_default=text("60"))
    buffer_minutes: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    booking_window_days: Mapped[int] = mapped_column(Integer, server_default=text("90"))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    alert_phone_verified: Mapped[str | None] = mapped_column(String(24))
    settings_pin_hash: Mapped[str | None] = mapped_column(String(255))
    settings_pin_failures: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    settings_pin_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    station_limit: Mapped[int | None] = mapped_column(Integer)
    public_booking_limit: Mapped[int] = mapped_column(Integer, server_default=text("5"))
    morning_message_hour: Mapped[int | None] = mapped_column(Integer, server_default=text("8"))
    monthly_report_email: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    review_url: Mapped[str | None] = mapped_column(String(2048))
    setup_marks: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    setup_hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo_store: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    manual_access_until: Mapped[date | None] = mapped_column(Date)
    # The partner link used at sign-up. Saved once, never changed.
    referral_code: Mapped[str | None] = mapped_column(String(64))
    referral_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    referral_note: Mapped[str | None] = mapped_column(String(40))

    @property
    def settings_pin_set(self) -> bool:
        return bool(self.settings_pin_hash)

    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trial_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retain_advance: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    subscription_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="trialing", server_default=text("'trialing'")
    )
    razorpay_subscription_id: Mapped[str | None] = mapped_column(String(80), unique=True)
    subscription_plan_id: Mapped[str | None] = mapped_column(String(80))
    subscription_amount_paise: Mapped[int | None] = mapped_column(Integer)
    subscription_legacy_eligible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    customer_cancellations_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    show_staff_to_customers: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    checkout_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    subscription_authenticated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    billing_delinquent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def alert_phone(self) -> str:
        return self.owner_alert_phone or self.phone_number

    @property
    def alert_phone_is_verified(self) -> bool:
        return bool(self.alert_phone and self.alert_phone_verified == self.alert_phone)

    services: Mapped[list["Service"]] = relationship(
        back_populates="merchant", foreign_keys="Service.merchant_id"
    )
    staff_members: Mapped[list["StaffMember"]] = relationship(back_populates="merchant")


class StaffMember(Base):
    __tablename__ = "staff_members"
    __table_args__ = (UniqueConstraint("id", "merchant_id", name="uq_staff_id_merchant"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    weekly_hours: Mapped[dict[str, list[dict[str, str]]] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False
    )

    merchant: Mapped[Merchant] = relationship(back_populates="staff_members")


class Service(TimestampMixin, Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("id", "merchant_id", name="uq_services_id_merchant"),
        CheckConstraint("price >= 0", name="price_nonnegative"),
        CheckConstraint("advance_token_amount >= 0", name="advance_nonnegative"),
        CheckConstraint("payment_mode IN ('NONE','ADVANCE','FULL')", name="payment_mode"),
        CheckConstraint("repeat_after_days BETWEEN 1 AND 730", name="repeat_after_days"),
        CheckConstraint("advance_token_amount <= price", name="advance_not_above_price"),
        CheckConstraint(
            "NOT is_free_demo OR (price = 0 AND advance_token_amount = 0)", name="service_demo_free"
        ),
        CheckConstraint(
            "reschedule_cutoff_hours IS NULL OR reschedule_cutoff_hours >= 0",
            name="reschedule_cutoff_nonnegative",
        ),
        CheckConstraint("cancel_cutoff_hours >= 0", name="cancel_cutoff_nonnegative"),
        CheckConstraint(
            "booking_mode <> 'APPOINTMENT' OR "
            "(duration_minutes IS NOT NULL AND duration_minutes > 0)",
            name="appointment_duration",
        ),
        CheckConstraint(
            "booking_mode <> 'BATCH' OR (max_capacity IS NOT NULL AND max_capacity > 0)",
            name="batch_capacity",
        ),
        CheckConstraint(
            "booking_mode <> 'CUSTOM_ORDER' OR "
            "(prep_lead_time_hours IS NOT NULL AND prep_lead_time_hours >= 0)",
            name="custom_lead_time",
        ),
        Index("ix_services_merchant_active", "merchant_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    booking_mode: Mapped[BookingMode] = mapped_column(
        enum_type(BookingMode, "booking_mode"), nullable=False
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_free_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    advance_token_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    payment_mode: Mapped[str | None] = mapped_column(String(8))
    repeat_after_days: Mapped[int | None] = mapped_column(Integer)
    before_visit_note: Mapped[str | None] = mapped_column(String(300))
    appointment_options: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    demo_seats_per_session: Mapped[int | None] = mapped_column(Integer)
    max_capacity: Mapped[int | None] = mapped_column(Integer)
    prep_lead_time_hours: Mapped[int | None] = mapped_column(Integer)
    # A null reschedule cutoff disables self-service rescheduling. Existing services
    # start with both customer-managed actions disabled until the owner opts in.
    reschedule_cutoff_hours: Mapped[int | None] = mapped_column(Integer)
    allow_cancellations: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    cancel_cutoff_hours: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    merchant: Mapped[Merchant] = relationship(back_populates="services", foreign_keys=[merchant_id])
    custom_fields: Mapped[list["ServiceCustomField"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )
    batch_schedules: Mapped[list["BatchSchedule"]] = relationship(back_populates="service")


class ServiceStaff(Base):
    __tablename__ = "service_staff"
    __table_args__ = (
        PrimaryKeyConstraint("service_id", "staff_member_id", name="pk_service_staff"),
        ForeignKeyConstraint(
            ["service_id", "merchant_id"],
            ["services.id", "services.merchant_id"],
            ondelete="CASCADE",
            name="fk_service_staff_service_tenant",
        ),
        ForeignKeyConstraint(
            ["staff_member_id", "merchant_id"],
            ["staff_members.id", "staff_members.merchant_id"],
            ondelete="CASCADE",
            name="fk_service_staff_staff_tenant",
        ),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    staff_member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class ServiceCustomField(Base):
    __tablename__ = "service_custom_fields"
    __table_args__ = (
        ForeignKeyConstraint(
            ["service_id", "merchant_id"],
            ["services.id", "services.merchant_id"],
            ondelete="CASCADE",
            name="fk_custom_fields_service_tenant",
        ),
        UniqueConstraint("service_id", "field_label", name="uq_custom_field_label"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    field_label: Mapped[str] = mapped_column(String(160), nullable=False)
    field_type: Mapped[CustomFieldType] = mapped_column(
        enum_type(CustomFieldType, "custom_field_type"), nullable=False
    )
    options: Mapped[list[str] | None] = mapped_column(JSONB)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    service: Mapped[Service] = relationship(back_populates="custom_fields")


class OperatingHour(Base):
    __tablename__ = "operating_hours"
    __table_args__ = (
        UniqueConstraint("merchant_id", "day_of_week", name="uq_operating_hours_day"),
        CheckConstraint("day_of_week BETWEEN 0 AND 6", name="valid_weekday"),
        CheckConstraint(
            "is_closed OR "
            "(open_time IS NOT NULL AND close_time IS NOT NULL AND open_time < close_time)",
            name="valid_open_interval",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    open_time: Mapped[time | None] = mapped_column(Time)
    close_time: Mapped[time | None] = mapped_column(Time)
    additional_windows: Mapped[list[dict[str, str]] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class BatchSchedule(Base):
    __tablename__ = "batch_schedules"
    __table_args__ = (
        UniqueConstraint("id", "merchant_id", name="uq_batch_schedule_id_merchant"),
        ForeignKeyConstraint(
            ["staff_member_id", "merchant_id"],
            ["staff_members.id", "staff_members.merchant_id"],
            name="fk_batch_staff_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["service_id", "merchant_id"],
            ["services.id", "services.merchant_id"],
            ondelete="RESTRICT",
            name="fk_batch_schedules_service_tenant",
        ),
        Index(
            "uq_batch_schedule_identity",
            "service_id",
            "day_of_week",
            "start_time",
            unique=True,
            postgresql_where=text("one_off_date IS NULL AND is_active"),
        ),
        Index(
            "uq_batch_one_off_identity",
            "service_id",
            "one_off_date",
            "start_time",
            unique=True,
            postgresql_where=text("one_off_date IS NOT NULL AND is_active"),
        ),
        CheckConstraint("day_of_week BETWEEN 0 AND 6", name="valid_weekday"),
        CheckConstraint("start_time < end_time", name="valid_interval"),
        CheckConstraint("max_capacity > 0", name="positive_capacity"),
        Index("ix_batch_schedules_service_weekday", "service_id", "day_of_week"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    # One-off rows are created only by a confirmed EXTRA_SESSION operation.
    one_off_date: Mapped[date | None] = mapped_column(Date)
    staff_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    max_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    service: Mapped[Service] = relationship(back_populates="batch_schedules")


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("id", "merchant_id", name="uq_customers_id_merchant"),
        UniqueConstraint("merchant_id", "phone_number", name="uq_customer_merchant_phone"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(20), nullable=False)
    total_bookings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_visit_date: Mapped[date | None] = mapped_column(Date)
    offers_opt_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offers_opt_in_version: Mapped[str | None] = mapped_column(String(16))
    offers_opt_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    messages_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    messages_ok_version: Mapped[str | None] = mapped_column(String(16))
    messages_stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Booking(TimestampMixin, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("buffer_minutes BETWEEN 0 AND 120", name="buffer_minutes"),
        ForeignKeyConstraint(
            ["service_id", "merchant_id"],
            ["services.id", "services.merchant_id"],
            ondelete="RESTRICT",
            name="fk_bookings_service_tenant",
        ),
        ForeignKeyConstraint(
            ["customer_id", "merchant_id"],
            ["customers.id", "customers.merchant_id"],
            ondelete="RESTRICT",
            name="fk_bookings_customer_tenant",
        ),
        ForeignKeyConstraint(
            ["staff_member_id", "merchant_id"],
            ["staff_members.id", "staff_members.merchant_id"],
            ondelete="RESTRICT",
            name="fk_bookings_staff_tenant",
        ),
        ForeignKeyConstraint(
            ["batch_schedule_id", "merchant_id"],
            ["batch_schedules.id", "batch_schedules.merchant_id"],
            ondelete="RESTRICT",
            name="fk_bookings_batch_tenant",
        ),
        ForeignKeyConstraint(
            ["person_id", "merchant_id"], ["people.id", "people.merchant_id"],
            name="fk_bookings_person_tenant", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["client_plan_id", "merchant_id"], ["client_plans.id", "client_plans.merchant_id"],
            name="fk_bookings_plan_tenant", ondelete="RESTRICT",
        ),
        CheckConstraint("seats BETWEEN 1 AND 6", name="seats"),
        CheckConstraint("source IN ('STORE','OWNER','PLAN')", name="source"),
        UniqueConstraint("merchant_id", "request_id", name="uq_bookings_request"),
        UniqueConstraint(
            "merchant_id", "customer_request_id", name="uq_bookings_customer_request"
        ),
        Index("ix_bookings_series_id", "series_id"),
        UniqueConstraint("booking_reference", name="uq_bookings_reference"),
        UniqueConstraint("management_token_hash", name="uq_bookings_management_token_hash"),
        UniqueConstraint("captcha_token_hash", name="uq_bookings_captcha_token_hash"),
        UniqueConstraint("id", "merchant_id", name="uq_booking_id_merchant"),
        CheckConstraint(
            "advance_status IN ('PAY_AT_VENUE','AWAITING','CLAIMED','RECEIVED','NOT_RECEIVED')",
            name="booking_advance_status",
        ),
        CheckConstraint("start_time < end_time", name="valid_interval"),
        CheckConstraint("total_amount >= 0", name="total_nonnegative"),
        CheckConstraint(
            "NOT is_demo OR (total_amount = 0 AND amount_to_pay = 0)", name="booking_demo_free"
        ),
        CheckConstraint("amount_to_pay >= 0", name="payable_nonnegative"),
        CheckConstraint("amount_to_pay <= total_amount", name="payable_not_above_total"),
        CheckConstraint(
            "booking_status <> 'PENDING_PAYMENT' OR hold_expires_at IS NOT NULL",
            name="pending_requires_expiry",
        ),
        Index("ix_bookings_merchant_date", "merchant_id", "booking_date"),
        Index("ix_bookings_merchant_customer_created", "merchant_id", "customer_id", "created_at"),
        Index("ix_bookings_service_date", "service_id", "booking_date"),
        Index("ix_bookings_staff_date", "staff_member_id", "booking_date"),
        Index(
            "uq_booking_demo_customer",
            "merchant_id",
            "customer_id",
            text("coalesce(person_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            unique=True,
            postgresql_where=text("is_demo AND booking_status <> 'CANCELLED'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_reference: Mapped[str] = mapped_column(String(32), nullable=False)
    captcha_token_hash: Mapped[str | None] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    seats: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    source: Mapped[str] = mapped_column(String(8), server_default=text("'STORE'"))
    request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Set when the customer books with a private plan link; request_id belongs to the owner.
    customer_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    series_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    client_plan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    original_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    staff_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    batch_schedule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    booking_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    customer_display_name: Mapped[str | None] = mapped_column(String(160))
    appointment_items: Mapped[list[dict] | None] = mapped_column(JSONB(none_as_null=True))
    customer_note: Mapped[str | None] = mapped_column(String(500))
    staff_requested: Mapped[bool | None] = mapped_column(Boolean)
    attendance_marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    service_title: Mapped[str | None] = mapped_column(String(160))
    service_category: Mapped[str | None] = mapped_column(String(160))
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    cancelled_by_customer: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    retention_disclosed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    buffer_minutes: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    advance_rule: Mapped[str | None] = mapped_column(String(16))
    advance_refund_hours: Mapped[int | None] = mapped_column(Integer)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_text_version: Mapped[str | None] = mapped_column(String(16))
    refund_note: Mapped[str | None] = mapped_column(String(300))
    balance_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    custom_field_responses: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount_to_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "payment_status"), nullable=False
    )
    booking_status: Mapped[BookingStatus] = mapped_column(
        enum_type(BookingStatus, "booking_status"), nullable=False
    )
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    razorpay_order_id: Mapped[str | None] = mapped_column(String(255))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(255))
    public_token_hash: Mapped[str | None] = mapped_column(String(64))
    # Store only a digest of the future bearer link, never its raw token.
    management_token_hash: Mapped[str | None] = mapped_column(String(64))
    whatsapp_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    advance_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="PAY_AT_VENUE", server_default="PAY_AT_VENUE"
    )
    refund_due: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    payment_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payment_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payment_txn_ref: Mapped[str | None] = mapped_column(String(120))
    payment_upi_id: Mapped[str | None] = mapped_column(String(255))
    payment_payee_name: Mapped[str | None] = mapped_column(String(120))
    refund_resolution: Mapped[str | None] = mapped_column(String(16))
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    payment_review_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    @property
    def balance_due(self) -> Decimal:
        return max(self.total_amount - self.amount_paid, Decimal("0"))


class BookingManagementLink(Base):
    """Additional opaque links preserve every earlier customer management URL."""

    __tablename__ = "booking_management_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["booking_id", "merchant_id"],
            ["bookings.id", "bookings.merchant_id"],
            name="fk_management_link_booking_tenant",
            ondelete="CASCADE",
        ),
    )
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    merchant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class RedirectWindow(Base):
    __tablename__ = "whatsapp_redirect_windows"

    sender_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
