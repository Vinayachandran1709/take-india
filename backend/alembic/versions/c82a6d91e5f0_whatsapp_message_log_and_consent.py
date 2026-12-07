"""Add WhatsApp consent, delivery log and webhook deduplication.

Revision ID: c82a6d91e5f0
Revises: a81d7e4c902b
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c82a6d91e5f0"
down_revision = "a81d7e4c902b"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("bookings", sa.Column("whatsapp_consent_at", sa.DateTime(timezone=True)))
    op.create_table(
        "message_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("merchant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True)),
        sa.Column("recipient", sa.String(20), nullable=False),
        sa.Column("template_name", sa.String(100), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider_message_id", sa.String(255)),
        sa.Column("error_code", sa.String(32)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["booking_id", "merchant_id"], ["bookings.id", "bookings.merchant_id"], name="fk_message_log_booking_tenant", ondelete="CASCADE"),
        sa.CheckConstraint("status IN ('queued', 'sent', 'failed', 'delivered', 'read')", name="ck_message_log_message_log_status"),
        sa.CheckConstraint("attempts BETWEEN 0 AND 3", name="ck_message_log_message_log_attempts"),
        sa.UniqueConstraint("provider_message_id", name="uq_message_log_provider_message_id"),
    )
    op.create_index("ix_message_log_merchant_id", "message_log", ["merchant_id"])
    op.create_table(
        "whatsapp_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_key", sa.String(64), nullable=False, unique=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "meta_inbound_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider_message_id", sa.String(255), nullable=False, unique=True),
        sa.Column("message_type", sa.String(32), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("meta_inbound_messages")
    op.drop_table("whatsapp_webhook_events")
    op.drop_index("ix_message_log_merchant_id", table_name="message_log")
    op.drop_table("message_log")
    op.drop_column("bookings", "whatsapp_consent_at")
