"""Private image storage, credentials stay on the API server."""

import logging
import re
from dataclasses import dataclass
from io import BytesIO
from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import MediaAsset

MAX_UPLOAD = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
CACHE_CONTROL = "public, max-age=31536000, immutable"
UNAVAILABLE = "Photo upload is not ready yet. You can use an image link for now."
INVALID = "Choose a JPG, PNG or WebP photo under 10 MB."
FILE_NAME = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-(?:large|small)\.webp")
MEDIA_FIELDS = {"LOGO": "logo_url", "COVER": "cover_image_url"}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EncodedImage:
    large: bytes
    small: bytes
    width: int
    height: int


@dataclass(frozen=True)
class StoredPhoto:
    content: bytes
    length: int
    etag: str | None


def media_unavailable():
    return AppError("MEDIA_UNAVAILABLE", UNAVAILABLE, 503)


def invalid_image():
    return AppError("INVALID_IMAGE", INVALID, 400)


def media_config(settings):
    return {
        key: bool(getattr(settings, "media_s3_" + key))
        for key in ("endpoint_url", "bucket", "access_key_id", "secret_access_key")
    }


def encode_image(raw):
    from PIL import Image, ImageOps

    if not raw or len(raw) > MAX_UPLOAD:
        raise invalid_image()
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > MAX_PIXELS or getattr(source, "is_animated", False):
                raise invalid_image()
            source.verify()
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
            source.load()
            rotated = ImageOps.exif_transpose(source)
            rgba = rotated.convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
        variants = []
        for edge, quality in ((1600, 82), (480, 78)):
            resized = clean.copy()
            resized.thumbnail((edge, edge), Image.Resampling.LANCZOS)
            with BytesIO() as output:
                resized.save(output, "WEBP", quality=quality)
                variants.append(output.getvalue())
            if edge == 1600:
                width, height = resized.size
        return EncodedImage(*variants, width, height)
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise invalid_image() from exc


class Storage:
    def __init__(self, client, bucket):
        self.client = client
        self.bucket = bucket

    def put(self, key, content, *, content_type="image/webp"):
        self.client.put_object(
            Bucket=self.bucket, Key=key, Body=content,
            ContentType=content_type, CacheControl=CACHE_CONTROL,
        )

    def read(self, key, *, head=False):
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            if head:
                result = self.client.head_object(Bucket=self.bucket, Key=key)
                return StoredPhoto(b"", result["ContentLength"], result.get("ETag"))
            result = self.client.get_object(Bucket=self.bucket, Key=key)
            body = result["Body"]
            try:
                content = body.read(MAX_UPLOAD + 1)
            finally:
                body.close()
            if len(content) > MAX_UPLOAD:
                raise media_unavailable()
            return StoredPhoto(content, len(content), result.get("ETag"))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "NotFound", "404"}:
                return None
            raise media_unavailable() from exc
        except (BotoCoreError, OSError) as exc:
            raise media_unavailable() from exc

    def delete(self, key):
        self.client.delete_object(Bucket=self.bucket, Key=key)


def get_storage():
    import boto3
    from botocore.config import Config

    settings = get_settings()
    if not all(media_config(settings).values()):
        raise media_unavailable()
    try:
        client = boto3.client(
            "s3",
            region_name="auto",
            endpoint_url=settings.media_s3_endpoint_url,
            aws_access_key_id=settings.media_s3_access_key_id.get_secret_value(),
            aws_secret_access_key=settings.media_s3_secret_access_key.get_secret_value(),
            config=Config(
                signature_version="s3v4", connect_timeout=5, read_timeout=5,
                retries={"total_max_attempts": 1},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )
    except Exception as exc:
        raise media_unavailable() from exc
    return Storage(client, settings.media_s3_bucket)


def photo_address(merchant_id, asset_id, version):
    settings = get_settings()
    base = settings.media_public_base_url or settings.public_api_url.rstrip("/") + "/api/v1/media"
    return f"{base.rstrip('/')}/{merchant_id}/{asset_id}-{version}.webp"


def photo_keys(merchant_id, asset_id=None):
    asset_id = asset_id or uuid4()
    prefix = f"m/{merchant_id}/{asset_id}"
    return asset_id, prefix + "-large.webp", prefix + "-small.webp"


def checked_public_key(merchant_id, file_name):
    try:
        identifier = UUID(merchant_id)
    except ValueError:
        return None
    if str(identifier) != merchant_id or not FILE_NAME.fullmatch(file_name):
        return None
    return f"m/{identifier}/{file_name}"


def delete_objects(keys, storage=None):
    if not keys:
        return 0
    if storage is None:
        try:
            storage = get_storage()
        except AppError:
            logger.warning("Photo cleanup storage unavailable")
            return len(keys)
    failed = 0
    for key in keys:
        try:
            storage.delete(key)
        except Exception:
            failed += 1
            logger.warning("Photo cleanup failed")
    return failed


def asset_keys(assets):
    return [key for asset in assets for key in (asset.object_key, asset.thumb_key)]


async def service_photos(db, merchant_id, service_ids):
    if not service_ids:
        return {}
    rows = await db.scalars(
        select(MediaAsset)
        .where(
            MediaAsset.merchant_id == merchant_id, MediaAsset.purpose == "SERVICE",
            MediaAsset.service_id.in_(service_ids),
        )
        .order_by(MediaAsset.sort_order, MediaAsset.created_at, MediaAsset.id)
    )
    photos = {}
    for asset in rows:
        photos.setdefault(asset.service_id, []).append(asset)
    return photos


async def detach_replaced_profile_media(db, merchant, values):
    purposes = [
        purpose for purpose, field in MEDIA_FIELDS.items()
        if field in values and values[field] != getattr(merchant, field)
    ]
    if not purposes:
        return []
    stored = list(await db.scalars(select(MediaAsset).where(
        MediaAsset.merchant_id == merchant.id, MediaAsset.purpose.in_(purposes)
    )))
    for item in stored:
        await db.delete(item)
    return asset_keys(stored)
