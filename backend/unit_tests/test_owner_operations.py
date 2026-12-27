"""Database-free tenant/filter/attendance/export contracts using synthetic records."""

import csv
import io
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql

from app.api.dependencies import get_clock, get_current_merchant, require_billing_access
from app.api.v1.operations import csv_cell, literal_search, owner_booking
from app.core.database import get_db
from app.models.enums import BookingStatus, PaymentStatus
from app.v1_main import app

NOW = datetime(2030, 1, 6, 12, tzinfo=UTC)


def synthetic():
    merchant = SimpleNamespace(
        id=uuid4(), timezone="Asia/Kolkata", slug="synthetic-studio", review_url=None,
    )
    booking = SimpleNamespace(
        id=uuid4(), merchant_id=merchant.id, customer_id=uuid4(), service_id=uuid4(),
        booking_reference="TI-SYNTHETIC-1", booking_date=date(2030, 1, 6),
        start_time=time(10), end_time=time(11), booking_status=BookingStatus.CONFIRMED,
        payment_status=PaymentStatus.PENDING, total_amount=Decimal("100"),
        amount_paid=Decimal("0"), amount_to_pay=Decimal("0"), payment_review_required=False,
        client_plan_id=None, person_id=None, series_id=None, staff_member_id=None,
        appointment_items=None, original_total=None, payment_received_at=None,
        balance_received_at=None, advance_status="PAY_AT_VENUE",
    )
    return merchant, booking


class Result:
    def __init__(self, rows):
        self.rows = rows
        self.closed = False

    def one_or_none(self):
        return self.rows[0] if self.rows else None

    def one(self):
        assert len(self.rows) == 1
        return self.rows[0]

    def all(self):
        return self.rows

    def scalars(self):
        return self

    def __aiter__(self):
        async def items():
            for row in self.rows:
                yield row
        return items()

    async def close(self):
        self.closed = True


class Database:
    def __init__(self, merchant, booking):
        self.merchant = merchant
        self.booking = booking
        self.customer = SimpleNamespace(
            id=booking.customer_id, full_name='=FORMULA,"line\nnext',
            phone_number="+919000000001", last_visit_date=None,
            messages_ok_at=NOW, messages_stopped_at=None,
            offers_opt_in_at=None, offers_opt_out_at=None,
        )
        self.queries = []
        self.commits = 0
        self.stream_result = Result([(self.customer, 3, None, 1, 1)])

    async def scalar(self, query):
        self.queries.append(query)
        sql = str(query)
        if "count(" in sql:
            return 1
        if "max(" in sql:
            return self.booking.booking_date
        if "FROM customers" in sql:
            assert self.merchant.id in query.compile().params.values()
            return self.customer
        if "FROM next_visits" in sql or "services.repeat_after_days" in sql:
            return None
        return self.booking

    async def execute(self, query):
        self.queries.append(query)
        sql = str(query)
        if "UPDATE customer_message_tasks" in sql:
            return Result([])
        if "LEFT OUTER JOIN people" in sql:
            assert self.merchant.id in query.compile().params.values()
            return Result([(None, None, None)])
        if query.column_descriptions[0]["entity"].__name__ == "Customer":
            return Result([(self.customer, 3, None, 1, 1)])
        return Result([(self.booking, "Synthetic Service", "Synthetic Customer", "+919000000001")])

    async def scalars(self, query):
        self.queries.append(query)
        if "FROM money_entries" in str(query):
            assert self.merchant.id in query.compile().params.values()
            return []
        return [self.customer]

    async def stream(self, query):
        self.queries.append(query)
        return self.stream_result

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1


@asynccontextmanager
async def client_for(db):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_merchant] = lambda: db.merchant
    app.dependency_overrides[get_clock] = lambda: lambda: NOW
    app.dependency_overrides[require_billing_access] = lambda: None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def test_booking_filters_pagination_and_join_tenant_keys():
    db = Database(*synthetic())
    async with client_for(db) as client:
        result = await client.get("/api/v1/merchants/me/bookings", params={
            "period": "upcoming", "search": "%_", "booking_status": "CONFIRMED",
            "needs_verification": True, "offset": 25, "limit": 10,
        })
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert result.json()["total"] == 1
    assert result.json()["limit"] == 10
    assert "management_token" not in result.text
    for query in db.queries:
        compiled = query.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        assert db.merchant.id in compiled.params.values()
        assert "services.merchant_id = bookings.merchant_id" in sql
        assert "customers.merchant_id = bookings.merchant_id" in sql
        assert "bookings.payment_review_required IS true" in sql
        assert "%\\%\\_%" in compiled.params.values()


@pytest.mark.parametrize("limit,offset", [(0, 0), (101, 0), (25, -1)])
async def test_invalid_pagination_does_not_query_database(limit, offset):
    db = Database(*synthetic())
    async with client_for(db) as client:
        result = await client.get(
            f"/api/v1/merchants/me/bookings?limit={limit}&offset={offset}"
        )
    assert result.status_code == 400
    assert db.queries == []


@pytest.mark.parametrize(
    "seconds_from_start,status,can_mark",
    [
        (-1, BookingStatus.CONFIRMED, False),
        (0, BookingStatus.CONFIRMED, True),
        (1, BookingStatus.CONFIRMED, True),
        (1, BookingStatus.CANCELLED, False),
    ],
)
def test_owner_attendance_flag_uses_business_local_start(seconds_from_start, status, can_mark):
    merchant, booking = synthetic()
    booking.booking_date = date(2030, 1, 7)
    booking.start_time = time(0, 15)
    booking.end_time = time(1, 15)
    booking.booking_status = status
    # 00:15 Asia/Kolkata starts on the previous UTC calendar day.
    now = datetime(2030, 1, 6, 18, 45, tzinfo=UTC) + timedelta(seconds=seconds_from_start)
    view = owner_booking((booking, "Service", "Customer", "+919000000001"), now, merchant)
    assert view.can_mark_attendance is can_mark


async def test_attendance_is_tenant_locked_idempotent_and_updates_last_attended_visit():
    db = Database(*synthetic())
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}/attendance"
        first = await client.post(url, json={"attended": True})
        again = await client.post(url, json={"attended": True})
    assert first.status_code == again.status_code == 200
    assert db.commits == 1
    assert db.customer.last_visit_date == db.booking.booking_date
    assert db.booking.booking_status == BookingStatus.COMPLETED
    assert "FOR UPDATE" in str(db.queries[0])
    assert db.merchant.id in db.queries[0].compile().params.values()


async def test_attendance_refuses_other_tenant_and_future_booking():
    db = Database(*synthetic())
    db.booking.booking_date = date(2030, 1, 7)
    async with client_for(db) as client:
        result = await client.post(
            f"/api/v1/merchants/me/bookings/{db.booking.id}/attendance", json={"attended": False},
        )
        db.booking = None
        missing = await client.post(
            f"/api/v1/merchants/me/bookings/{uuid4()}/attendance", json={"attended": True},
        )
    assert result.status_code == 409
    assert missing.status_code == 404
    assert db.commits == 0


async def test_csv_export_is_tenant_scoped_streamed_and_formula_safe():
    db = Database(*synthetic())
    async with client_for(db) as client:
        response = await client.get("/api/v1/merchants/me/customers/export.csv")
    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[1][0] == "'" + db.customer.full_name
    assert rows[1][1] == "'" + db.customer.phone_number
    assert db.stream_result.closed
    assert db.merchant.id in db.queries[0].compile().params.values()


async def test_customer_statistics_count_only_agreed_statuses_and_attended_visits():
    db = Database(*synthetic())
    async with client_for(db) as client:
        response = await client.get("/api/v1/merchants/me/customers")
    assert response.status_code == 200
    assert response.json()["items"][0]["attended_count"] == 1
    assert response.json()["items"][0]["no_show_count"] == 1
    assert response.json()["items"][0]["booking_count"] == 3
    query = db.queries[-1]
    params = query.compile().params
    counted = [BookingStatus.CONFIRMED, BookingStatus.COMPLETED, BookingStatus.NO_SHOW]
    assert counted in params.values()
    assert BookingStatus.CANCELLED not in params.values()
    assert "bookings.merchant_id = customers.merchant_id" in str(query)
    assert "bookings.booking_date <=" in str(query)


@pytest.mark.parametrize("value", ["=1+1", " +1", "\t@command", "\r\n-2"])
def test_spreadsheet_formulas_are_not_executable(value):
    assert csv_cell(value).startswith("'")
    assert literal_search("%_\\") == "%\\%\\_\\\\%"

async def test_owner_booking_detail_requires_exact_tenant_and_booking():
    db = Database(*synthetic())
    async with client_for(db) as client:
        url = f"/api/v1/merchants/me/bookings/{db.booking.id}"
        detail = await client.get(url)
        sql = db.queries[0].compile(dialect=postgresql.dialect())
        assert "bookings.merchant_id" in str(sql) and "bookings.id =" in str(sql)
        assert db.merchant.id in sql.params.values() and db.booking.id in sql.params.values()
        # The tenant-scoped query returns no row for a foreign booking.
        async def empty(query):
            db.queries.append(query)
            return Result([])
        db.execute = empty
        foreign = await client.get(url)
    assert detail.status_code == 200 and detail.json()["id"] == str(db.booking.id)
    assert detail.headers["cache-control"] == "no-store"
    assert foreign.status_code == 404 and foreign.json()["error"]["code"] == "NOT_FOUND"
    assert foreign.headers["cache-control"] == "no-store"
