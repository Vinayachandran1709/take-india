import re
from datetime import timedelta
from uuid import UUID

from fastapi.routing import APIRoute
from sqlalchemy import select

from app.api.dependencies import get_clock, get_current_merchant
from app.core.auth_limits import AuthRateLimiter
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models import Merchant
from app.services.settings_pin import OPEN_ROUTES, PROTECTED_ROUTES
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.test_vertical_workflows import v1_client as v1_client

ROOT = "/api/v1"
PLACEHOLDER = "00000000-0000-4000-8000-000000000004"


def has_owner(dependant):
    return (dependant.call is get_current_merchant
            or any(has_owner(child) for child in dependant.dependencies))


async def test_settings_pin_routes_and_permissions(v1_client, db, monkeypatch):
    from app.core import auth_limits

    monkeypatch.setattr(auth_limits, "limiter", AuthRateLimiter())
    mounted = set()
    for route in app.routes:
        for child in getattr(getattr(route, "original_router", None), "routes", [route]):
            if isinstance(child, APIRoute) and has_owner(child.dependant):
                pattern = child.path.removeprefix(ROOT)
                mounted.update(f"{method} {pattern}" for method in child.methods)
    assert not OPEN_ROUTES & PROTECTED_ROUTES
    assert mounted == OPEN_ROUTES | PROTECTED_ROUTES

    signup = await v1_client.post(ROOT + "/auth/signup", json={
        "business_name": "Synthetic PIN studio", "slug": "pin-studio-test",
        "business_type": "SALON",
        "owner_name": "Synthetic owner", "phone_number": "9876543210",
        "email": "pin-studio@example.com", "password": "Test-account-password-14",
    })
    assert signup.status_code == 201, signup.json()
    signup_body = signup.json()
    first = {"Authorization": "Bearer " + signup_body["access_token"]}
    identifier = UUID(signup_body["merchant"]["id"])
    v1_client.cookies.clear()
    login = await v1_client.post(ROOT + "/auth/login", json={
        "email": "pin-studio@example.com", "password": "Test-account-password-14",
    })
    assert login.status_code == 200
    second = {"Authorization": "Bearer " + login.json()["access_token"]}
    rejected = await v1_client.post(ROOT + "/auth/pin/lock")
    assert rejected.json()["error"]["code"] == "CSRF_REJECTED"

    weak = await v1_client.put(ROOT + "/auth/pin", headers=first, json={
        "pin": "1234", "password": "Test-account-password-14",
    })
    assert weak.json()["error"]["code"] == "INVALID_PIN"
    assert (await v1_client.put(ROOT + "/auth/pin", headers=first, json={
        "pin": "7862", "password": "Test-account-password-14",
    })).json() == {"configured": True}
    assert (await v1_client.get(ROOT + "/merchant/me", headers=first)).status_code == 200
    identity = await v1_client.get(ROOT + "/auth/me", headers=second)
    assert identity.json()["settings_pin_set"] is True and identity.json()["upi_id"] is None
    for route in sorted(PROTECTED_ROUTES):
        method, path = route.split(maxsplit=1)
        reply = await v1_client.request(method, ROOT + re.sub(r"\{[^}]+\}", PLACEHOLDER, path),
                                        headers=second, json={})
        assert reply.status_code == 403, (route, reply.status_code)
        assert reply.json()["error"]["code"] == "PIN_REQUIRED", route

    options = await v1_client.get(ROOT + "/merchants/me/quick-services", headers=second)
    assert options.status_code == 200
    assert options.headers["cache-control"] == "no-store"
    for index in range(5):
        denied = await v1_client.post(ROOT + "/auth/pin/unlock", headers=[first, second][index % 2],
                                       json={"pin": "6453"})
        assert denied.json()["error"]["code"] == ("PIN_LOCKED" if index == 4 else "PIN_INCORRECT")
    assert (await v1_client.get(ROOT + "/merchant/me", headers=first)).status_code == 403
    locked = await v1_client.post(ROOT + "/auth/pin/unlock", headers=second, json={"pin": "7862"})
    assert locked.json()["error"]["code"] == "PIN_LOCKED"
    old_client = {"Authorization": "Bearer " + create_access_token(identifier, lambda: FIXED_NOW)}
    legacy = await v1_client.post(
        ROOT + "/auth/pin/unlock", headers=old_client, json={"pin": "7862"},
    )
    assert legacy.json()["error"]["code"] == "PIN_REQUIRED"
    first_cookie = {
        "Origin": get_settings().cors_origins[0], "X-CSRF-Token": login.json()["csrf_token"],
    }
    recovered = await v1_client.post(ROOT + "/auth/pin/recover", headers=first_cookie, json={
        "password": "Test-account-password-14",
    })
    assert recovered.status_code == 200, recovered.json().get("error", {}).get("code")
    clock = FIXED_NOW + timedelta(minutes=14)
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: clock)
    assert (await v1_client.get(ROOT + "/merchant/me")).status_code == 200
    clock = FIXED_NOW + timedelta(minutes=16)
    assert (await v1_client.get(ROOT + "/merchant/me")).status_code == 200
    assert (await v1_client.post(ROOT + "/auth/pin/lock", headers=first_cookie)).status_code == 204
    assert (await v1_client.get(ROOT + "/merchant/me")).status_code == 403
    owner = await db.scalar(select(Merchant).where(Merchant.id == identifier))
    assert len(owner.settings_pin_hash) > 4
    assert owner.settings_pin_failures == 0
    assert owner.settings_pin_locked_until is None

def test_workshop_creation_requires_owner_pin():
    assert "POST /merchants/me/classes/workshops" in PROTECTED_ROUTES
