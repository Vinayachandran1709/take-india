"""Synthetic payment/abuse contracts; no database, providers or real money."""

from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, Response

from app.api.v1 import manage
from app.core.exceptions import AppError
from app.models.enums import BookingStatus, PaymentStatus
from app.schemas.manage import PaymentClaimRequest
from app.services import booking_service
from app.services.qr import qr_png
from app.services.upi import effective_booking_status, upi_uri
from unit_tests.test_manage_booking import NOW, FakeDatabase, booking_data
from unit_tests.test_owner_operations import client_for
from unit_tests.test_unified_changes import OwnerDatabase


def test_qr_is_a_local_png_and_upi_parameters_round_trip():
    uri = upi_uri("synthetic@upi", "A & B Studio", Decimal("199.50"), "TI-TEST-1")
    assert parse_qs(urlsplit(uri).query) == {
        "pa": ["synthetic@upi"],
        "pn": ["A & B Studio"],
        "am": ["199.50"],
        "cu": ["INR"],
        "tn": ["TI-TEST-1"],
    }
    png = qr_png(uri)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert b"IHDR" in png and b"IDAT" in png and b"IEND" in png
    with pytest.raises(ValueError):
        upi_uri("invalid", "Studio", Decimal("1"), "TEST")


@pytest.mark.parametrize("seconds,expired", [(1, False), (0, True), (-1, True)])
def test_hold_expiry_boundary(seconds, expired):
    booking = SimpleNamespace(
        booking_status=BookingStatus.PENDING_PAYMENT,
        hold_expires_at=NOW + timedelta(seconds=seconds),
    )
    assert (effective_booking_status(booking, NOW) == BookingStatus.EXPIRED) is expired


async def test_claim_is_unverified_committed_once_and_duplicate_sends_nothing(monkeypatch):
    token, booking, service, merchant = booking_data()
    booking.booking_status, booking.advance_status = BookingStatus.PENDING_PAYMENT, "AWAITING"
    booking.hold_expires_at = NOW + timedelta(minutes=1)
    booking.amount_paid = Decimal("0")
    db = FakeDatabase(booking, service, merchant)
    db.customer.total_bookings_count = 0
    db.customer.id = booking.customer_id
    notifications = []

    async def enqueue(*args):
        assert db.commits == 0
        assert args[2:4] == ("OWNER_PAYMENT_CHECK", f"claim:{booking.id}")
        notifications.append(booking.id)
        return booking.id

    async def delivered(alert_id):
        assert db.commits == 1 and alert_id == booking.id

    monkeypatch.setattr(manage, "queue_booking_alert", enqueue)
    monkeypatch.setattr(manage, "deliver_owner_alert", delivered)
    payload = PaymentClaimRequest(transaction_reference="OWNERTESTREF")
    for _ in range(2):
        tasks = BackgroundTasks()
        result = await manage.claim_payment(
            token, payload, db, lambda: NOW, Response(), tasks
        )
        await tasks()
        assert result == {"booking_status": "PAYMENT_UNDER_REVIEW", "advance_status": "CLAIMED"}
    assert db.commits == len(notifications) == 1
    assert db.customer.total_bookings_count == 0
    assert booking.payment_review_required is True
    assert booking.amount_paid == 0
    assert booking.payment_txn_ref == "OWNERTESTREF"
    assert booking.hold_expires_at is None


async def test_claim_at_expiry_never_confirms_or_sends(monkeypatch):
    token, booking, service, merchant = booking_data()
    booking.booking_status, booking.advance_status = BookingStatus.PENDING_PAYMENT, "AWAITING"
    booking.hold_expires_at = NOW
    db = FakeDatabase(booking, service, merchant)

    async def forbidden(*args):
        pytest.fail("Expired hold must not send")

    monkeypatch.setattr(manage, "queue_booking_alert", forbidden)
    with pytest.raises(AppError) as error:
        await manage.claim_payment(
            token, PaymentClaimRequest(), db, lambda: NOW, Response(), BackgroundTasks()
        )
    assert error.value.code == "HOLD_EXPIRED"
    assert booking.booking_status == BookingStatus.EXPIRED
    assert db.commits == 1


async def test_unclaimed_hold_limit_query_excludes_other_states(monkeypatch):
    booking = SimpleNamespace(
        id=uuid4(),
        merchant_id=uuid4(),
        customer_id=uuid4(),
        advance_status="AWAITING",
        booking_status=BookingStatus.PENDING_PAYMENT,
    )
    queries = []

    class Database:
        async def scalar(self, query):
            queries.append(query)
            return 0 if len(queries) <= 2 else 1

    async def initiate(*args, **kwargs):
        assert kwargs["v1_offline"] is True
        return booking

    monkeypatch.setattr(booking_service, "initiate_booking", initiate)
    with pytest.raises(AppError) as error:
        await booking_service.confirm_booking_without_payment(Database(), None, clock=lambda: NOW)
    assert error.value.code == "ACTIVE_HOLD_LIMIT"
    assert BookingStatus.PAYMENT_UNDER_REVIEW in queries[1].compile().params.values()
    compiled = queries[2].compile()
    values = list(compiled.params.values())
    assert "AWAITING" in values and BookingStatus.PENDING_PAYMENT in values
    assert booking.id in values and booking.merchant_id in values and booking.customer_id in values
    assert NOW in values
    assert "hold_expires_at >" in str(compiled)
    assert "payment_claimed_at IS NOT NULL" in str(queries[0])


async def test_positive_advance_snapshots_payee_and_holds_exactly_fifteen_minutes(monkeypatch):
    merchant = SimpleNamespace(
        id=uuid4(), upi_id="synthetic@upi", upi_payee_name="Studio", timezone="Asia/Kolkata"
    )
    service = SimpleNamespace(
        id=uuid4(),
        advance_token_amount=Decimal("25"),
        price=Decimal("100"),
        title="Cut",
        category="Hair",
        duration_minutes=30,
        booking_mode="APPOINTMENT",
    )
    customer = SimpleNamespace(id=uuid4())
    captured = {}

    async def load(*args):
        return merchant, service

    async def responses(*args, require_all):
        assert require_all is True
        return {}

    async def slot(*args, customer):
        assert customer is True
        return SimpleNamespace(), SimpleNamespace(), None, None

    async def upsert(*args):
        return customer

    async def person(db, merchant_id, client, *, person_id, name):
        assert merchant_id == merchant.id and client is customer
        assert person_id is None and name == "Synthetic"
        return SimpleNamespace(id=uuid4())

    async def insert(db, values, *args):
        captured.update(values)
        return SimpleNamespace(**values)

    class EmptyScheduleDatabase:
        async def scalars(self, query):
            assert "schedule_exceptions" in str(query)
            return []

    for name, function in (
        ("load_public_service", load),
        ("validate_responses", responses),
        ("appointment_values", slot),
        ("upsert_customer", upsert),
        ("resolve_person", person),
        ("insert_booking_with_retry", insert),
    ):
        monkeypatch.setattr(booking_service, name, function)
    payload = SimpleNamespace(
        service_id=service.id,
        customer_name="Synthetic",
        customer_phone="+919000000001",
        whatsapp_consent=False,
        custom_field_responses={},
        booking_date=NOW.date(),
    )
    await booking_service.initiate_booking(
        EmptyScheduleDatabase(),
        payload,
        clock=lambda: NOW,
        v1_offline=True,
    )
    assert captured["hold_expires_at"] == NOW + timedelta(minutes=15)
    assert captured["payment_upi_id"] == merchant.upi_id
    assert captured["payment_payee_name"] == merchant.upi_payee_name
    assert captured["amount_to_pay"] == Decimal("25")
    assert captured["advance_status"] == "AWAITING"
    assert captured["payment_status"] == PaymentStatus.PENDING
    assert captured["whatsapp_consent_at"] is None


async def test_creation_throttles_attempts_but_not_manage_reads():
    db = OwnerDatabase()
    async with client_for(db) as client:
        for _ in range(10):
            result = await client.post("/api/v1/bookings/initiate", json={})
            assert result.status_code == 400
        limited = await client.post("/api/v1/bookings/initiate", json={})
        assert limited.status_code == 429
        assert 1 <= int(limited.headers["retry-after"]) <= 60
        # Validation-only reads still reach their route, rather than the creation limiter.
        for _ in range(12):
            read = await client.get("/api/v1/manage/invalid-token")
            assert read.status_code == 404


async def test_owner_received_is_attested_idempotent_and_tenant_locked():
    db = OwnerDatabase()
    db.booking.amount_to_pay = Decimal("25")
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}/payment/received"
        assert (await client.post(url, json={})).status_code == 400
        assert db.commits == 0
        assert (await client.post(url, json={"received": True})).status_code == 200
        assert (await client.post(url, json={"received": True})).status_code == 200
    assert db.commits == 1
    assert db.booking.amount_paid == Decimal("25")
    assert [(row.amount, row.kind, row.method) for row in db.money_entries] == [
        (Decimal("25"), "ADVANCE", "UPI"),
    ]
    assert db.booking.payment_status == PaymentStatus.ADVANCE_PAID
    assert not db.booking.payment_review_required
    assert db.merchant.id in db.queries[0].compile().params.values()
    assert "FOR UPDATE" in str(db.queries[0])


async def test_not_received_cancels_once_without_refund_obligation():
    db = OwnerDatabase()
    db.booking.refund_due = True
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}/payment/not-received"
        assert (await client.post(url)).status_code == 200
        assert (await client.post(url)).status_code == 200
    assert db.commits == 1
    assert [task.kind for task in db.added] == ["PAYMENT_NOT_RECEIVED"]
    assert db.booking.advance_status == "NOT_RECEIVED"
    assert db.booking.booking_status == BookingStatus.CANCELLED
    assert not db.booking.refund_due


async def test_recorded_receipt_cannot_be_overwritten_as_not_received():
    db = OwnerDatabase()
    db.booking.advance_status = "RECEIVED"
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}/payment/not-received"
        assert (await client.post(url)).status_code == 409
    assert db.commits == 0


async def test_cash_receipt_records_full_price_without_a_provider():
    db = OwnerDatabase()
    db.booking.advance_status = "PAY_AT_VENUE"
    async with client_for(db) as client:
        response = await client.post(
            f"/api/v1/merchants/me/bookings/{db.booking.id}/payment/received",
            json={"received": True},
        )
    assert response.status_code == 200
    assert db.booking.amount_paid == db.booking.total_amount
    assert db.booking.payment_status == PaymentStatus.FULLY_PAID
    assert db.commits == 1


@pytest.mark.parametrize(
    "closed_status",
    [
        BookingStatus.PENDING_PAYMENT,
        BookingStatus.EXPIRED,
        BookingStatus.CANCELLED,
    ],
)
async def test_late_unclaimed_receipt_is_once_keeps_capacity_closed_and_flags_refund(
    closed_status,
    monkeypatch,
):
    db = OwnerDatabase()
    db.booking.advance_status = "AWAITING"
    db.booking.booking_status = closed_status
    db.booking.hold_expires_at = NOW - timedelta(seconds=1)
    db.booking.amount_to_pay = Decimal("25")

    async def forbidden(*args, **kwargs):
        pytest.fail("Late receipt must not enqueue a confirmation")

    monkeypatch.setattr("app.services.payment_receipts.add_message_task", forbidden)
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}/payment/received"
        for _ in range(2):
            response = await client.post(url, json={"received": True})
            assert response.status_code == 200
    assert db.booking.booking_status == (
        BookingStatus.CANCELLED
        if closed_status == BookingStatus.CANCELLED
        else BookingStatus.EXPIRED
    )
    assert db.booking.advance_status == "RECEIVED"
    assert db.booking.refund_due is True
    assert db.commits == 1
    assert not db.added
    assert [(row.amount, row.kind) for row in db.money_entries] == [(Decimal("25"), "ADVANCE")]
    assert "FOR UPDATE" in str(db.queries[0])


@pytest.mark.parametrize("expiry_first", [False, True])
async def test_receipt_expiry_serialized_orders_never_reopen_an_expired_hold(
    expiry_first,
    monkeypatch,
):
    # Deterministic two-order simulation; actual PostgreSQL race remains a gated E2E case.
    from unit_tests.test_owner_operations import NOW as OWNER_NOW

    db = OwnerDatabase()
    db.booking.advance_status = "AWAITING"
    db.booking.booking_status = BookingStatus.PENDING_PAYMENT
    db.booking.amount_to_pay = Decimal("25")
    db.booking.hold_expires_at = OWNER_NOW + timedelta(seconds=-1 if expiry_first else 1)
    db.booking.whatsapp_consent_at = None
    db.customer.total_bookings_count = 0
    calls = []

    async def enqueue(session, booking, kind, now):
        assert session is db and db.commits == 0 and kind == "CONFIRMED"
        calls.append(1)

    monkeypatch.setattr("app.services.payment_receipts.add_message_task", enqueue)
    async with client_for(db) as client:
        response = await client.post(
            f"/api/v1/merchants/me/bookings/{db.booking.id}/payment/received",
            json={"received": True},
        )
    assert response.status_code == 200
    assert db.booking.booking_status == (
        BookingStatus.EXPIRED if expiry_first else BookingStatus.CONFIRMED
    )
    assert db.booking.refund_due is expiry_first
    assert db.customer.total_bookings_count == (0 if expiry_first else 1)
    assert len(calls) == (0 if expiry_first else 1)


@pytest.mark.parametrize(
    "advance,outcome,code",
    [
        ("CLAIMED", "not_received", 200),
        ("CLAIMED", "refunded", 200),
        ("RECEIVED", "not_received", 409),
        ("RECEIVED", "refunded", 200),
    ],
)
async def test_offline_refund_review_requires_attestation(advance, outcome, code):
    db = OwnerDatabase()
    db.booking.booking_status = BookingStatus.CANCELLED
    db.booking.advance_status, db.booking.refund_due = advance, True
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}/refund-resolution"
        assert (await client.post(url, json={"outcome": outcome})).status_code == 400
        result = await client.post(url, json={"outcome": outcome, "owner_attested": True})
    assert result.status_code == code
    assert db.booking.refund_due is (code != 200)

def test_optional_upi_app_only_uses_the_matching_tested_vpa():
    from decimal import Decimal
    from types import SimpleNamespace
    from urllib.parse import parse_qs, urlsplit

    from app.services.upi import payment_instructions, upi_uri

    booking = SimpleNamespace(
        advance_status="AWAITING", payment_upi_id="seller@example", payment_payee_name="Seller",
        amount_to_pay=Decimal("2000.01"), booking_reference="TI-02_3",
    )
    merchant = SimpleNamespace(upi_id="seller@example", upi_button_enabled=False)
    assert payment_instructions(booking, merchant)["upi_uri"] is None
    merchant.upi_button_enabled = True
    uri = payment_instructions(booking, merchant)["upi_uri"]
    assert parse_qs(urlsplit(uri).query)["tr"] == ["TI023"]
    assert "tr" not in parse_qs(urlsplit(upi_uri(
        booking.payment_upi_id, booking.payment_payee_name, booking.amount_to_pay,
        booking.booking_reference,
    )).query)
    merchant.upi_id = "new@example"
    assert payment_instructions(booking, merchant)["upi_uri"] is None


def test_upi_reference_normalizes_spaces_and_rejects_punctuation():
    from pydantic import ValidationError

    assert PaymentClaimRequest(transaction_reference=" ab 12 34 ").transaction_reference == "AB1234"
    assert PaymentClaimRequest(transaction_reference=" ").transaction_reference is None
    with pytest.raises(ValidationError, match="12-digit UPI Ref No or UTR"):
        PaymentClaimRequest(transaction_reference="AB-12-34")
