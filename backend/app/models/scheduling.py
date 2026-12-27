"""One-off exceptions; confirmed changes preserve weekly templates and prior bookings."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ScheduleException(Base):
    __tablename__ = "schedule_exceptions"
    __table_args__ = (
        ForeignKeyConstraint(["batch_schedule_id", "merchant_id"],
                             ["batch_schedules.id", "batch_schedules.merchant_id"],
                             name="fk_exception_batch_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["service_id", "merchant_id"], ["services.id", "services.merchant_id"],
                             name="fk_exception_service_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["staff_member_id", "merchant_id"],
                             ["staff_members.id", "staff_members.merchant_id"],
                             name="fk_exception_staff_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["new_staff_member_id", "merchant_id"],
                             ["staff_members.id", "staff_members.merchant_id"],
                             name="fk_exception_new_staff_tenant", ondelete="RESTRICT"),
        UniqueConstraint("merchant_id", "request_id", name="uq_exception_request"),
        UniqueConstraint("merchant_id", "last_request_id", name="uq_exception_last_request"),
        CheckConstraint("kind IN ('CANCEL_SESSION','CHANGE_SESSION','EXTRA_SESSION',"
                        "'BLOCK_DAY','STAFF_OFF','BLOCK_HOURS')", name="exception_kind"),
        CheckConstraint("max_capacity IS NULL OR max_capacity > 0", name="exception_capacity"),
        Index("ix_exception_merchant_date_active", "merchant_id", "booking_date", "is_active"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False)
    service_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    batch_schedule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    staff_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    new_staff_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    replace_teacher: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    booking_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    max_capacity: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(300))
    resources: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    intervals: Mapped[list[list[int]]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    last_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    last_request_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                               server_default=text("CURRENT_TIMESTAMP"))
