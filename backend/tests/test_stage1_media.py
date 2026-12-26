"""Photo limits and cleanup using fake storage and the disposable database."""
import asyncio
from io import BytesIO

from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import DatabaseSession, get_current_merchant
from app.models import MediaAsset, Merchant
from app.services import media
from app.v1_main import app
from tests.helpers import merchant, service
from tests.test_vertical_workflows import v1_client as v1_client


class FakeStorage:
    def __init__(self):
        self.keys = {}

    def put(self, key, body):
        self.keys[key] = body

    def delete(self, key):
        self.keys.pop(key, None)


def photo():
    with BytesIO() as body:
        Image.new("RGB", (10, 5), "brown").save(body, "PNG")
        return {"file": ("synthetic.jpg", body.getvalue(), "image/jpeg")}


async def test_photo_limit_tenant_profile_link_and_reorder(v1_client, db, monkeypatch):
    owner = await merchant(db)
    own = await service(db, owner.id, advance="0")
    other = await merchant(db, slug="another-photo-tenant", email="another@example.test")
    other_service = await service(db, other.id, advance="0")
    await db.commit()
    storage = FakeStorage()
    monkeypatch.setattr(media, "get_storage", lambda: storage)
    owner_id = owner.id

    async def current(session: DatabaseSession):
        return await session.get(Merchant, owner_id)

    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, current)
    path = "/api/v1/merchants/me/media"

    async def upload(offering):
        return await v1_client.post(path, data={
            "purpose": "SERVICE", "service_id": str(offering.id),
        }, files=photo())

    assert (await upload(other_service)).status_code == 404
    assert not storage.keys
    for _ in range(3):
        assert (await upload(own)).status_code == 201
    responses = await asyncio.gather(upload(own), upload(own))
    assert sorted(item.status_code for item in responses) == [201, 409]
    assert next(item for item in responses if item.status_code == 409).json()[
        "error"
    ]["code"] == "PHOTO_LIMIT"
    assert len(storage.keys) == 8

    photos = (await v1_client.get(path)).json()
    ids = [item["id"] for item in reversed(photos)]
    ordered = await v1_client.put(
        f"/api/v1/merchants/me/services/{own.id}/photos/order", json={"ids": ids},
    )
    assert ordered.status_code == 200 and [item["id"] for item in ordered.json()] == ids

    logo = await v1_client.post(path, data={"purpose": "LOGO"}, files=photo())
    cover = await v1_client.post(path, data={"purpose": "COVER"}, files=photo())
    assert logo.status_code == cover.status_code == 201
    profile = await v1_client.patch("/api/v1/merchant/me", json={"address": "New address"})
    assert profile.status_code == 200 and profile.json()["logo_url"] == logo.json()["url"]
    assert profile.json()["cover_image_url"] == cover.json()["url"]
    replaced = await v1_client.patch(
        "/api/v1/merchant/me", json={"logo_url": "https://example.test/other.png"},
    )
    assert replaced.status_code == 200 and len(storage.keys) == 10
    assert (await v1_client.delete(path + "/" + cover.json()["id"])).status_code == 204
    after = await v1_client.get("/api/v1/merchant/me")
    assert after.json()["cover_image_url"] is None and len(storage.keys) == 8


async def test_media_rolls_back_and_removes_both_new_objects(v1_client, db, monkeypatch):
    owner = await merchant(db)
    await db.commit()
    storage = FakeStorage()
    monkeypatch.setattr(media, "get_storage", lambda: storage)
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)

    async def fail_commit(_self):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(AsyncSession, "commit", fail_commit)
    response = await v1_client.post(
        "/api/v1/merchants/me/media", data={"purpose": "COVER"}, files=photo(),
    )
    assert response.status_code == 500 and not storage.keys
    assert not list(await db.scalars(select(MediaAsset.id)))
