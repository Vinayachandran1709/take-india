"""Customer policy controls, bound subscription pricing and active schedules."""

from alembic import op

revision = "10ac00000006"
down_revision = "10ac00000005"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE merchants
        ADD COLUMN customer_cancellations_allowed boolean NOT NULL DEFAULT true,
        ADD COLUMN show_staff_to_customers boolean NOT NULL DEFAULT true,
        ADD COLUMN subscription_plan_id varchar(80),
        ADD COLUMN subscription_amount_paise integer CHECK (subscription_amount_paise > 0),
        ADD COLUMN subscription_legacy_eligible boolean NOT NULL DEFAULT false""")
    # Only pre-existing, server-bound subscriptions may use the separately reviewed legacy plan.
    op.execute("""UPDATE merchants SET subscription_legacy_eligible = true
        WHERE razorpay_subscription_id IS NOT NULL""")
    op.drop_index("uq_batch_schedule_identity", table_name="batch_schedules")
    op.execute("""CREATE UNIQUE INDEX uq_batch_schedule_identity ON batch_schedules
        (service_id, day_of_week, start_time) WHERE one_off_date IS NULL AND is_active""")


def downgrade():
    # Never delete history to recreate the older stricter index or erase a chosen policy.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM batch_schedules WHERE one_off_date IS NULL
            GROUP BY service_id, day_of_week, start_time HAVING count(*) > 1)
        OR EXISTS (SELECT FROM merchants WHERE NOT customer_cancellations_allowed
            OR NOT show_staff_to_customers OR subscription_plan_id IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve policy and schedule history; use a forward fix.';
        END IF;
    END $$""")
    op.drop_index("uq_batch_schedule_identity", table_name="batch_schedules")
    op.execute("""CREATE UNIQUE INDEX uq_batch_schedule_identity ON batch_schedules
        (service_id, day_of_week, start_time) WHERE one_off_date IS NULL""")
    for name in (
        "subscription_legacy_eligible",
        "subscription_amount_paise",
        "subscription_plan_id",
        "show_staff_to_customers",
        "customer_cancellations_allowed",
    ):
        op.drop_column("merchants", name)
