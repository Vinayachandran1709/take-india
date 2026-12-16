"""Direct merchant UPI settings and per-booking instruction/claim metadata.

Revision ID: 03c7d9e21a60
Revises: f02a8b6d4c11
"""

import sqlalchemy as sa
from alembic import op

revision = "03c7d9e21a60"
down_revision = "f02a8b6d4c11"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("merchants", sa.Column("upi_id", sa.String(255)))
    op.add_column("merchants", sa.Column("upi_payee_name", sa.String(120)))
    op.add_column("bookings", sa.Column("payment_claimed_at", sa.DateTime(timezone=True)))
    op.add_column("bookings", sa.Column("payment_received_at", sa.DateTime(timezone=True)))
    op.add_column("bookings", sa.Column("payment_txn_ref", sa.String(120)))
    op.add_column("bookings", sa.Column("payment_upi_id", sa.String(255)))
    op.add_column("bookings", sa.Column("payment_payee_name", sa.String(120)))
    op.add_column("bookings", sa.Column("refund_resolution", sa.String(16)))


def downgrade():
    op.execute("""
      DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM bookings WHERE payment_claimed_at IS NOT NULL
                   OR payment_received_at IS NOT NULL OR payment_upi_id IS NOT NULL
                   OR refund_resolution IS NOT NULL) THEN
          RAISE EXCEPTION 'Downgrade refused: UPI instructions or payment review history exist';
        END IF;
      END $$;
    """)
    for column in ("refund_resolution", "payment_payee_name", "payment_upi_id", "payment_txn_ref",
                   "payment_received_at", "payment_claimed_at"):
        op.drop_column("bookings", column)
    op.drop_column("merchants", "upi_payee_name")
    op.drop_column("merchants", "upi_id")
