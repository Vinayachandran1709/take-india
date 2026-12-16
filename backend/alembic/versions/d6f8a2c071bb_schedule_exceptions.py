"""Confirmed one-off exceptions, class teacher and dated extra sessions.

Revision ID: d6f8a2c071bb
Revises: 7a41f0d62b33
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "d6f8a2c071bb"
down_revision = "7a41f0d62b33"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("batch_schedules", sa.Column("one_off_date", sa.Date()))
    op.add_column("batch_schedules", sa.Column("staff_member_id", pg.UUID(as_uuid=True)))
    op.create_foreign_key("fk_batch_staff_tenant", "batch_schedules", "staff_members",
                          ["staff_member_id", "merchant_id"], ["id", "merchant_id"],
                          ondelete="RESTRICT")
    op.drop_constraint("uq_batch_schedule_identity", "batch_schedules", type_="unique")
    op.create_index("uq_batch_schedule_identity", "batch_schedules",
                    ["service_id", "day_of_week", "start_time"], unique=True,
                    postgresql_where=sa.text("one_off_date IS NULL"))
    op.create_index("uq_batch_one_off_identity", "batch_schedules",
                    ["service_id", "one_off_date", "start_time"], unique=True,
                    postgresql_where=sa.text("one_off_date IS NOT NULL AND is_active"))
    op.create_table("schedule_exceptions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("merchant_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("service_id", pg.UUID(as_uuid=True)),
        sa.Column("batch_schedule_id", pg.UUID(as_uuid=True)),
        sa.Column("staff_member_id", pg.UUID(as_uuid=True)),
        sa.Column("new_staff_member_id", pg.UUID(as_uuid=True)),
        sa.Column("replace_teacher", sa.Boolean(), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("booking_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time()), sa.Column("end_time", sa.Time()),
        sa.Column("max_capacity", sa.Integer()), sa.Column("reason", sa.String(300)),
        sa.Column("resources", pg.JSONB(), nullable=False),
        sa.Column("intervals", pg.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("request_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("last_request_id", pg.UUID(as_uuid=True)),
        sa.Column("last_request_hash", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["batch_schedule_id", "merchant_id"],
            ["batch_schedules.id", "batch_schedules.merchant_id"],
            name="fk_exception_batch_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["service_id", "merchant_id"], ["services.id", "services.merchant_id"],
            name="fk_exception_service_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_member_id", "merchant_id"],
            ["staff_members.id", "staff_members.merchant_id"],
            name="fk_exception_staff_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["new_staff_member_id", "merchant_id"],
            ["staff_members.id", "staff_members.merchant_id"],
            name="fk_exception_new_staff_tenant", ondelete="RESTRICT"),
        sa.UniqueConstraint("merchant_id", "request_id", name="uq_exception_request"),
        sa.UniqueConstraint("merchant_id", "last_request_id", name="uq_exception_last_request"),
        sa.CheckConstraint("kind IN ('CANCEL_SESSION','CHANGE_SESSION','EXTRA_SESSION',"
            "'BLOCK_DAY','STAFF_OFF')", name="exception_kind"),
        sa.CheckConstraint("max_capacity IS NULL OR max_capacity > 0", name="exception_capacity"),
    )
    op.create_index("ix_exception_merchant_date_active", "schedule_exceptions",
                    ["merchant_id", "booking_date", "is_active"])


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM schedule_exceptions)
         OR EXISTS (SELECT 1 FROM batch_schedules WHERE one_off_date IS NOT NULL
                    OR staff_member_id IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: one-off schedule or teacher history exists';
      END IF;
    END $$;""")
    op.drop_index("ix_exception_merchant_date_active", table_name="schedule_exceptions")
    op.drop_table("schedule_exceptions")
    op.drop_index("uq_batch_one_off_identity", table_name="batch_schedules")
    op.drop_index("uq_batch_schedule_identity", table_name="batch_schedules")
    op.create_unique_constraint("uq_batch_schedule_identity", "batch_schedules",
                                ["service_id", "day_of_week", "start_time"])
    op.drop_constraint("fk_batch_staff_tenant", "batch_schedules", type_="foreignkey")
    op.drop_column("batch_schedules", "staff_member_id")
    op.drop_column("batch_schedules", "one_off_date")
