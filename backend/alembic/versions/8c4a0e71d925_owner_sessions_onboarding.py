"""Hash-only sessions/reset and resumable owner setup; legacy profiles preserved.

Revision ID: 8c4a0e71d925
Revises: d6f8a2c071bb
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "8c4a0e71d925"
down_revision = "d6f8a2c071bb"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("merchants", sa.Column("auth_version", sa.Integer(), nullable=False,
                                        server_default=sa.text("0")))
    # Existing accounts keep working and are never forced back through signup.
    op.add_column("merchants", sa.Column("onboarding_status", sa.String(16), nullable=False,
                                        server_default="complete"))
    op.alter_column("merchants", "onboarding_status", server_default="profile")
    op.add_column("merchants", sa.Column("onboarding_first_service_id", pg.UUID(as_uuid=True)))
    op.add_column("merchants", sa.Column("onboarding_service_hash", sa.String(64)))
    op.add_column("merchants", sa.Column("business_vertical", sa.String(24)))
    op.add_column("merchants", sa.Column("city", sa.String(120)))
    op.create_foreign_key("fk_merchant_onboarding_service_tenant", "merchants", "services",
                          ["onboarding_first_service_id", "id"], ["id", "merchant_id"],
                          ondelete="RESTRICT")
    op.create_check_constraint("merchant_auth_version", "merchants", "auth_version >= 0")
    op.create_check_constraint("merchant_onboarding_status", "merchants",
                               "onboarding_status IN ('profile','service','policy','complete')")
    op.create_check_constraint("merchant_business_vertical", "merchants",
        "business_vertical IS NULL OR business_vertical IN ('SALON','BRIDAL_STUDIO','NAIL_STUDIO',"
        "'YOGA_DANCE','BEAUTY_CLINIC','HEALTH_WELLNESS')")
    op.create_table("auth_sessions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("merchant_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("refresh_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("previous_refresh_hash", sa.String(64)),
        sa.Column("previous_valid_until", sa.DateTime(timezone=True)),
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_auth_sessions_merchant_id", "auth_sessions", ["merchant_id"])
    op.create_index("ix_auth_sessions_previous_refresh_hash", "auth_sessions",
                    ["previous_refresh_hash"])
    op.create_table("password_resets",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("merchant_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_password_resets_merchant_id", "password_resets", ["merchant_id"])


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM auth_sessions) OR EXISTS (SELECT 1 FROM password_resets)
         OR EXISTS (SELECT 1 FROM merchants WHERE auth_version <> 0
                    OR onboarding_status <> 'complete' OR onboarding_first_service_id IS NOT NULL
                    OR onboarding_service_hash IS NOT NULL
                    OR business_vertical IS NOT NULL OR city IS NOT NULL) THEN
        RAISE EXCEPTION 'Downgrade refused: owner session or setup history exists';
      END IF;
    END $$;""")
    op.drop_index("ix_password_resets_merchant_id", table_name="password_resets")
    op.drop_table("password_resets")
    op.drop_index("ix_auth_sessions_previous_refresh_hash", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_merchant_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_constraint("fk_merchant_onboarding_service_tenant", "merchants", type_="foreignkey")
    for name in ("merchant_business_vertical", "merchant_onboarding_status", "merchant_auth_version"):
        op.drop_constraint(name, "merchants", type_="check")
    for name in ("city", "business_vertical", "onboarding_service_hash", "onboarding_first_service_id",
                 "onboarding_status", "auth_version"):
        op.drop_column("merchants", name)
