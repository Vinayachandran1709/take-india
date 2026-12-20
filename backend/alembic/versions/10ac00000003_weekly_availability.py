"""Store optional split hours and individual weekly schedules."""

from alembic import op

revision = "10ac00000003"
down_revision = "10ac00000002"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE operating_hours ADD COLUMN additional_windows jsonb")
    op.execute("ALTER TABLE staff_members ADD COLUMN weekly_hours jsonb")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM operating_hours WHERE additional_windows IS NOT NULL)
        OR EXISTS (SELECT FROM staff_members WHERE weekly_hours IS NOT NULL) THEN
            RAISE EXCEPTION 'Preserve customized hours. Use a forward fix.';
        END IF;
    END $$""")
    op.drop_column("staff_members", "weekly_hours")
    op.drop_column("operating_hours", "additional_windows")
