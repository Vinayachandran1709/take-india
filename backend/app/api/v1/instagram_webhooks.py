"""Meta's calls about Instagram: comments, removed access and data deletion."""

import hashlib
import hmac
import json
import re
import secrets
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.api.dependencies import CurrentClock, DatabaseSession
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import InstagramConnection, Merchant
from app.services.instagram_account import (
    connection_of_user,
    delete_data,
    keyed_hash,
    lose_connection,
    signed_user,
)
from app.services.instagram_dms import (
    answers_allowed,
    lock_connection,
    send_comment,
    take_comment,
    webhook_comment,
)
from app.services.owner_alerts import deliver_owner_alert

router = APIRouter(prefix="/webhooks/instagram", tags=["instagram webhook"])
MAX_BODY = 3_200_000


def app_secret():
    """Meta signs with the App secret of the Instagram app. The WhatsApp app never signs here."""
    secret = get_settings().instagram_app_secret
    if secret is None or not secret.get_secret_value():
        raise AppError("INSTAGRAM_UNAVAILABLE", "Webhook is not configured", 503)
    return secret.get_secret_value()


@router.get("")
async def verify_webhook(
    mode: Annotated[str, Query(alias="hub.mode")] = "",
    token: Annotated[str, Query(alias="hub.verify_token")] = "",
    challenge: Annotated[str, Query(alias="hub.challenge", max_length=256)] = "",
):
    wanted = get_settings().instagram_webhook_verify_token
    if mode != "subscribe" or not challenge or not token or wanted is None or not (
        hmac.compare_digest(token.encode(), wanted.get_secret_value().encode())
    ):
        raise AppError("WEBHOOK_INVALID", "Webhook verification failed", 403)
    return PlainTextResponse(challenge)


@router.post("")
async def receive_comments(
    request: Request, db: DatabaseSession, clock: CurrentClock, background_tasks: BackgroundTasks,
):
    secret = app_secret()
    raw = bytearray()
    async for part in request.stream():
        raw.extend(part)
        if len(raw) > MAX_BODY:
            raise AppError("WEBHOOK_INVALID", "Webhook body too large", 413)
    wanted = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(
        request.headers.get("X-Hub-Signature-256", "").encode(), wanted.encode(),
    ):
        raise AppError("WEBHOOK_INVALID", "Invalid webhook signature", 403)
    try:
        payload = json.loads(raw)
    except ValueError:
        raise AppError("WEBHOOK_INVALID", "Invalid webhook JSON", 400) from None
    if not isinstance(payload, dict) or payload.get("object") != "instagram":
        return {"status": "ignored"}
    now, waiting = clock(), {}
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or [entry]:
            if isinstance(change, dict) and change.get("field") == "comments" and isinstance(
                change.get("value"), dict
            ):
                waiting.setdefault(str(entry.get("id")), []).append(
                    webhook_comment(entry, change["value"], now))
    async with db.begin():
        for account_id in sorted(waiting):
            connection = await lock_connection(db, InstagramConnection.account_id == account_id)
            if connection is None or not answers_allowed(
                await db.get(Merchant, connection.merchant_id), now,
            ):
                continue
            for comment in waiting[account_id]:
                saved = await take_comment(db, connection, comment, now)
                if saved is not None:
                    background_tasks.add_task(send_comment, saved)
    return {"status": "ok"}


async def meta_user(signed_request):
    user = signed_user(signed_request, app_secret())
    if user is None:
        raise AppError("WEBHOOK_INVALID", "Invalid signed request", 403)
    return user


@router.post("/deauthorize")
async def access_removed(
    signed_request: Annotated[str, Form(max_length=5000)], db: DatabaseSession,
    clock: CurrentClock, background_tasks: BackgroundTasks,
):
    user = await meta_user(signed_request)
    async with db.begin():
        connection = await connection_of_user(db, user)
        alert = await lose_connection(db, connection, clock()) if connection else None
    if alert:
        background_tasks.add_task(deliver_owner_alert, alert)
    return {"status": "ok"}


@router.post("/data-deletion")
async def data_deletion(
    signed_request: Annotated[str, Form(max_length=5000)], db: DatabaseSession,
):
    user = await meta_user(signed_request)
    async with db.begin():
        connection = await connection_of_user(db, user)
        if connection:
            await delete_data(db, connection)
    # Meta names the person who logged in. typein never stores that person, only the shared
    # account, so the status page also says how a business deletes the rest. The code only has to
    # prove that typein gave it.
    number = secrets.token_hex(8)
    code = f"{number}{keyed_hash('instagram-deletion', number)[:16]}"
    base = get_settings().public_api_url.rstrip("/")
    return {
        "url": f"{base}/api/v1/webhooks/instagram/data-deletion/{code}",
        "confirmation_code": code,
    }


@router.get("/data-deletion/{code}")
async def deletion_status(code: str):
    if not re.fullmatch(r"[0-9a-f]{32}", code) or not hmac.compare_digest(
        code[16:], keyed_hash("instagram-deletion", code[:16])[:16],
    ):
        raise AppError("NOT_FOUND", "Not found", 404)
    return HTMLResponse(
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width'><title>typein</title>"
        "<p>typein finished this request. typein keeps no data about the person who asked.</p>"
        "<p>If your business still uses Instagram auto DM, open typein, More, Instagram auto DM "
        "and press Disconnect. To delete your auto DMs and comment records too, write to "
        "hello@typein.co.</p></html>",
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )
