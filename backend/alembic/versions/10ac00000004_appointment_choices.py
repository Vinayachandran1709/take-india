"""Persist appointment options and preserve the details selected at booking."""

from alembic import op

revision = "10ac00000004"
down_revision = "10ac00000003"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE services ADD COLUMN appointment_options jsonb")
    op.execute("ALTER TABLE bookings ADD COLUMN appointment_items jsonb")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM services WHERE appointment_options IS NOT NULL)
        OR EXISTS (SELECT FROM bookings WHERE appointment_items IS NOT NULL) THEN
            RAISE EXCEPTION 'Preserve appointment selections. Use a forward fix.';
        END IF;
    END $$""")
    op.drop_column("bookings", "appointment_items")
    op.drop_column("services", "appointment_options")
