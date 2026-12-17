"""Prevent rapid cross-merchant reuse of one verified booking challenge.

Revision ID: 9e72b1a430c6
Revises: 8c4a0e71d925
"""

import sqlalchemy as sa
from alembic import op

revision = "9e72b1a430c6"
down_revision = "8c4a0e71d925"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("bookings", sa.Column("captcha_token_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_bookings_captcha_token_hash", "bookings", ["captcha_token_hash"])


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM bookings WHERE captcha_token_hash IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: booking verification history exists';
      END IF;
    END $$;""")
    op.drop_constraint("uq_bookings_captcha_token_hash", "bookings", type_="unique")
    op.drop_column("bookings", "captcha_token_hash")
