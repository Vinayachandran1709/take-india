"""Connect, refresh and disconnect the owner's own Instagram account."""

import base64
import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from sqlalchemy import delete, or_, select, update

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import _jwt_secret
from app.models import (
    InstagramAutoDm,
    InstagramComment,
    InstagramConnection,
    InstagramLogin,
    Merchant,
)
from app.services import meta_api
from app.services.owner_alerts import INSTAGRAM_LOST, queue_owner_alert
from app.services.payments.security import decrypt, encrypt

SCOPES = (
    "instagram_business_basic", "instagram_business_manage_comments",
    "instagram_business_manage_messages",
)
LOGIN_TIME = timedelta(minutes=15)
TOKEN_TIME = timedelta(days=60)
REFRESH_AFTER = timedelta(days=7)
LOGIN_FAILED = "Instagram did not finish the login. Please try again."


def redirect_url():
    return f"{get_settings().public_dashboard_url.rstrip('/')}/dashboard/instagram"


def keyed_hash(*parts):
    return hmac.new(
        _jwt_secret().encode(), "|".join(map(str, parts)).encode(), hashlib.sha256,
    ).hexdigest()


def _signature(nonce, merchant_id):
    return keyed_hash("instagram-login", nonce, merchant_id)


async def start_login(db, merchant, now):
    nonce = secrets.token_urlsafe(24)
    state = f"{nonce}.{_signature(nonce, merchant.id)}"
    await db.execute(delete(InstagramLogin).where(or_(
        InstagramLogin.merchant_id == merchant.id, InstagramLogin.expires_at <= now,
    )))
    db.add(InstagramLogin(
        state_hash=hashlib.sha256(state.encode()).hexdigest(), merchant_id=merchant.id,
        expires_at=now + LOGIN_TIME,
    ))
    await db.commit()
    return "https://www.instagram.com/oauth/authorize?" + urlencode({
        "client_id": get_settings().instagram_app_id, "redirect_uri": redirect_url(),
        "response_type": "code", "scope": ",".join(SCOPES), "state": state,
    })


async def _use_state(db, merchant, state, now):
    """Take the login away first, so the same address can never be used again."""
    nonce, _, signature = state.partition(".")
    if not hmac.compare_digest(signature.encode(), _signature(nonce, merchant.id).encode()):
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)
    found = await db.scalar(delete(InstagramLogin).where(
        InstagramLogin.state_hash == hashlib.sha256(state.encode()).hexdigest(),
        InstagramLogin.merchant_id == merchant.id, InstagramLogin.expires_at > now,
    ).returning(InstagramLogin.merchant_id))
    await db.commit()
    if found is None:
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)


def _first(data):
    """Meta documents one object, and one object inside a list."""
    inner = data.get("data")
    if isinstance(inner, list) and inner and isinstance(inner[0], dict):
        return inner[0]
    return inner if isinstance(inner, dict) else data


async def _tokens(code):
    settings = get_settings()
    secret = settings.instagram_app_secret.get_secret_value()
    answer = await meta_api.call("POST", "https://api.instagram.com/oauth/access_token", data={
        "client_id": settings.instagram_app_id, "client_secret": secret,
        "grant_type": "authorization_code", "redirect_uri": redirect_url(),
        "code": code.removesuffix("#_"),
    })
    short = _first(answer.data) if answer.ok else {}
    if not short.get("access_token"):
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)
    given = short.get("permissions")
    if isinstance(given, str):
        given = given.split(",")
    if isinstance(given, list) and not set(SCOPES) <= {str(item).strip() for item in given}:
        raise AppError(
            "INSTAGRAM_PERMISSIONS",
            "Please connect again and keep all three permissions switched on.", 400,
        )
    answer = await meta_api.call("GET", "https://graph.instagram.com/access_token", params={
        "grant_type": "ig_exchange_token", "client_secret": secret,
        "access_token": short["access_token"],
    })
    if not answer.ok or not answer.data.get("access_token"):
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)
    return answer.data


def token_end(data, now):
    seconds = meta_api.number(data.get("expires_in"))
    return now + (timedelta(seconds=seconds) if seconds and seconds > 0 else TOKEN_TIME)


async def subscribe(account_id, token):
    """Ask Meta for new comments. The backup check works without it."""
    return await meta_api.call(
        "POST", f"{meta_api.INSTAGRAM}/{account_id}/subscribed_apps", token=token,
        params={"subscribed_fields": "comments"},
    )


async def finish_login(db, merchant, code, state, now):
    await _use_state(db, merchant, state, now)
    data = await _tokens(code)
    token = data["access_token"]
    answer = await meta_api.call("GET", f"{meta_api.INSTAGRAM}/me", token=token, params={
        "fields": "id,user_id,username,account_type",
    })
    profile = _first(answer.data) if answer.ok else {}
    kind = str(profile.get("account_type", "")).upper()
    if kind == "PERSONAL":
        raise AppError("INSTAGRAM_PERSONAL", "This is a personal Instagram account.", 409)
    account_id = str(profile.get("user_id") or "")
    if not account_id.isdecimal() or len(account_id) > 40:
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)
    await subscribe(account_id, token)

    await db.scalar(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update(
        key_share=True))
    taken = await db.scalar(select(InstagramConnection.merchant_id).where(
        InstagramConnection.account_id == account_id,
        InstagramConnection.merchant_id != merchant.id,
    ))
    if taken:
        raise AppError(
            "INSTAGRAM_IN_USE", "This Instagram account is connected to another business.", 409,
        )
    connection = await own_connection(db, merchant.id, lock=True)
    if connection is None:
        connection = InstagramConnection(merchant_id=merchant.id, created_at=now)
        db.add(connection)
    elif connection.account_id != account_id:
        # A choice for one post belongs to the old account.
        await db.execute(update(InstagramAutoDm).where(
            InstagramAutoDm.merchant_id == merchant.id, InstagramAutoDm.media_id.is_not(None),
        ).values(is_active=False))
    connection.account_id = account_id
    connection.app_user_id = str(profile.get("id") or "")[:40] or None
    connection.username = str(profile.get("username") or "")[:60] or None
    connection.token_encrypted = encrypt(token)
    connection.token_expires_at, connection.token_refreshed_at = token_end(data, now), now
    connection.status, connection.checked_at = "CONNECTED", None
    await db.execute(update(InstagramAutoDm).where(
        InstagramAutoDm.merchant_id == merchant.id,
    ).values(active_since=now))
    await db.commit()
    return connection


async def own_connection(db, merchant_id, *, lock=False):
    query = select(InstagramConnection).where(InstagramConnection.merchant_id == merchant_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(query)


async def _drop_waiting(db, merchant_id):
    await db.execute(update(InstagramComment).where(
        InstagramComment.merchant_id == merchant_id, InstagramComment.status == "QUEUED",
    ).values(status="SKIPPED", error_code="disconnected", next_attempt_at=None))
    await db.execute(update(InstagramComment).where(
        InstagramComment.merchant_id == merchant_id, InstagramComment.reply_status == "QUEUED",
    ).values(reply_status="FAILED", error_code="disconnected", next_attempt_at=None))


async def disconnect(db, merchant):
    """The owner's own choice. The token is removed and the auto DMs are kept."""
    connection = await own_connection(db, merchant.id, lock=True)
    if connection is None:
        return
    account_id, saved = connection.account_id, connection.token_encrypted
    await db.delete(connection)
    await _drop_waiting(db, merchant.id)
    await db.commit()
    if saved:
        await meta_api.call(
            "DELETE", f"{meta_api.INSTAGRAM}/{account_id}/subscribed_apps", token=decrypt(saved),
        )


async def lose_connection(db, connection, now):
    """The access ended outside typein. The caller holds the row lock and commits."""
    if connection.status == "RECONNECT":
        return None
    connected_at = connection.token_refreshed_at
    connection.status, connection.token_encrypted = "RECONNECT", None
    connection.token_expires_at = connection.token_refreshed_at = None
    await _drop_waiting(db, connection.merchant_id)
    merchant = await db.get(Merchant, connection.merchant_id)
    return await queue_owner_alert(
        db, merchant, INSTAGRAM_LOST, f"instagram:{connection.id}:{connected_at}", now,
        "/dashboard/instagram", "Instagram page",
        email_prefix="Instagram is not connected any more, so no DMs are sent. "
                     "Please connect it again.",
    )


async def refresh_tokens(make_session, now):
    """Renew each access weekly. It would end after 60 days."""
    result = {"refreshed": 0, "lost": 0}
    async with make_session() as db:
        ids = list(await db.scalars(select(InstagramConnection.id).where(
            InstagramConnection.status == "CONNECTED",
            or_(InstagramConnection.token_refreshed_at <= now - REFRESH_AFTER,
                InstagramConnection.token_expires_at <= now),
        ).order_by(InstagramConnection.token_expires_at).limit(100)))
    for identifier in ids:
        async with make_session() as db, db.begin():
            connection = await db.scalar(select(InstagramConnection).where(
                InstagramConnection.id == identifier, InstagramConnection.status == "CONNECTED",
            ).with_for_update(skip_locked=True))
            if connection is None:
                continue
            token = decrypt(connection.token_encrypted)
            answer = await meta_api.call(
                "GET", "https://graph.instagram.com/refresh_access_token",
                params={"grant_type": "ig_refresh_token", "access_token": token},
            )
            if answer.ok and answer.data.get("access_token"):
                token = answer.data["access_token"]
                connection.token_encrypted = encrypt(token)
                connection.token_expires_at = token_end(answer.data, now)
                connection.token_refreshed_at = now
                result["refreshed"] += 1
                await subscribe(connection.account_id, token)
            elif answer.token_ended or connection.token_expires_at <= now:
                await lose_connection(db, connection, now)
                result["lost"] += 1
    return result


def signed_user(value, secrets_):
    """The Instagram user in Meta's signed_request, or None when the signature is wrong."""
    signature, _, payload = value.partition(".")
    try:
        given = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, UnicodeError):
        return None
    wanted = [hmac.new(key.encode(), payload.encode(), hashlib.sha256) for key in secrets_]
    if not isinstance(data, dict) or not any(
        hmac.compare_digest(given, item.digest()) for item in wanted
    ):
        return None
    return str(data["user_id"]) if data.get("user_id") else None


async def connection_of_user(db, user_id):
    return await db.scalar(select(InstagramConnection).where(or_(
        InstagramConnection.app_user_id == user_id, InstagramConnection.account_id == user_id,
    )).with_for_update())


async def delete_data(db, connection):
    """Everything that typein keeps from this Instagram account. The caller commits."""
    for model in (InstagramComment, InstagramAutoDm):
        await db.execute(delete(model).where(model.merchant_id == connection.merchant_id))
    await db.delete(connection)
