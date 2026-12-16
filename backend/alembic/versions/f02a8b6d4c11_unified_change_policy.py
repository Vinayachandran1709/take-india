"""Merchant change policy, refund review and hash-only additional manage links.

Revision ID: f02a8b6d4c11
Revises: c82a6d91e5f0
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f02a8b6d4c11"
down_revision = "c82a6d91e5f0"
branch_labels = None
depends_on = None


def upgrade():
    # No initial default: conflicting/disabled legacy policies remain NULL.
    op.add_column("merchants", sa.Column("change_cutoff_hours", sa.Integer(), nullable=True))
    op.create_check_constraint("merchant_change_cutoff_nonnegative", "merchants",
                               "change_cutoff_hours IS NULL OR change_cutoff_hours >= 0")
    op.execute("""
        UPDATE merchants AS m SET change_cutoff_hours = p.cutoff
        FROM (
          SELECT merchant_id, min(cancel_cutoff_hours) AS cutoff
          FROM services
          GROUP BY merchant_id
          HAVING bool_and(allow_cancellations AND reschedule_cutoff_hours IS NOT NULL
                         AND reschedule_cutoff_hours = cancel_cutoff_hours)
             AND min(cancel_cutoff_hours) = max(cancel_cutoff_hours)
        ) AS p WHERE m.id = p.merchant_id
    """)
    op.execute("""
        UPDATE merchants AS m SET change_cutoff_hours = 24
        WHERE NOT EXISTS (SELECT 1 FROM services s WHERE s.merchant_id = m.id)
    """)
    op.alter_column("merchants", "change_cutoff_hours", server_default="24")
    op.add_column("bookings", sa.Column("refund_due", sa.Boolean(), nullable=False,
                                        server_default=sa.false()))
    op.add_column("bookings", sa.Column("advance_status", sa.String(16), nullable=False,
                                        server_default="PAY_AT_VENUE"))
    op.create_check_constraint("booking_advance_status", "bookings",
        "advance_status IN ('PAY_AT_VENUE','AWAITING','CLAIMED','RECEIVED','NOT_RECEIVED')")
    op.execute("""
        UPDATE bookings SET advance_status = 'RECEIVED'
        WHERE amount_to_pay > 0 AND amount_paid > 0
          AND payment_status IN ('ADVANCE_PAID', 'FULLY_PAID')
    """)
    op.create_table("booking_management_links",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("merchant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["booking_id", "merchant_id"],
            ["bookings.id", "bookings.merchant_id"],
            name="fk_management_link_booking_tenant", ondelete="CASCADE"),
    )


def downgrade():
    # Never destroy issued customer links or outstanding financial-review state.
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM booking_management_links)
             OR EXISTS (SELECT 1 FROM bookings WHERE refund_due
                        OR advance_status IN ('AWAITING', 'CLAIMED', 'NOT_RECEIVED')) THEN
            RAISE EXCEPTION 'Downgrade refused: management links or advance review state exist';
          END IF;
        END $$;
    """)
    op.drop_table("booking_management_links")
    op.drop_constraint(op.f("ck_bookings_booking_advance_status"), "bookings", type_="check")
    op.drop_column("bookings", "advance_status")
    op.drop_column("bookings", "refund_due")
    op.drop_constraint(op.f("ck_merchants_merchant_change_cutoff_nonnegative"),
                       "merchants", type_="check")
    op.drop_column("merchants", "change_cutoff_hours")
