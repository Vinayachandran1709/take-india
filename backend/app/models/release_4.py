"""Instagram comment to DM, and customer messages from the owner's own WhatsApp number."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.stage_2 import Record, tenant_link


class InstagramConnection(Record, Base):
    """The owner's Instagram account. Without a working token the owner connects again."""

    __tablename__ = "instagram_connections"
    __table_args__ = (
        UniqueConstraint("merchant_id"), UniqueConstraint("account_id"),
        CheckConstraint("status IN ('CONNECTED','RECONNECT')", name="status"),
        CheckConstraint("(status = 'CONNECTED') = (token_encrypted IS NOT NULL)", name="token"),
    )

    account_id: Mapped[str] = mapped_column(String(40))
    app_user_id: Mapped[str | None] = mapped_column(String(40))
    username: Mapped[str | None] = mapped_column(String(60))
    token_encrypted: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'CONNECTED'"))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InstagramLogin(Base):
    """One started login. It works once, for one business and for a short time."""

    __tablename__ = "instagram_logins"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InstagramAutoDm(Record, Base):
    __tablename__ = "instagram_auto_dms"
    __table_args__ = (
        tenant_link("service_id", "services", "fk_instagram_auto_dms_service_tenant"),
        CheckConstraint(
            "jsonb_typeof(words) = 'array' AND jsonb_array_length(words) <= 5 "
            "AND any_comment = (jsonb_array_length(words) = 0)", name="words",
        ),
        Index("ix_instagram_auto_dms_merchant_id", "merchant_id"),
    )

    # Empty means all posts and Reels.
    media_id: Mapped[str | None] = mapped_column(String(40))
    media_url: Mapped[str | None] = mapped_column(String(300))
    words: Mapped[list[str]] = mapped_column(JSONB)
    any_comment: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    service_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    dm_text: Mapped[str] = mapped_column(String(900))
    reply_text: Mapped[str | None] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    # Comments written before this time get no answer.
    active_since: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class InstagramComment(Record, Base):
    """What happened to one comment. Never its text and never who wrote it."""

    __tablename__ = "instagram_comments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED','SENDING','SENT','UNKNOWN','FAILED','SKIPPED')", name="status",
        ),
        CheckConstraint(
            "reply_status IN ('QUEUED','SENDING','SENT','UNKNOWN','FAILED')", name="reply_status",
        ),
        CheckConstraint("reply_status IS NULL OR status = 'SENT'", name="reply"),
        Index("ix_instagram_comments_merchant_created", "merchant_id", "created_at"),
        Index("ix_instagram_comments_due", "next_attempt_at",
              postgresql_where=text("next_attempt_at IS NOT NULL")),
    )

    comment_id: Mapped[str] = mapped_column(String(80), unique=True)
    auto_dm_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instagram_auto_dms.id", ondelete="SET NULL")
    )
    person_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(8))
    reply_status: Mapped[str | None] = mapped_column(String(8))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(40))
    commented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WhatsAppConnection(Record, Base):
    """The owner's own WhatsApp Business number."""

    __tablename__ = "whatsapp_connections"
    __table_args__ = (
        UniqueConstraint("merchant_id"), UniqueConstraint("phone_number_id"),
        CheckConstraint("status IN ('SETUP','READY','RECONNECT')", name="status"),
        CheckConstraint("test_status IN ('SENDING','SENT','FAILED')", name="test_status"),
        CheckConstraint("(status = 'RECONNECT') = (token_encrypted IS NULL)", name="token"),
        Index("ix_whatsapp_connections_account_id", "account_id"),
    )

    account_id: Mapped[str] = mapped_column(String(40))
    phone_number_id: Mapped[str] = mapped_column(String(40))
    display_phone: Mapped[str | None] = mapped_column(String(32))
    token_encrypted: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'SETUP'"))
    subscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When Meta accepted the two sync requests of this login.
    contacts_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    history_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Template name to the state that Meta reported.
    templates: Mapped[dict[str, str]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    test_status: Mapped[str | None] = mapped_column(String(8))
    test_message_id: Mapped[str | None] = mapped_column(String(255))
    needs_payment: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    problem: Mapped[str | None] = mapped_column(String(40))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomerMessage(Record, Base):
    """One automatic message about one booking or plan. No name, phone or text."""

    __tablename__ = "customer_messages"
    __table_args__ = (
        tenant_link("customer_id", "customers", "fk_customer_messages_customer_tenant",
                    ondelete="CASCADE"),
        tenant_link("booking_id", "bookings", "fk_customer_messages_booking_tenant",
                    ondelete="CASCADE"),
        tenant_link("client_plan_id", "client_plans", "fk_customer_messages_plan_tenant",
                    ondelete="CASCADE"),
        CheckConstraint(
            "kind IN ('CONFIRMED','RECEIVED','NOT_CONFIRMED','MOVED','CANCELLED')", name="kind",
        ),
        CheckConstraint(
            "status IN ('QUEUED','SENDING','SENT','DELIVERED','READ','FAILED','UNKNOWN',"
            "'SKIPPED')", name="status",
        ),
        CheckConstraint("(booking_id IS NULL) <> (client_plan_id IS NULL)", name="subject"),
        Index("ix_customer_messages_booking", "booking_id", "created_at",
              postgresql_where=text("booking_id IS NOT NULL")),
        Index("ix_customer_messages_plan", "client_plan_id", "created_at",
              postgresql_where=text("client_plan_id IS NOT NULL")),
        Index("ix_customer_messages_due", "next_attempt_at",
              postgresql_where=text("next_attempt_at IS NOT NULL")),
        Index("ix_customer_messages_merchant_id", "merchant_id"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    client_plan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    unique_key: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    # How many visits this one message is about, for a series or an ended plan.
    visits: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'QUEUED'"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_message_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    error_code: Mapped[str | None] = mapped_column(String(40))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
