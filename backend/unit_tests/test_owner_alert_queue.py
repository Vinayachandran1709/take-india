"""Database-free owner payload, retry and operator gate checks."""

from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.jobs import owner_alerts as operator
from app.services import owner_alerts
from app.services.display import rupee_text, when_text
from app.services.whatsapp_service import SendResult

NOW = datetime(2030, 1, 7, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize("kind,length", [
    (owner_alerts.NEW, 4), (owner_alerts.CHECK, 4), (owner_alerts.CANCEL, 4),
    (owner_alerts.MOVE, 4), (owner_alerts.REMINDER, 3),
])
def test_owner_template_shape(kind, length):
    booking = SimpleNamespace(
        id=uuid4(), booking_reference="TI-20270109-ABCDE12345",
        total_amount=1500, amount_to_pay=500,
    )
    values = {"customer": "Name\nExample", "service": "Service", "when": "Sat, 9 Jan, 4:00 PM"}
    settings = Settings(_env_file=None)
    assert settings.owner_alert_template_set == "v1"
    _, legacy = owner_alerts.template_values(settings, booking, kind, values)
    assert legacy["parameters"][0] == "Name Example"
    assert legacy["button"] is None
    assert legacy["parameters"][-1].endswith("/dashboard/bookings/" + str(booking.id))
    _, button = owner_alerts.template_values(
        settings.model_copy(update={"owner_alert_template_set": "v2"}), booking, kind, values,
    )
    assert button["button"] == str(booking.id) and len(button["parameters"]) == length
    if kind in {owner_alerts.CANCEL, owner_alerts.MOVE}:
        assert button["parameters"][0] == booking.booking_reference
        assert button["parameters"][1:3] == ["Name Example", "Service"]


@pytest.mark.parametrize("attempt,minutes", [(1, 1), (2, 5), (3, 30), (4, 120), (5, None)])
def test_owner_alert_retries(attempt, minutes):
    result = SendResult(False, retryable=True, error_code="130429")
    update = owner_alerts.result_values(result, attempt, NOW)
    if minutes is None:
        assert update["status"] == "failed" and update["payload"] is None
    else:
        assert update["status"] == "queued"
        assert update["next_attempt_at"] == NOW + timedelta(minutes=minutes)
    assert update["locked_until"] is None


def test_shared_formats_use_indian_grouping_and_12_hour_time():
    assert rupee_text("150000.50") == "₹1,50,000.50"
    assert when_text(date(2027, 1, 9), time(16)) == "Sat, 9 Jan, 4:00 PM"


async def test_operator_delivery_requires_explicit_enablement():
    settings = Settings(_env_file=None)
    code, report = await operator.run_operator(settings, operator.arguments(["--deliver-due"]))
    assert code == 2 and report == {"mode": "refused", "ready": False}
