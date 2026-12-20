"""Optional shared trial seats on a paid class."""

from alembic import op

revision = "10ac00000005"
down_revision = "10ac00000004"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE services ADD COLUMN demo_seats_per_session integer
        CHECK (demo_seats_per_session BETWEEN 1 AND 20)""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM services WHERE demo_seats_per_session IS NOT NULL) THEN
            RAISE EXCEPTION 'Preserve shared trial seat settings. Use a forward fix.';
        END IF;
    END $$""")
    op.drop_column("services", "demo_seats_per_session")
