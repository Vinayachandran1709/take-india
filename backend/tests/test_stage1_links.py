"""Alias namespace and opaque management link resets on the disposable database."""

import asyncio
import hashlib

from sqlalchemy import select

from app.api.dependencies import DatabaseSession, get_clock, get_current_merchant
from app.core import auth_limits
from app.models import Booking, BookingManagementLink, Merchant, MerchantSlugAlias
from app.v1_main import app
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client


async def test_store_slug_alias_is_reserved_and_original_slug_can_be_reclaimed(v1_client, db,
                                                                                monkeypatch):
    first = await merchant(db, slug="first-address", email="first@example.com")
    second = await merchant(db, slug="second-address", email="second@example.com")
    await db.commit()
    current = first.id

    async def owner(session: DatabaseSession):
        return await session.get(Merchant, current)

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, owner)
    path = "/api/v1/merchant/me"
    changed = await v1_client.patch(path, json={"slug": "updated-address"})
    assert changed.status_code == 200
    old = await v1_client.get("/api/v1/storefront/first-address")
    assert old.status_code == 200 and old.json()["merchant"]["slug"] == "updated-address"
    check = await v1_client.get("/api/v1/auth/slug-available?slug=first-address")
    assert check.json() == {"available": False}

    current = second.id
    assert (await v1_client.patch(path, json={"slug": "first-address"})).status_code == 409
    current = first.id
    assert (await v1_client.patch(path, json={"slug": "first-address"})).status_code == 200
    assert (await v1_client.get("/api/v1/storefront/updated-address")).json()["merchant"][
        "slug"
    ] == "first-address"
    aliases = list(await db.scalars(select(MerchantSlugAlias.slug)))
    assert aliases == ["updated-address"]


async def test_two_signups_cannot_take_one_store_address(v1_client, monkeypatch):
    monkeypatch.setattr(auth_limits, "limiter", auth_limits.AuthRateLimiter())
    async def signup(name):
        return await v1_client.post("/api/v1/auth/signup", json={
            "email": name + "@example.com", "password": "synthetic-password",
            "slug": "one-store-address", "business_type": "SALON",
            "business_name": "Synthetic signing tenant", "owner_name": "Synthetic Owner",
            "phone_number": "9000000001",
        })

    results = await asyncio.gather(signup("one"), signup("two"))
    accepted, rejected = sorted(response.status_code for response in results)
    assert accepted == 201
    assert rejected == 409


async def test_private_link_replacement_revokes_original_and_earlier_additional_links(
    v1_client, db, monkeypatch,
):
    owner, booking = await fixture(db)
    other = await merchant(db, slug="private-link-other", email="private-link-other@example.com")
    old_token = "a" * 43
    booking.management_token_hash = hashlib.sha256(old_token.encode()).hexdigest()
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: NOW)
    current = owner
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: current)
    path = f"/api/v1/merchants/me/bookings/{booking.id}/manage-link"
    manage = "/api/v1/manage/"
    generated = await v1_client.post(path)
    assert generated.status_code == 200
    earlier = generated.json()["url"].rsplit("/", 1)[-1]
    current = other
    assert (await v1_client.post(path + "/reset")).status_code == 404
    for token in (old_token, earlier):
        assert (await v1_client.get(manage + token)).status_code == 200
    current = owner
    reset = await v1_client.post(path + "/reset")
    assert reset.status_code == 200
    assert reset.headers["cache-control"] == "no-store"
    for token in (old_token, earlier):
        assert (await v1_client.get(manage + token)).status_code == 404
    replacement = reset.json()["url"].rsplit("/", 1)[-1]
    assert (await v1_client.get(manage + replacement)).status_code == 200
    await db.refresh(booking)
    assert booking.management_token_hash is None
    assert (await db.scalar(select(BookingManagementLink.token_hash))) == hashlib.sha256(
        replacement.encode()
    ).hexdigest()
    assert (await db.scalar(select(Booking.id))) == booking.id
