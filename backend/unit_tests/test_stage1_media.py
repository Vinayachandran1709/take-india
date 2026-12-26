from io import BytesIO
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from starlette.requests import Request

from app.api.v1.media import bounded_photo_form
from app.core.database import get_db
from app.core.exceptions import AppError
from app.services import media
from app.v1_main import app


def make_photo(format="PNG", size=(32, 16), **options):
    with BytesIO() as result:
        Image.new("RGB", size, (230, 50, 60)).save(result, format, **options)
        return result.getvalue()


def test_image_rotation_downscaling_and_metadata_removal():
    exif = Image.Exif()
    exif[274] = 6
    exif[34853] = {1: "N", 2: (10, 0, 0)}
    fixture = make_photo("JPEG", (1800, 900), exif=exif)
    result = media.encode_image(fixture)
    assert (result.width, result.height) == (800, 1600)
    for raw, size in [(result.large, (800, 1600)), (result.small, (240, 480))]:
        with Image.open(BytesIO(raw)) as image:
            assert image.format == "WEBP" and image.size == size
            assert not image.getexif()
    transparent = BytesIO()
    Image.new("RGBA", (16, 16), (200, 0, 0, 0)).save(transparent, "PNG")
    encoded = media.encode_image(transparent.getvalue())
    with Image.open(BytesIO(encoded.large)) as image:
        assert image.size == (16, 16)
        assert min(image.getpixel((0, 0))) >= 250


@pytest.mark.parametrize("fixture", [b"wrong type", make_photo("GIF"), make_photo()[:20]])
def test_decoded_type_and_broken_photo_are_rejected(fixture):
    with pytest.raises(AppError, match="Choose a JPG") as failure:
        media.encode_image(fixture)
    assert failure.value.code == "INVALID_IMAGE"


def test_image_byte_pixel_and_animation_limits(monkeypatch):
    fixture = make_photo()
    monkeypatch.setattr(media, "MAX_UPLOAD", len(fixture) - 1)
    with pytest.raises(AppError, match="Choose a JPG"):
        media.encode_image(fixture)
    monkeypatch.setattr(media, "MAX_UPLOAD", 100_000)
    monkeypatch.setattr(media, "MAX_PIXELS", 64)
    with pytest.raises(AppError, match="Choose a JPG"):
        media.encode_image(fixture)
    monkeypatch.setattr(media, "MAX_PIXELS", 40_000_000)
    with BytesIO() as raw:
        Image.new("RGB", (4, 4), "red").save(
            raw, "WEBP", save_all=True, append_images=[Image.new("RGB", (4, 4), "blue")],
            duration=50,
        )
        with pytest.raises(AppError, match="Choose a JPG"):
            media.encode_image(raw.getvalue())


async def test_public_proxy_validates_keys_cache_headers_and_storage_errors(monkeypatch):
    merchant = UUID("00000000-0000-4000-8000-000000000001")
    identifier, key, _ = media.photo_keys(merchant)
    valid = f"/api/v1/media/{merchant}/{identifier}-large.webp"
    seen = []
    content = b"synthetic"
    reads = {key: content}

    class Storage:
        def read(self, item, *, head):
            seen.append(item)
            if item not in reads:
                return None
            return media.StoredPhoto(b"" if head else content, len(content), '"synthetic"')

    class Query:
        active = True

        async def scalar(self, statement):
            sql = str(statement)
            assert "media_assets.merchant_id =" in sql
            return identifier if self.active else None

        async def rollback(self):
            return None

    db = Query()

    async def database():
        yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, database)
    monkeypatch.setattr(media, "get_storage", Storage)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        found = await client.get(valid)
        assert found.status_code == 200 and found.content == content
        assert found.headers["content-type"] == "image/webp"
        assert found.headers["x-content-type-options"] == "nosniff"
        assert found.headers["cross-origin-resource-policy"] == "cross-origin"
        assert found.headers["cache-control"] == media.CACHE_CONTROL
        assert (await client.head(valid)).headers["content-length"] == str(len(content))
        assert (await client.get(
            valid, headers={"If-None-Match": found.headers["etag"]}
        )).status_code == 304
        count = len(seen)
        assert (await client.get(f"/api/v1/media/{merchant}/%2E%2E%2Fsecret")).status_code == 404
        assert (await client.get(f"/api/v1/media/{merchant}/bad.webp")).status_code == 404
        malformed = "/api/v1/media/fake/" + valid.rsplit("/", 1)[-1]
        assert (await client.get(malformed)).status_code == 404
        assert len(seen) == count
        missing = await client.get(f"/api/v1/media/{merchant}/{uuid4()}-small.webp")
        assert missing.status_code == 404 and missing.headers["cache-control"] == "no-store"

        db.active = False
        queries = len(seen)
        orphan = await client.get(valid)
        assert orphan.status_code == 404 and len(seen) == queries

        def unavailable():
            raise media.media_unavailable()

        monkeypatch.setattr(media, "get_storage", unavailable)
        failure = await client.get(valid)
        assert failure.status_code == 503 and failure.headers["cache-control"] == "no-store"
        assert failure.json()["error"]["code"] == "MEDIA_UNAVAILABLE"

async def test_multipart_read_stops_at_limit(monkeypatch):
    monkeypatch.setattr(media, "MAX_UPLOAD", 8)
    blocks = iter([
        b'--example\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n\r\n',
        b"a" * (64 * 1024),
    ])
    delivered = 0

    async def receive():
        nonlocal delivered
        delivered += 1
        assert delivered <= 2
        return {"type": "http.request", "body": next(blocks), "more_body": True}

    req = Request({
        "type": "http", "method": "POST",
        "headers": [(b"content-type", b"multipart/form-data; boundary=example")],
    }, receive)
    with pytest.raises(AppError) as exc:
        await bounded_photo_form(req)
    assert exc.value.code == "INVALID_IMAGE" and delivered == 2

def test_storage_operator_checks_configuration_and_refuses_wrong_bucket(monkeypatch, capsys):
    from types import SimpleNamespace

    from app.core import config
    from app.jobs.check_media import main

    settings = SimpleNamespace(
        media_s3_endpoint_url="http://127.0.0.1",
        media_s3_bucket="unit-test-bucket",
        media_s3_access_key_id=True,
        media_s3_secret_access_key=True,
    )
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setenv("TAKE_INDIA_ENV_FILE", "")
    operations = []

    class Storage:
        def put(self, key, content, *, content_type):
            operations.append(("put", key))
            self.content = content

        def read(self, key):
            operations.append(("read", key))
            return SimpleNamespace(content=self.content)

        def delete(self, key):
            operations.append(("delete", key))

    monkeypatch.setattr(media, "get_storage", Storage)
    assert main(["--check-config"]) == 0 and not operations
    assert main(["--round-trip", "--confirm-bucket", "wrong-bucket"]) == 2 and not operations
    assert main(["--round-trip", "--confirm-bucket", settings.media_s3_bucket]) == 0
    assert [operation for operation, _ in operations] == ["put", "read", "delete"]
    assert len({key for _, key in operations}) == 1
    output = capsys.readouterr().out
    assert "MEDIA_ROUND_TRIP=PASS" in output and settings.media_s3_bucket not in output
