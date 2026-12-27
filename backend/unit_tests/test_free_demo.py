"""Demo eligibility is per normalized customer/tenant, independent of names."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex

from app.core.exceptions import AppError
from app.models import Booking, Service
from app.models.enums import BookingStatus
from app.schemas.api import BookingInitiateRequest, ServiceValues
from app.services.booking_service import require_demo_eligibility


def test_demo_server_forces_zero_price_and_advance():
    values = ServiceValues(title="Demo class", category="Classes", booking_mode="BATCH",
                           max_capacity=5, price="500", advance_token_amount="300",
                           is_free_demo=True)
    assert values.price == values.advance_token_amount == Decimal("0.00")


async def test_demo_is_tenant_person_scoped_and_only_cancellation_releases_it():
    merchant_id, customer_id = uuid4(), uuid4()
    queries = []

    class Database:
        def __init__(self):
            self.result = uuid4()

        async def scalar(self, query):
            queries.append(query)
            return self.result

    db = Database()
    with pytest.raises(AppError) as error:
        await require_demo_eligibility(db, merchant_id, customer_id)
    assert error.value.code == "DEMO_ALREADY_BOOKED"
    compiled = queries[0].compile()
    assert merchant_id in compiled.params.values()
    assert customer_id in compiled.params.values()
    assert BookingStatus.CANCELLED in compiled.params.values()
    assert "bookings.is_demo IS true" in str(compiled)
    assert "full_name" not in str(compiled)
    db.result = None
    await require_demo_eligibility(db, merchant_id, customer_id)


def test_phone_variants_share_identity_and_client_cannot_choose_demo():
    fields = dict(service_id=uuid4(), customer_name="Synthetic", booking_date="2030-01-01")
    local = BookingInitiateRequest(**fields, customer_phone="9000000001", is_demo=True)
    international = BookingInitiateRequest(**fields, customer_phone="+91 90000 00001")
    assert local.customer_phone == international.customer_phone
    assert "is_demo" not in local.model_dump()


def test_database_backstops_uniqueness_and_free_pricing_without_a_connection():
    index = next(index for index in Booking.__table__.indexes
                 if index.name == "uq_booking_demo_customer")
    ddl = str(CreateIndex(index).compile(dialect=postgresql.dialect()))
    assert "UNIQUE INDEX" in ddl
    assert "(merchant_id, customer_id, coalesce(person_id" in ddl
    assert "WHERE is_demo AND booking_status <> 'CANCELLED'" in ddl
    for table, constraint in ((Booking.__table__, "booking_demo_free"),
                               (Service.__table__, "service_demo_free")):
        assert any(item.name == f"ck_{table.name}_{constraint}" for item in table.constraints)
