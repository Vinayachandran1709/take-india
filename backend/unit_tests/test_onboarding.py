"""Resumable owner setup over scoped query doubles, no database or provider."""

import secrets
from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.slugs import is_reserved_slug
from app.models import (
    BatchSchedule,
    MediaAsset,
    Merchant,
    OperatingHour,
    Service,
    ServiceStaff,
    StaffMember,
)
from app.schemas.api import SignupRequest
from app.schemas.onboarding import BusinessIdentity, FirstService
from unit_tests.test_owner_sessions import AuthDatabase, client_for_auth, login
from unit_tests.test_owner_sessions import auth_runtime as auth_runtime


class SetupDatabase(AuthDatabase):
    def __init__(self):
        super().__init__()
        self.merchant.onboarding_status = "profile"
        for model in (Service, ServiceStaff, OperatingHour, BatchSchedule, StaffMember, MediaAsset):
            self.rows[model] = []

    async def scalar(self, query):
        if getattr(query, "is_insert", False):
            assert query.table.name == "login_attempts"
            return "counted"
        entity = query.column_descriptions[0]["entity"]
        if entity in (Service, StaffMember):
            self.queries.append(query)
            params = query.compile().params
            return next(
                (
                    item
                    for item in self.rows[entity]
                    if item.id == params.get("id_1")
                    and item.merchant_id == params.get("merchant_id_1")
                ),
                None,
            )
        return await super().scalar(query)

    async def scalars(self, query):
        self.queries.append(query)
        entity = query.column_descriptions[0]["entity"]
        params = query.compile().params
        values = [
            item
            for item in self.rows[entity]
            if "merchant_id_1" not in params or item.merchant_id == params["merchant_id_1"]
        ]
        if "service_id_1" in params:
            values = [item for item in values if item.service_id == params["service_id_1"]]
        if "id_1" in params:
            identifiers = params["id_1"]
            values = [item for item in values if item.id in identifiers]
        if query.column_descriptions[0]["name"] == "id":
            return [item.id for item in values]
        if entity is ServiceStaff:
            return [item.staff_member_id for item in values]
        return values

    async def execute(self, query):
        if getattr(query, "is_update", False) and query.table.name == "services":
            self.queries.append(query)
            params = query.compile().params
            assert "merchant_id_1" in params
            for item in self.rows[Service]:
                if item.merchant_id == params["merchant_id_1"]:
                    for field in (
                        "allow_cancellations",
                        "cancel_cutoff_hours",
                        "reschedule_cutoff_hours",
                    ):
                        setattr(item, field, params[field])
            return None
        return await super().execute(query)

    def add_all(self, items):
        for item in items:
            self.add(item)


def identity(slug="synthetic-pilot"):
    return {
        "business_name": "Synthetic Pilot",
        "owner_name": "Synthetic Owner",
        "business_vertical": "YOGA_DANCE",
        "phone_number": "9000000001",
        "city": "Chennai",
        "slug": slug,
    }


def first_class():
    return {
        "service": {
            "title": "Demo class",
            "category": "Classes",
            "booking_mode": "BATCH",
            "price": "500",
            "advance_token_amount": "100",
            "max_capacity": 5,
            "is_free_demo": True,
        },
        "classes": [
            {"day_of_week": 1, "start_time": "11:00", "end_time": "12:00", "max_capacity": 5}
        ],
        "teacher_name": "Synthetic Teacher",
    }


async def test_credentials_only_signup_starts_server_trial_and_keeps_draft_private(auth_runtime):
    db = SetupDatabase()
    payload = {
        "email": "new@example.com",
        "password": secrets.token_urlsafe(18),
        "trial_ends_at": "2099-01-01",
    }
    async with client_for_auth(db) as client:
        response = await client.post("/api/v1/auth/signup", json=payload)
        assert response.status_code == 201
        new = db.rows[Merchant][-1]
        assert new.trial_ends_at is None
        assert new.onboarding_status == "profile"
        assert response.json()["merchant"]["onboarding_status"] == "profile"
        assert (await client.get(f"/api/v1/storefront/{new.slug}")).status_code == 404
        assert (await client.post("/api/v1/auth/signup", json=payload)).status_code == 409


async def test_four_screen_setup_resumes_without_duplicate_service_or_teacher(auth_runtime):
    db = SetupDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        headers = {"X-CSRF-Token": nonce}
        result = await client.post("/api/v1/onboarding/identity", json=identity(), headers=headers)
        assert result.status_code == 200
        assert result.json()["merchant"]["onboarding_status"] == "service"
        assert db.merchant.business_type == "FITNESS"
        assert (await client.get("/api/v1/onboarding")).json()["merchant"][
            "onboarding_status"
        ] == "service"
        for _ in range(2):
            result = await client.post(
                "/api/v1/onboarding/first-service", json=first_class(), headers=headers
            )
            assert result.status_code == 200
        assert len(db.rows[Service]) == len(db.rows[StaffMember]) == 1
        assert len(db.rows[BatchSchedule]) == 1
        service = db.rows[Service][0]
        assert service.price == service.advance_token_amount == Decimal("0.00")
        assert db.rows[BatchSchedule][0].staff_member_id == db.rows[StaffMember][0].id
        assert len(db.rows[OperatingHour]) == 7
        assert not next(item for item in db.rows[OperatingHour] if item.day_of_week == 0).is_closed
        for item in db.rows[OperatingHour]:
            if item.day_of_week:
                assert str(item.open_time) == "10:00:00" and str(item.close_time) == "20:00:00"
        assert (await client.get("/api/v1/onboarding")).json()["merchant"][
            "onboarding_status"
        ] == "policy"
        result = await client.post(
            "/api/v1/onboarding/finish", json={"change_cutoff_hours": 48}, headers=headers
        )
        assert result.status_code == 200
        assert db.merchant.onboarding_status == "complete"
        assert service.cancel_cutoff_hours == service.reschedule_cutoff_hours == 48
        assert (
            await client.post(
                "/api/v1/onboarding/identity", json=identity("new-slug"), headers=headers
            )
        ).status_code == 409
        assert db.merchant.slug == "synthetic-pilot"


@pytest.mark.parametrize(
    "vertical,core",
    [
        ("SALON", "SALON"),
        ("BRIDAL_STUDIO", "SALON"),
        ("NAIL_STUDIO", "SALON"),
        ("YOGA_DANCE", "FITNESS"),
        ("BEAUTY_CLINIC", "CLINIC"),
        ("HEALTH_WELLNESS", "CLINIC"),
    ],
)
async def test_six_profiles_preserve_existing_core_enum(auth_runtime, vertical, core):
    db = SetupDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        result = await client.post(
            "/api/v1/onboarding/identity",
            json={**identity(), "business_vertical": vertical},
            headers={"X-CSRF-Token": nonce},
        )
    assert result.status_code == 200
    assert db.merchant.business_type == core
    assert db.merchant.business_vertical == vertical


async def test_credentials_only_signup_starts_server_trial_and_keeps_draft_private(auth_runtime):
    db = SetupDatabase()
    payload = {
        "email": "new@example.com",
        "password": secrets.token_urlsafe(18),
        "trial_ends_at": "2099-01-01",
    }
    async with client_for_auth(db) as client:
        response = await client.post("/api/v1/auth/signup", json=payload)
        assert response.status_code == 201
        new = db.rows[Merchant][-1]
        assert new.trial_ends_at is None
        assert new.onboarding_status == "profile"
        assert response.json()["merchant"]["onboarding_status"] == "profile"
        assert (await client.get(f"/api/v1/storefront/{new.slug}")).status_code == 404
        assert (await client.post("/api/v1/auth/signup", json=payload)).status_code == 409


async def test_four_screen_setup_resumes_without_duplicate_service_or_teacher(auth_runtime):
    db = SetupDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        headers = {"X-CSRF-Token": nonce}
        result = await client.post("/api/v1/onboarding/identity", json=identity(), headers=headers)
        assert result.status_code == 200
        assert result.json()["merchant"]["onboarding_status"] == "service"
        assert db.merchant.business_type == "FITNESS"
        assert (await client.get("/api/v1/onboarding")).json()["merchant"][
            "onboarding_status"
        ] == "service"
        for _ in range(2):
            result = await client.post(
                "/api/v1/onboarding/first-service", json=first_class(), headers=headers
            )
            assert result.status_code == 200
        assert len(db.rows[Service]) == len(db.rows[StaffMember]) == 1
        assert len(db.rows[BatchSchedule]) == 1
        service = db.rows[Service][0]
        assert service.price == service.advance_token_amount == Decimal("0.00")
        assert db.rows[BatchSchedule][0].staff_member_id == db.rows[StaffMember][0].id
        assert len(db.rows[OperatingHour]) == 7
        assert not next(item for item in db.rows[OperatingHour] if item.day_of_week == 0).is_closed
        for item in db.rows[OperatingHour]:
            if item.day_of_week:
                assert str(item.open_time) == "10:00:00" and str(item.close_time) == "20:00:00"
        assert (await client.get("/api/v1/onboarding")).json()["merchant"][
            "onboarding_status"
        ] == "policy"
        result = await client.post(
            "/api/v1/onboarding/finish", json={"change_cutoff_hours": 48}, headers=headers
        )
        assert result.status_code == 200
        assert db.merchant.onboarding_status == "complete"
        assert service.cancel_cutoff_hours == service.reschedule_cutoff_hours == 48
        assert (
            await client.post(
                "/api/v1/onboarding/identity", json=identity("new-slug"), headers=headers
            )
        ).status_code == 409
        assert db.merchant.slug == "synthetic-pilot"


@pytest.mark.parametrize(
    "vertical,core",
    [
        ("SALON", "SALON"),
        ("BRIDAL_STUDIO", "SALON"),
        ("NAIL_STUDIO", "SALON"),
        ("YOGA_DANCE", "FITNESS"),
        ("BEAUTY_CLINIC", "CLINIC"),
        ("HEALTH_WELLNESS", "CLINIC"),
    ],
)
async def test_six_profiles_preserve_existing_core_enum(auth_runtime, vertical, core):
    db = SetupDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        result = await client.post(
            "/api/v1/onboarding/identity",
            json={**identity(), "business_vertical": vertical},
            headers={"X-CSRF-Token": nonce},
        )
    assert result.status_code == 200
    assert db.merchant.business_type == core
    assert db.merchant.business_vertical == vertical


async def test_reserved_and_taken_slug_leave_profile_unchanged(auth_runtime):
    db = SetupDatabase()
    db.rows[Merchant].append(Merchant(id=uuid4(), slug="already-taken", email="other@example.com"))
    original = db.merchant.slug
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        for slug in ("shipping-policy", "refund-policy", "about", "already-taken"):
            result = await client.post(
                "/api/v1/onboarding/identity", json=identity(slug), headers={"X-CSRF-Token": nonce}
            )
            assert result.status_code == 409
    assert db.merchant.slug == original
    assert db.commits == 1


def test_credentials_only_signup_and_server_trial_price_control():
    values = SignupRequest(
        email="new@example.com",
        password=secrets.token_urlsafe(18),
        trial_ends_at="2099-01-01",
        razorpay_plan_id="client-cannot-choose",
    )
    assert values.business_name is None
    assert "trial_ends_at" not in values.model_dump()
    assert "razorpay_plan_id" not in values.model_dump()
    for slug in ("ab", "a" * 31):
        with pytest.raises(ValueError):
            BusinessIdentity(**identity(slug))
    assert is_reserved_slug("shipping-policy") and is_reserved_slug("refund-policy")


def test_first_service_rejects_duplicate_sessions_and_retired_setup_mode():
    payload = first_class()
    with pytest.raises(ValueError):
        FirstService.model_validate({**payload, "classes": payload["classes"] * 2})
    with pytest.raises(ValueError):
        FirstService.model_validate(
            {
                "service": {
                    "title": "Retired",
                    "category": "Services",
                    "booking_mode": "CUSTOM_ORDER",
                    "price": "0",
                    "prep_lead_time_hours": 1,
                }
            }
        )


async def test_sunday_early_class_reopens_only_needed_day_and_keeps_legacy_trial(auth_runtime):
    db = SetupDatabase()
    expiry = db.merchant.trial_ends_at
    async with client_for_auth(db) as client:
        headers = {"X-CSRF-Token": await login(client, db)}
        prefix = "/api/v1/onboarding/"
        assert (
            await client.post(prefix + "identity", json=identity(), headers=headers)
        ).status_code == 200
        data = first_class()
        data["classes"][0].update(day_of_week=0, start_time="06:00", end_time="07:00")
        data["hours"] = {
            "days": [
                {
                    "day_of_week": day,
                    "is_closed": day in {0, 2},
                    "open_time": "10:00",
                    "close_time": "22:00",
                }
                for day in range(7)
            ]
        }
        assert (
            await client.post(prefix + "first-service", json=data, headers=headers)
        ).status_code == 200
        hours = {item.day_of_week: item for item in db.rows[OperatingHour]}
        assert not hours[0].is_closed and str(hours[0].open_time) == "06:00:00"
        assert hours[2].is_closed and str(hours[1].close_time) == "22:00:00"
        response = await client.post(
            prefix + "finish", json={"change_cutoff_hours": 24}, headers=headers
        )
        assert response.status_code == 200
        assert expiry is not None and db.merchant.trial_ends_at == expiry
