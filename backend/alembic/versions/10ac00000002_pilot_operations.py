"""Pilot operations. Null preference pins legacy assignments."""

from alembic import op

revision = "10ac00000002"
down_revision = "10ac00000001"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE merchants ADD area varchar(120), ADD owner_alert_phone varchar(24),
        ADD maps_url varchar(2048), ADD owner_staff_id uuid""")
    op.execute("""ALTER TABLE bookings ADD customer_display_name varchar(160),
        ADD customer_note varchar(500), ADD staff_requested boolean,
        ADD attendance_marked_at timestamptz""")
    op.execute("""UPDATE bookings b SET customer_display_name=c.full_name FROM customers c
        WHERE c.id=b.customer_id AND c.merchant_id=b.merchant_id""")
    op.execute("""CREATE TABLE whatsapp_redirect_windows
        (sender_hash varchar(64) PRIMARY KEY, reserved_at timestamptz NOT NULL)""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM whatsapp_redirect_windows)
        OR EXISTS (SELECT FROM merchants WHERE area IS NOT NULL OR owner_alert_phone IS NOT NULL
                    OR maps_url IS NOT NULL OR owner_staff_id IS NOT NULL)
        OR EXISTS (SELECT FROM bookings b JOIN customers c ON c.id=b.customer_id
                   AND c.merchant_id=b.merchant_id WHERE b.customer_note IS NOT NULL
                   OR b.attendance_marked_at IS NOT NULL OR b.staff_requested IS NOT NULL
                   OR b.customer_display_name IS DISTINCT FROM c.full_name)
        THEN RAISE EXCEPTION 'Preserve pilot operations. Use a forward fix.'; END IF;
        END $$""")
    op.execute("DROP TABLE whatsapp_redirect_windows")
    op.execute("""ALTER TABLE bookings DROP COLUMN customer_display_name,
        DROP COLUMN customer_note, DROP COLUMN staff_requested, DROP COLUMN attendance_marked_at""")
    op.execute("""ALTER TABLE merchants DROP COLUMN area, DROP COLUMN owner_alert_phone,
        DROP COLUMN maps_url, DROP COLUMN owner_staff_id""")
