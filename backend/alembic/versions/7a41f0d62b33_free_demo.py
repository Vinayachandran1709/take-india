"""Free demo service and immutable booking tag, one per tenant/customer.

Revision ID: 7a41f0d62b33
Revises: 03c7d9e21a60
"""

import sqlalchemy as sa
from alembic import op

revision = "7a41f0d62b33"
down_revision = "03c7d9e21a60"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("services", sa.Column("is_free_demo", sa.Boolean(), nullable=False,
                                      server_default=sa.false()))
    op.add_column("bookings", sa.Column("is_demo", sa.Boolean(), nullable=False,
                                      server_default=sa.false()))
    op.create_check_constraint("service_demo_free", "services",
                               "NOT is_free_demo OR (price = 0 AND advance_token_amount = 0)")
    op.create_check_constraint("booking_demo_free", "bookings",
                               "NOT is_demo OR (total_amount = 0 AND amount_to_pay = 0)")
    op.create_index("uq_booking_demo_customer", "bookings", ["merchant_id", "customer_id"],
                    unique=True, postgresql_where=sa.text("is_demo AND booking_status <> 'CANCELLED'"))


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM bookings WHERE is_demo) THEN
        RAISE EXCEPTION 'Downgrade refused: demo booking eligibility history exists';
      END IF;
    END $$;""")
    op.drop_index("uq_booking_demo_customer", table_name="bookings")
    op.drop_constraint("booking_demo_free", "bookings", type_="check")
    op.drop_constraint("service_demo_free", "services", type_="check")
    op.drop_column("bookings", "is_demo")
    op.drop_column("services", "is_free_demo")
