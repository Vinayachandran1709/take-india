from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.api.dependencies import get_current_merchant
from app.models import Customer, MessageLog, MoneyEntry
from app.services.money_reports import queue_monthly_reports
from app.v1_main import app
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_money_only_counts_valid_entries_and_exports_safe_cells(v1_client, db, monkeypatch):
    owner, booking = await fixture(db)
    _, private_booking = await fixture(
        db, reference="TI-TEST-ALERT-SECOND", slug="other-money", email="money-other@example.com"
    )
    customer = await db.get(Customer, booking.customer_id)
    customer.full_name = "=Synthetic client"
    booking.booking_status = "COMPLETED"
    booking.source = "STORE"
    for item, amount, category, voided in (
        (booking, "100.50", "VISIT", None),
        (booking, "-20.00", "REFUND", None),
        (booking, "200.00", "VISIT", NOW),
        (private_booking, "900", "VISIT", None),
    ):
        db.add(
            MoneyEntry(
                merchant_id=item.merchant_id,
                booking_id=item.id,
                amount=Decimal(amount),
                method="CASH",
                kind=category,
                received_on=booking.booking_date,
                voided_at=voided,
            )
        )
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    root = "/api/v1/merchants/me/money"
    day = await v1_client.get(root + "/day", params={"date": "2030-01-07"})
    assert day.status_code == 200
    assert day.json()["methods"] == {"CASH": "100.50"}
    assert day.json()["people"] == [{"name": "Total", "visits": 1, "amount": "100.50"}]
    month = await v1_client.get(root + "/month", params={"month": "2030-01"})
    assert month.status_code == 200
    metrics = month.json()["current"]
    assert metrics["received"] == "100.50" and metrics["refunds"] == "20.00"
    assert metrics["store_bookings"] == 1 and metrics["owner_bookings"] == 0
    csv_file = await v1_client.get(root + "/month.csv", params={"month": "2030-01"})
    assert csv_file.status_code == 200
    assert csv_file.headers["Cache-Control"] == "no-store"
    assert "'=Synthetic client" in csv_file.text and "900" not in csv_file.text
    assert "200.00" not in csv_file.text and "-20.00" in csv_file.text


async def test_monthly_report_respects_local_first_day_and_deduplicates(db):
    owner, _ = await fixture(db)
    owner.onboarding_status = "complete"
    owner.subscription_status = "active"
    owner.current_period_end = NOW + timedelta(days=40)
    await db.commit()
    first_at = NOW.replace(month=2, day=1)
    assert await queue_monthly_reports(db, first_at + timedelta(days=1)) == 0
    assert await queue_monthly_reports(db, first_at, dry_run=True) == 1
    assert await queue_monthly_reports(db, first_at) == 1
    assert await queue_monthly_reports(db, first_at) == 0
    entry = await db.scalar(select(MessageLog).where(MessageLog.kind == "MONTHLY_REPORT"))
    assert entry.booking_id is None and entry.template_name == "email-only"
    assert entry.payload["email"]["path"] == "/dashboard/money?month=2030-01"
    assert "Sample customer" not in entry.payload["email"]["prefix"]
