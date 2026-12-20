"""Pilot payment review, booking history and deferred trial start."""
from alembic import op

revision = "10ac00000001"
down_revision = "9e72b1a430c6"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'PAYMENT_UNDER_REVIEW'")
    op.execute("""ALTER TABLE merchants ALTER COLUMN trial_ends_at DROP NOT NULL,
        ADD trial_started_at timestamptz, ADD retain_advance boolean NOT NULL DEFAULT false""")
    op.execute("""ALTER TABLE bookings ADD service_title varchar(160),
        ADD service_category varchar(160), ADD duration_minutes integer,
        ADD balance_received_at timestamptz, ADD cancelled_by_customer boolean DEFAULT false NOT NULL,
        ADD retention_disclosed boolean DEFAULT false NOT NULL, ADD refund_note varchar(300)""")
    op.execute("""UPDATE bookings b SET service_title=s.title, service_category=s.category,
        duration_minutes=COALESCE(s.duration_minutes, EXTRACT(epoch FROM (b.end_time-b.start_time))::int / 60)
        FROM services s WHERE s.id=b.service_id AND s.merchant_id=b.merchant_id""")


def downgrade():
    # Refuse to discard post-upgrade state that cannot be represented by the previous API.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM merchants WHERE trial_ends_at IS NULL OR trial_started_at IS NOT NULL
                    OR retain_advance)
        OR EXISTS (SELECT FROM bookings b JOIN services s ON s.id=b.service_id AND s.merchant_id=b.merchant_id
            WHERE b.booking_status::text='PAYMENT_UNDER_REVIEW' OR b.balance_received_at IS NOT NULL
            OR b.refund_note IS NOT NULL OR b.refund_resolution='retained'
            OR b.cancelled_by_customer OR b.retention_disclosed
            OR b.service_title IS DISTINCT FROM s.title OR b.service_category IS DISTINCT FROM s.category
            OR b.duration_minutes IS DISTINCT FROM COALESCE(s.duration_minutes,
                EXTRACT(epoch FROM (b.end_time-b.start_time))::int / 60))
        THEN RAISE EXCEPTION 'Preserve pilot records. Use a forward fix.'; END IF;
        END $$""")
    op.execute("DROP INDEX uq_booking_demo_customer")
    op.execute("ALTER TABLE bookings DROP CONSTRAINT ck_bookings_pending_requires_expiry")
    op.execute("ALTER TYPE booking_status RENAME TO pilot_booking_status")
    op.execute("""CREATE TYPE booking_status AS ENUM
        ('PENDING_PAYMENT','CONFIRMED','COMPLETED','CANCELLED','NO_SHOW','EXPIRED')""")
    op.execute("""ALTER TABLE bookings ALTER COLUMN booking_status TYPE booking_status
        USING booking_status::text::booking_status""")
    op.execute("DROP TYPE pilot_booking_status")
    op.execute("""ALTER TABLE bookings ADD CONSTRAINT ck_bookings_pending_requires_expiry
        CHECK (booking_status <> 'PENDING_PAYMENT' OR hold_expires_at IS NOT NULL)""")
    op.execute("""CREATE UNIQUE INDEX uq_booking_demo_customer ON bookings (merchant_id,customer_id)
        WHERE is_demo AND booking_status <> 'CANCELLED'""")
    op.execute("""ALTER TABLE merchants ALTER COLUMN trial_ends_at SET NOT NULL,
        DROP COLUMN trial_started_at, DROP COLUMN retain_advance""")
    op.execute("""ALTER TABLE bookings DROP COLUMN service_title, DROP COLUMN service_category,
        DROP COLUMN duration_minutes, DROP COLUMN balance_received_at, DROP COLUMN cancelled_by_customer,
        DROP COLUMN retention_disclosed, DROP COLUMN refund_note""")
