"""Public metadata and private ICS contracts, with no database/provider connections."""

from datetime import UTC, date, datetime, time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import Response

from app.api.v1 import manage, storefront
from app.models import Merchant, OperatingHour
from app.models.enums import BookingStatus
from app.schemas.api import MerchantUpdate, PublicMerchantOut
from app.services.calendar_export import booking_calendar, fold_line


def sample():
    booking = SimpleNamespace(id=uuid4(), booking_date=date(2030, 7, 1),
        start_time=time(10), end_time=time(11), booking_status=BookingStatus.CONFIRMED)
    merchant = SimpleNamespace(
        id=uuid4(), timezone="Asia/Kolkata", business_name="Synthetic Studio",
        slug="synthetic-studio", business_type="SALON", logo_url=None, cover_image_url=None,
        address="Synthetic Street", city="Chennai", phone_number="+919000000001",
        google_place_id=None, business_vertical="SALON", change_cutoff_hours=24,
        password_hash="must-never-be-public", email="owner@example.com")
    return booking, SimpleNamespace(title="Synthetic service"), merchant


def test_calendar_utc_and_text_escaping_without_token_or_customer():
    booking, service, merchant = sample()
    service.title = "Service, one;\\two\r\nBEGIN:VALARM"
    output = booking_calendar(booking, service, merchant, datetime(2030, 1, 1, tzinfo=UTC))
    assert "DTSTART:20300701T043000Z\r\n" in output
    assert "DTEND:20300701T053000Z\r\n" in output
    assert r"SUMMARY:Service\, one\;\\two\nBEGIN:VALARM" in output
    assert output.count("\r\nBEGIN:") == 1  # VEVENT only; input cannot add a component.
    assert "management" not in output and "phone" not in output and "example.com" not in output
    long_line = fold_line("SUMMARY:" + "தமிழ்" * 100)
    assert all(len(line.encode()) <= 75 for line in long_line.split("\r\n"))
    assert long_line.replace("\r\n ", "") == "SUMMARY:" + "தமிழ்" * 100


@pytest.mark.parametrize(("day", "expected"), [(date(2030, 1, 1), "150000Z"),
                                               (date(2030, 7, 1), "140000Z")])
def test_calendar_observes_merchant_dst(day, expected):
    booking, service, merchant = sample()
    booking.booking_date, merchant.timezone = day, "America/New_York"
    result = booking_calendar(booking, service, merchant, datetime.now(UTC))
    assert f"DTSTART:{day.strftime('%Y%m%d')}T{expected}" in result


@pytest.mark.asyncio
async def test_calendar_route_keeps_manage_access_private_and_requires_confirmation(monkeypatch):
    booking, service, merchant = sample()
    async def lookup(db, token, now):
        return booking, service, merchant
    monkeypatch.setattr(manage, "_get_booking_by_token", lookup)
    def now():
        return datetime(2030, 1, 1, tzinfo=UTC)
    result = await manage.download_calendar("synthetic-runtime-only", object(), now)
    assert isinstance(result, Response)
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["referrer-policy"] == "no-referrer"
    assert result.headers["x-robots-tag"] == "noindex, nofollow"
    assert "attachment" in result.headers["content-disposition"]
    booking.booking_status = BookingStatus.CANCELLED
    with pytest.raises(Exception) as error:
        await manage.download_calendar("synthetic-runtime-only", object(), now)
    assert error.value.status_code == 409


@pytest.mark.asyncio
async def test_public_index_excludes_inactive_drafts_and_does_not_select_customer_data():
    class Index:
        async def scalars(self, query):
            sql = str(query)
            assert "merchants.is_active IS true" in sql
            assert query.compile().params["onboarding_status_1"] == "complete"
            assert query.column_descriptions[0]["name"] == "slug"
            assert "customer" not in sql and "password" not in sql
            return ["synthetic-studio"]
    assert await storefront.public_page_index(Index(), offset=0, limit=500) == {
        "slugs": ["synthetic-studio"]}


@pytest.mark.asyncio
async def test_public_profile_and_hours_are_scoped_and_exclude_private_fields(monkeypatch):
    _, _, merchant = sample()
    class PublicDB:
        async def scalar(self, query):
            assert query.column_descriptions[0]["entity"] is Merchant
            return merchant
        async def scalars(self, query):
            params = query.compile().params
            assert params["merchant_id_1"] == merchant.id
            if query.column_descriptions[0]["entity"] is OperatingHour:
                return [SimpleNamespace(day_of_week=1, is_closed=False, open_time=time(10),
                                         close_time=time(19))]
            return []
    monkeypatch.setattr(storefront, "billing_summary", lambda *_: {"locked": False})
    result = await storefront.get_storefront(merchant.slug, PublicDB(), lambda: datetime.now(UTC))
    assert result.hours[0].day_of_week == 1
    public = result.merchant.model_dump()
    assert public["phone_number"] == merchant.phone_number
    assert "email" not in public and "password_hash" not in public and "id" not in public
    assert PublicMerchantOut.model_validate(merchant).business_vertical == "SALON"


@pytest.mark.parametrize("url", ["javascript:alert(1)", "http://example.com/a.png",
                               "https://account:credential@example.com/a.png"])
def test_profile_rejects_unsafe_image_schemes_and_userinfo(url):
    with pytest.raises(ValueError):
        MerchantUpdate(logo_url=url)
