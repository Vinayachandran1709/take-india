"""Verified Meta delivery receipts and inbound event audit."""

import hashlib
import hmac
import json
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.dependencies import DatabaseSession
from app.core.config import get_settings
from app.models import MessageLog, MetaInboundMessage, WhatsAppWebhookEvent
from app.services.contact_checks import consume_phone, verify_code
from app.services.customer_webhook import handle, is_customer_number, throw_away_chats
from app.services.redirect_reply import eligible, reply_once, reply_text, reserve

router = APIRouter(prefix="/webhooks/whatsapp", tags=["whatsapp webhook"])
logger = logging.getLogger(__name__)
_STATUS_RANK = {"queued": 0, "sent": 1, "failed": 2, "delivered": 3, "read": 4}


@router.get("")
async def verify_webhook(
    mode: str | None = Query(default=None, alias="hub.mode"),
    token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> Response:
    configured = get_settings().whatsapp_webhook_verify_token
    if (
        mode != "subscribe"
        or challenge is None
        or token is None
        or configured is None
        or not hmac.compare_digest(token.encode(), configured.get_secret_value().encode())
    ):
        raise HTTPException(status_code=403, detail="Invalid webhook verification")
    return Response(content=challenge, media_type="text/plain")


@router.post("")
async def receive_webhook(
    request: Request, db: DatabaseSession, background_tasks: BackgroundTasks
) -> dict[str, str]:
    secret = get_settings().whatsapp_app_secret
    if secret is None:
        raise HTTPException(status_code=503, detail="Webhook is not configured")
    raw = await request.body()
    # Meta documents webhook payloads up to 3 MB.
    if len(raw) > 3_200_000:
        raise HTTPException(status_code=413, detail="Webhook body too large")
    supplied = request.headers.get("X-Hub-Signature-256", "")
    expected = (
        "sha256=" + hmac.new(secret.get_secret_value().encode(), raw, hashlib.sha256).hexdigest()
    )
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook JSON") from exc
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        raise HTTPException(status_code=400, detail="Invalid webhook object")

    if throw_away_chats(payload):
        return {"status": "ok"}
    # First, and in its own steps: events about the numbers that owners connected.
    own_number = get_settings().whatsapp_phone_number_id
    await handle(payload, background_tasks, own_number)
    redirects = {}
    checks = []
    event_key = hashlib.sha256(raw).hexdigest()
    async with db.begin():
        inserted = await db.scalar(
            insert(WhatsAppWebhookEvent)
            .values(id=uuid.uuid4(), event_key=event_key)
            .on_conflict_do_nothing(index_elements=[WhatsAppWebhookEvent.event_key])
            .returning(WhatsAppWebhookEvent.id)
        )
        if inserted is None:
            return {"status": "duplicate"}
        for entry in payload.get("entry", []):
            if not isinstance(entry, dict):
                continue
            for change in entry.get("changes", []):
                if not isinstance(change, dict):
                    continue
                value = change.get("value", {})
                if not isinstance(value, dict) or is_customer_number(value, own_number):
                    continue
                for item in value.get("statuses", []):
                    if not isinstance(item, dict):
                        continue
                    provider_id = item.get("id")
                    status = item.get("status")
                    if (
                        not isinstance(provider_id, str)
                        or not isinstance(status, str)
                        or status not in _STATUS_RANK
                    ):
                        continue
                    record = await db.scalar(
                        select(MessageLog)
                        .where(MessageLog.provider_message_id == provider_id)
                        .with_for_update()
                    )
                    if record is None:
                        continue
                    if _STATUS_RANK[status] >= _STATUS_RANK[record.status]:
                        record.status = status
                        if status == "failed":
                            errors = item.get("errors") or []
                            code = (
                                errors[0].get("code")
                                if errors and isinstance(errors[0], dict)
                                else None
                            )
                            record.error_code = str(code)[:32] if code is not None else None
                        elif status in {"delivered", "read"}:
                            record.error_code = None
                # A number with two messaging accounts sends one copy of a message for each.
                # Only our account's copy is answered, so only that copy marks it as seen.
                account = getattr(get_settings(), "whatsapp_business_account_id", None)
                if value.get("messages") and account and entry.get("id") != account:
                    logger.info("Meta inbound copy for another messaging account skipped")
                    continue
                # Store metadata only; never persist inbound text or sender phone numbers.
                for message in value.get("messages", []):
                    if not isinstance(message, dict) or not isinstance(message.get("id"), str):
                        continue
                    inserted_message = await db.execute(
                        insert(MetaInboundMessage)
                        .values(
                            id=uuid.uuid4(),
                            provider_message_id=message["id"],
                            message_type=str(message.get("type", "unknown"))[:32],
                        )
                        .on_conflict_do_nothing(
                            index_elements=[MetaInboundMessage.provider_message_id]
                        )
                        .returning(MetaInboundMessage.id)
                    )
                    candidate = eligible(
                        entry, change, value, message, get_settings(), datetime.now(UTC)
                    )
                    if candidate and inserted_message.scalar_one_or_none() is not None:
                        phone, at = candidate
                        code = verify_code(message)
                        if code is None:
                            redirects[phone] = max(at, redirects.get(phone, at))
                        else:
                            checks.append((phone, at, code))
                    logger.info("Meta inbound message metadata recorded")
        for phone, at, code in sorted(checks):
            text = await consume_phone(db, code, phone, datetime.now(UTC))
            if text is not None:
                background_tasks.add_task(reply_text, phone, at, text)
        # Consistent lock order for batched webhooks across workers.
        for phone, at in sorted(redirects.items()):
            if await reserve(db, phone, datetime.now(UTC)):
                background_tasks.add_task(reply_once, phone, at)
    return {"status": "ok"}
