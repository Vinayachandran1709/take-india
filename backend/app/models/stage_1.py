"""Records for the Stage 1 owner and storefront workflows."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class MerchantRecord:
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE")
    )


class CreatedRecord:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CustomerMessageTask(MerchantRecord, CreatedRecord, Base):
    __tablename__ = "customer_message_tasks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["booking_id", "merchant_id"], ["bookings.id", "bookings.merchant_id"],
            name="fk_customer_message_tasks_booking_tenant", ondelete="CASCADE",
        ),
        # SENT: the owner's own number sent it automatically, so no draft is needed.
        CheckConstraint(
            "status IN ('PENDING','OPENED','DISMISSED','SUPERSEDED','SENT')", name="status",
        ),
        Index(
            "uq_customer_message_tasks_pending", "booking_id", unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
        Index(
            "ix_customer_message_tasks_merchant_status_created",
            "merchant_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'PENDING'"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MediaAsset(MerchantRecord, CreatedRecord, Base):
    __tablename__ = "media_assets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["service_id", "merchant_id"], ["services.id", "services.merchant_id"],
            name="fk_media_assets_service_tenant", ondelete="CASCADE",
        ),
        CheckConstraint("purpose IN ('LOGO','COVER','SERVICE')", name="purpose"),
        CheckConstraint("(purpose = 'SERVICE') = (service_id IS NOT NULL)", name="service_purpose"),
        UniqueConstraint("object_key", name="uq_media_assets_object_key"),
        UniqueConstraint("thumb_key", name="uq_media_assets_thumb_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    purpose: Mapped[str] = mapped_column(String(8))
    object_key: Mapped[str] = mapped_column(String(200))
    thumb_key: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    thumb_url: Mapped[str] = mapped_column(String(500))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class MerchantFaq(MerchantRecord, Base):
    __tablename__ = "merchant_faqs"
    __table_args__ = (Index("ix_merchant_faqs_merchant_sort", "merchant_id", "sort_order"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question: Mapped[str] = mapped_column(String(120))
    answer: Mapped[str] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer)


class MerchantSlugAlias(MerchantRecord, CreatedRecord, Base):
    __tablename__ = "merchant_slug_aliases"

    slug: Mapped[str] = mapped_column(String(120), primary_key=True)


class ContactCheck(MerchantRecord, CreatedRecord, Base):
    __tablename__ = "contact_checks"
    __table_args__ = (
        CheckConstraint("channel IN ('EMAIL','PHONE')", name="channel"),
        UniqueConstraint("token_hash", name="uq_contact_checks_token_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel: Mapped[str] = mapped_column(String(8))
    target: Mapped[str] = mapped_column(String(320))
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
