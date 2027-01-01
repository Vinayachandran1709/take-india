"""Connect, check and disconnect the owner's own Instagram account.

Meta calls this way "Instagram API with Unified Login". It is the only one for a new app: the
owner logs in with Instagram or Facebook and shares an account, and typein gets one access of its
own that does not belong to a person."""

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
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

SCOPES = {"instagram_basic", "instagram_manage_comments", "instagram_manage_messages"}
LOGIN_TIME = timedelta(minutes=15)
CHECK_AFTER = timedelta(days=7)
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
    # Without prompt=login Meta can skip the choice between Instagram and Facebook.
    return f"https://www.facebook.com/{meta_api.VERSION}/dialog/oauth?" + urlencode({
        "client_id": get_settings().instagram_app_id,
        "config_id": get_settings().instagram_login_config_id, "redirect_uri": redirect_url(),
        "response_type": "code", "override_default_response_type": "true", "prompt": "login",
        "state": state,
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


async def _new_access(code):
    """The access, when it ends (None: it does not end) and Meta's number for its holder."""
    settings = get_settings()
    secret = settings.instagram_app_secret.get_secret_value()
    answer = await meta_api.call("GET", f"{meta_api.FACEBOOK}/oauth/access_token", params={
        "client_id": settings.instagram_app_id, "client_secret": secret,
        "redirect_uri": redirect_url(), "code": code,
    })
    token = answer.data.get("access_token") if answer.ok else None
    if not token:
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)
    answer = await meta_api.call(
        "GET", f"{meta_api.FACEBOOK}/debug_token", params={"input_token": token},
        token=f"{settings.instagram_app_id}|{secret}",
    )
    about = answer.data.get("data") if answer.ok else None
    if not isinstance(about, dict) or not about.get("is_valid"):
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)
    if not SCOPES <= {str(item) for item in about.get("scopes") or []}:
        raise AppError(
            "INSTAGRAM_PERMISSIONS",
            "Please connect again and keep all three permissions switched on.", 400,
        )
    seconds = meta_api.number(about.get("expires_at"))
    ends_at = datetime.fromtimestamp(seconds, UTC) if seconds and seconds > 0 else None
    return token, ends_at, str(about.get("user_id") or "")[:40] or None


async def shared_accounts(token):
    """The Instagram accounts that the owner shared with typein, as number and username."""
    answer = await meta_api.call(
        "GET", f"{meta_api.FACEBOOK}/me/assigned_instagram_accounts", token=token,
        params={"fields": "id,username", "limit": 100},
    )
    rows = answer.data.get("data") if answer.ok else None
    return answer, {
        str(item["id"]): str(item.get("username") or "")[:60] or None
        for item in rows or [] if isinstance(item, dict)
        and str(item.get("id", "")).isdecimal() and len(str(item["id"])) <= 40
    }


def _choose(shared, taken, current):
    """Keep the connected account. Else take the only one that no other business uses."""
    if not shared:
        raise AppError("INSTAGRAM_NONE", "No Instagram account was shared with typein.", 409)
    if current in shared:
        return current
    free = shared.keys() - taken
    if not free:
        raise AppError(
            "INSTAGRAM_IN_USE", "This Instagram account is connected to another business.", 409,
        )
    if len(free) > 1:
        raise AppError(
            "INSTAGRAM_SEVERAL",
            "You shared more than one Instagram account. Please connect again and choose only "
            "the account of this business.", 409,
        )
    return free.pop()


async def subscribe(account_id, token):
    """Ask Meta for new comments. The backup check works without it."""
    return await meta_api.call(
        "POST", f"{meta_api.FACEBOOK}/{account_id}/subscribed_apps", token=token,
        params={"subscribed_fields": "comments"},
    )


async def finish_login(db, merchant, code, state, now):
    await _use_state(db, merchant, state, now)
    token, ends_at, holder = await _new_access(code)
    answer, shared = await shared_accounts(token)
    if not answer.ok:
        raise AppError("INSTAGRAM_LOGIN", LOGIN_FAILED, 400)

    await db.scalar(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update(
        key_share=True))
    connection = await own_connection(db, merchant.id, lock=True)
    taken = set(await db.scalars(select(InstagramConnection.account_id).where(
        InstagramConnection.account_id.in_(shared),
        InstagramConnection.merchant_id != merchant.id,
    )))
    account_id = _choose(shared, taken, connection.account_id if connection else None)
    if connection is None:
        connection = InstagramConnection(merchant_id=merchant.id, created_at=now)
        db.add(connection)
    elif connection.account_id != account_id:
        # A choice for one post belongs to the old account.
        await db.execute(update(InstagramAutoDm).where(
            InstagramAutoDm.merchant_id == merchant.id, InstagramAutoDm.media_id.is_not(None),
        ).values(is_active=False))
    connection.account_id, connection.username = account_id, shared[account_id]
    connection.app_user_id = holder
    connection.token_encrypted = encrypt(token)
    connection.token_expires_at, connection.token_refreshed_at = ends_at, now
    connection.status, connection.checked_at = "CONNECTED", None
    await db.execute(update(InstagramAutoDm).where(
        InstagramAutoDm.merchant_id == merchant.id,
    ).values(active_since=now))
    await db.commit()
    await subscribe(account_id, token)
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
            "DELETE", f"{meta_api.FACEBOOK}/{account_id}/subscribed_apps", token=decrypt(saved),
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


async def check_access(make_session, now):
    """Once a week: is the account still shared with typein? It also asks for comments again."""
    result = {"checked": 0, "lost": 0}
    async with make_session() as db:
        ids = list(await db.scalars(select(InstagramConnection.id).where(
            InstagramConnection.status == "CONNECTED",
            or_(InstagramConnection.token_refreshed_at <= now - CHECK_AFTER,
                InstagramConnection.token_expires_at <= now),
        ).order_by(InstagramConnection.token_refreshed_at).limit(100)))
    for identifier in ids:
        async with make_session() as db, db.begin():
            connection = await db.scalar(select(InstagramConnection).where(
                InstagramConnection.id == identifier, InstagramConnection.status == "CONNECTED",
            ).with_for_update(skip_locked=True))
            if connection is None:
                continue
            token, ends_at = decrypt(connection.token_encrypted), connection.token_expires_at
            answer, shared = await shared_accounts(token)
            if answer.token_ended or (ends_at and ends_at <= now) or (
                answer.ok and connection.account_id not in shared
            ):
                await lose_connection(db, connection, now)
                result["lost"] += 1
            elif answer.ok:
                connection.username = shared[connection.account_id]
                connection.token_refreshed_at = now
                result["checked"] += 1
                await subscribe(connection.account_id, token)
    return result


def signed_user(value, secret):
    """The Instagram user in Meta's signed_request, or None when the signature is wrong."""
    signature, _, payload = value.partition(".")
    try:
        given = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, UnicodeError):
        return None
    wanted = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest()
    if not isinstance(data, dict) or not hmac.compare_digest(given, wanted):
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
