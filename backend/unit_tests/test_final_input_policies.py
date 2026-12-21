"""New request validation and compatibility contracts; no database/provider."""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from types import SimpleNamespace as Row
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.enums import BookingStatus, CustomFieldType
from app.schemas.api import ServiceCreate, ServiceUpdate, ServiceValues
from app.services.billing_service import bound_subscription_price, validate_plan
from app.services.change_policy import customer_permissions
from app.services.custom_fields import validate_custom_field_responses


@pytest.mark.parametrize("amount", ["299.68", "0.01", "100.50"])
def test_new_prices_reject_fractions_without_rounding_legacy(amount):
    values = dict(
        title="Cut", category="Hair", booking_mode="APPOINTMENT", duration_minutes=30, price=amount
    )
    assert ServiceValues(**values).price == Decimal(amount)
    with pytest.raises(ValidationError):
        ServiceCreate(**values)
    with pytest.raises(ValidationError):
        ServiceUpdate(price=amount)
    assert ServiceUpdate(title="New title").model_fields_set == {"title"}


def test_new_option_price_must_be_whole_but_legacy_options_still_parse():
    options = {"variants": [{"id": str(uuid4()), "label": "Legacy", "price": "299.68"}]}
    values = dict(
        title="Cut",
        category="Hair",
        booking_mode="APPOINTMENT",
        duration_minutes=30,
        price="400",
        appointment_options=options,
    )
    assert ServiceValues(**values).appointment_options.variants[0].price == Decimal("299.68")
    with pytest.raises(ValidationError):
        ServiceUpdate(appointment_options=options)


@pytest.mark.parametrize(
    "label",
    [
        "Anything we should know?",
        "Note: Anything we should know",
        " anything we should know? ",
        "Note:Anything we should know?",
        "Note:  Anything we should know?",
    ],
)
def test_legacy_generic_note_is_optional_without_weakening_real_required_questions(label):
    generic = Row(field_label=label, field_type=CustomFieldType.TEXT, is_required=True)
    assert validate_custom_field_responses([generic], {}) == {}
    assert validate_custom_field_responses([generic], {label: "Old answer"}) == {
        label: "Old answer"
    }
    genuine = Row(field_label="Which treatment?", field_type=CustomFieldType.TEXT, is_required=True)
    from app.core.exceptions import AppError

    with pytest.raises(AppError):
        validate_custom_field_responses([generic, genuine], {})


@pytest.mark.parametrize("hour,allowed", [(7, True), (8, False), (9, False)])
def test_no_customer_cancellation_keeps_strict_reschedule_boundary(hour, allowed):
    booking = Row(
        booking_date=date(2030, 1, 2), start_time=time(8), booking_status=BookingStatus.CONFIRMED
    )
    merchant = Row(timezone="UTC", change_cutoff_hours=24, customer_cancellations_allowed=False)
    assert customer_permissions(
        booking, Row(), merchant, datetime(2030, 1, 1, hour, tzinfo=UTC)
    ) == (False, allowed)


def test_legacy_plan_binding_does_not_trust_current_plan_or_unknown_subscription():
    settings = Row(
        razorpay_plan_id="plan_new",
        razorpay_legacy_plan_id="plan_old",
        billing_plan_amount_paise=199900,
    )
    legacy = Row(
        subscription_plan_id=None, subscription_amount_paise=None, subscription_legacy_eligible=True
    )
    assert bound_subscription_price(legacy, settings) == ("plan_old", 149900)
    assert bound_subscription_price(Row(), settings) == (None, None)
    assert bound_subscription_price(
        Row(subscription_plan_id="plan_old", subscription_amount_paise=149900), settings
    ) == ("plan_old", 149900)
    settings.razorpay_legacy_plan_id = None
    assert bound_subscription_price(legacy, settings) == (None, None)
    plan = {
        "id": "plan_new",
        "period": "monthly",
        "interval": 1,
        "item": {"amount": 149900, "currency": "INR"},
    }
    assert not validate_plan(plan, settings)
    plan["item"]["amount"] = 199900
    assert validate_plan(plan, settings)


@pytest.mark.parametrize(
    "event", ["subscription.charged", "subscription.pending", "subscription.cancelled"]
)
async def test_grandfathered_webhooks_after_new_plan_rollout(monkeypatch, event):
    import json

    from app.api.v1 import billing_webhooks
    from unit_tests.test_subscription_billing import WebhookDatabase, merchant, webhook_data

    owner = merchant(
        razorpay_subscription_id="sub_example",
        subscription_plan_id=None,
        subscription_amount_paise=None,
        subscription_legacy_eligible=True,
    )
    settings = Row(
        razorpay_plan_id="plan_new",
        razorpay_legacy_plan_id="plan_old",
        billing_plan_amount_paise=199900,
    )
    monkeypatch.setattr(billing_webhooks, "get_settings", lambda: settings)
    db = WebhookDatabase(owner)
    data = webhook_data(event, plan_id="plan_old", amount=149900)
    assert (
        await billing_webhooks.process_verified_event(
            db, "evt_old", json.dumps(data).encode(), data
        )
        == "applied"
    )
    assert (owner.subscription_plan_id, owner.subscription_amount_paise) == ("plan_old", 149900)
    data = webhook_data("subscription.charged", plan_id="plan_old", amount=199900)
    assert (
        await billing_webhooks.process_verified_event(db, "evt_wrong_amount", b"synthetic", data)
        == "ignored"
    )
    assert db.record.error_code == "amount_mismatch"
    data = webhook_data(event, plan_id="plan_unknown", amount=149900)
    assert (
        await billing_webhooks.process_verified_event(db, "evt_wrong_plan", b"synthetic", data)
        == "ignored"
    )
    assert db.record.error_code == "plan_mismatch"


def test_schedule_index_migration_preserves_rows_and_guards_unsafe_downgrade(monkeypatch):
    import importlib.util
    from io import StringIO
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = Path(__file__).parents[1] / "alembic/versions/10ac00000006_final_booking_policies.py"
    spec = importlib.util.spec_from_file_location("final_policy_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.down_revision == "10ac00000005"

    def render(fn):
        out = StringIO()
        context = MigrationContext.configure(
            dialect_name="postgresql", opts={"as_sql": True, "output_buffer": out}
        )
        monkeypatch.setattr(migration, "op", Operations(context))
        fn()
        return out.getvalue()

    up, down = render(migration.upgrade), render(migration.downgrade)
    assert "WHERE one_off_date IS NULL AND is_active" in up
    assert "WHERE razorpay_subscription_id IS NOT NULL" in up
    assert "HAVING count(*) > 1" in down and "RAISE EXCEPTION" in down
    assert "DELETE FROM" not in up + down and "DROP TABLE" not in up + down
