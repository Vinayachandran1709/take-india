"""Unified policy, owner actions and post-commit delivery contracts; no database."""

from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import operations
from app.models import MoneyEntry
from app.models.enums import BookingMode, BookingStatus
from app.services.change_policy import cancel_booking, customer_permissions
from unit_tests.test_owner_operations import Database, Result, client_for, synthetic

NOW = datetime(2030, 1, 6, 12, tzinfo=UTC)


@pytest.mark.parametrize("seconds,allowed", [(86401, True), (86400, False), (86399, False)])
def test_unified_cutoff_strict_boundary_uses_merchant_timezone(seconds, allowed):
    merchant, booking = synthetic()
    merchant.change_cutoff_hours = 24
    # Booking 17:30 India equals 12:00 UTC on the following day.
    booking.booking_date, booking.start_time = date(2030, 1, 7), time(17, 30)
    service = SimpleNamespace(allow_cancellations=False, cancel_cutoff_hours=0,
                              reschedule_cutoff_hours=None)
    now = datetime(2030, 1, 7, 12, tzinfo=UTC) - timedelta(seconds=seconds)
    assert customer_permissions(booking, service, merchant, now) == (allowed, allowed)


def test_legacy_conflict_keeps_existing_manage_behavior_until_explicit_choice():
    merchant, booking = synthetic()
    merchant.change_cutoff_hours = None
    booking.booking_date, booking.start_time = date(2030, 1, 7), time(17, 30)
    service = SimpleNamespace(allow_cancellations=True, cancel_cutoff_hours=12,
                              reschedule_cutoff_hours=48)
    assert customer_permissions(booking, service, merchant, NOW) == (True, False)
    merchant.change_cutoff_hours = 24
    assert customer_permissions(booking, service, merchant, NOW) == (False, False)


@pytest.mark.parametrize("advance,refund", [
    ("CLAIMED", True), ("RECEIVED", True), ("AWAITING", False),
    ("PAY_AT_VENUE", False), ("NOT_RECEIVED", False),
])
def test_cancellation_flags_review_only_for_claimed_or_received_advance(advance, refund):
    _, booking = synthetic()
    booking.advance_status, booking.refund_due = advance, False
    cancel_booking(booking, now=NOW)
    assert booking.cancelled_at == NOW
    assert booking.refund_due is refund
    assert booking.booking_status == BookingStatus.CANCELLED


def test_explicit_not_received_removes_review_without_creating_refund_obligation():
    _, booking = synthetic()
    booking.advance_status, booking.refund_due = "CLAIMED", True
    cancel_booking(booking, now=NOW, payment_not_received=True)
    cancel_booking(booking, now=NOW + timedelta(hours=1), payment_not_received=True)
    assert booking.cancelled_at == NOW
    assert booking.advance_status == "NOT_RECEIVED"
    assert booking.refund_due is False


class OwnerDatabase(Database):
    def __init__(self):
        super().__init__(*synthetic())
        self.merchant.business_name = "Synthetic Studio"
        self.booking.whatsapp_consent_at = NOW
        self.booking.advance_status, self.booking.refund_due = "CLAIMED", False
        self.booking.management_token_hash = "a" * 64
        self.service = SimpleNamespace(
            title="Synthetic Service", booking_mode=BookingMode.APPOINTMENT, is_active=True,
        )
        self.added = []
        self.money_entries = []
        self.fail_post_commit_lookup = False

    async def execute(self, query):
        self.queries.append(query)
        sql = str(query)
        if "FROM money_entries" in sql:
            assert self.merchant.id in query.compile().params.values()
            amounts = [entry.amount for entry in self.money_entries if not entry.voided_at]
            return Result([(sum(amounts), len(amounts))])
        return Result([(self.booking, self.service)] if self.booking else [])

    async def scalar(self, query):
        if self.fail_post_commit_lookup and self.commits:
            raise SQLAlchemyError("Synthetic lookup failure")
        if "FROM money_entries" in str(query):
            self.queries.append(query)
            assert self.merchant.id in query.compile().params.values()
            return self.money_entries[0] if self.money_entries else None
        return await super().scalar(query)

    def add(self, value):
        if isinstance(value, MoneyEntry):
            self.money_entries.append(value)
        else:
            self.added.append(value)


async def test_owner_cancel_makes_one_business_cancellation_draft():
    db = OwnerDatabase()
    async with client_for(db) as client:
        path = f"/api/v1/merchants/me/bookings/{db.booking.id}/cancel"
        first = await client.post(path)
        second = await client.post(path)
    assert first.status_code == second.status_code == 200
    assert db.commits == 1
    assert db.booking.refund_due is True
    assert [task.kind for task in db.added] == ["CANCELLED_BY_BUSINESS"]
    assert "FOR UPDATE" in str(db.queries[0])
    assert db.merchant.id in db.queries[0].compile().params.values()


async def test_owner_cancel_does_not_depend_on_a_post_commit_notification_lookup():
    db = OwnerDatabase()
    db.fail_post_commit_lookup = True
    async with client_for(db) as client:
        result = await client.post(f"/api/v1/merchants/me/bookings/{db.booking.id}/cancel")
    assert result.status_code == 200
    assert db.commits == 1
    assert db.booking.booking_status == BookingStatus.CANCELLED


async def test_owner_reschedule_requires_explicit_attestation_before_querying():
    db = OwnerDatabase()
    async with client_for(db) as client:
        result = await client.post(
            f"/api/v1/merchants/me/bookings/{db.booking.id}/reschedule",
            json={"new_booking_date": "2030-01-07", "new_start_time": "10:00"},
        )
    assert result.status_code == 400
    assert db.queries == []
    assert db.commits == 0


async def test_owner_reschedule_keeps_old_link_refund_and_shared_validation(monkeypatch):
    db = OwnerDatabase()
    db.booking.refund_due = True
    calls = []

    async def move(session, booking, service, merchant, payload, now, *, customer):
        assert customer is False
        calls.append((session, booking.id, merchant.id))
        booking.booking_date, booking.start_time = payload.new_booking_date, payload.new_start_time

    monkeypatch.setattr(operations, "move_booking", move)
    async with client_for(db) as client:
        result = await client.post(
            f"/api/v1/merchants/me/bookings/{db.booking.id}/reschedule", json={
                "new_booking_date": "2030-01-07", "new_start_time": "10:00",
                "customer_agreed": True,
            },
        )
    assert result.status_code == 200
    assert len(calls) == len(db.added) == 1
    assert db.added[0].kind == "MOVED"
    assert db.booking.refund_due is True
    assert db.booking.management_token_hash == "a" * 64
    assert db.added[0].booking_id == db.booking.id
    assert db.added[0].merchant_id == db.merchant.id


async def test_owner_cancel_absent_booking_and_consent_are_safe():
    db = OwnerDatabase()

    db.booking.whatsapp_consent_at = None
    db.customer.messages_ok_at = None
    async with client_for(db) as client:
        result = await client.post(f"/api/v1/merchants/me/bookings/{db.booking.id}/cancel")
        db.booking = None
        missing = await client.post(f"/api/v1/merchants/me/bookings/{uuid4()}/cancel")
    assert result.status_code == 200
    assert missing.status_code == 404
    assert not db.added

@pytest.mark.parametrize("payload,customer", [
    (None, False), ({"reason": "BUSINESS"}, False), ({"reason": "CUSTOMER_REQUEST"}, True),
])
async def test_owner_cancellation_reason_and_timestamp(payload, customer):
    db = OwnerDatabase()

    async with client_for(db) as client:
        result = await client.post(
            f"/api/v1/merchants/me/bookings/{db.booking.id}/cancel", json=payload,
        )
    assert result.status_code == 200
    assert db.booking.cancelled_by_customer is customer
    assert db.booking.cancelled_at == NOW
    assert db.commits == 1
    assert [task.kind for task in db.added] == [
        "CANCELLED_AS_ASKED" if customer else "CANCELLED_BY_BUSINESS",
    ]
