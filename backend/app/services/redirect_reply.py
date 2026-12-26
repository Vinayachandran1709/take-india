"""One generic service-window redirect, independent of merchant-specific marketing."""

import hashlib
import logging
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.models.entities import RedirectWindow
from app.services.whatsapp_service import send_payload

WINDOW = timedelta(hours=24)
TEXT = (
    "This typein number sends booking updates only. For help, open the business's "
    "booking page and tap Call or WhatsApp to contact the business directly."
)
USER_TYPES = {
    "text",
    "image",
    "audio",
    "video",
    "document",
    "sticker",
    "location",
    "contacts",
    "interactive",
    "button",
    "order",
}


def eligible(entry, change, value, message, settings, now):
    phone = message.get("from")
    meta = value.get("metadata")
    contacts = value.get("contacts")
    sender = getattr(settings, "whatsapp_phone_number_id", None)
    account = getattr(settings, "whatsapp_business_account_id", None)
    if (
        not sender
        or not account
        or not getattr(settings, "whatsapp_api_token", None)
        or change.get("field") != "messages"
        or value.get("messaging_product") != "whatsapp"
        or value.get("statuses")
        or value.get("message_echoes")
        or value.get("errors")
        or entry.get("id") != account
        or not isinstance(meta, dict)
        or meta.get("phone_number_id") != sender
        or not isinstance(phone, str)
        or not re.fullmatch(r"[1-9]\d{6,14}", phone)
        or phone in {sender, re.sub(r"\D", "", str(meta.get("display_phone_number", "")))}
        or not isinstance(contacts, list)
        or not any(isinstance(c, dict) and c.get("wa_id") == phone for c in contacts)
        or not isinstance(message.get("type"), str)
        or message["type"] not in USER_TYPES
        or not message.get("id")
        or message.get("errors")
        or any(message.get(k) for k in ("echo", "is_echo", "from_me", "fromMe", "system"))
    ):
        return None
    try:
        at = datetime.fromtimestamp(int(message["timestamp"]), UTC)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None
    return (phone, at) if now - WINDOW < at <= now else None


async def reserve(db, phone, now):
    key = hashlib.sha256(("typein-inbound:" + phone).encode()).hexdigest()
    statement = insert(RedirectWindow).values(sender_hash=key, reserved_at=now)
    return (
        await db.scalar(
            statement.on_conflict_do_update(
                index_elements=[RedirectWindow.sender_hash],
                set_={"reserved_at": now},
                where=RedirectWindow.reserved_at <= now - WINDOW,
            ).returning(RedirectWindow.sender_hash)
        )
        is not None
    )


async def reply_once(phone, at):
    await reply_text(phone, at, TEXT)


async def reply_text(phone, at, text):
    # Reservation was committed before scheduling. Never retry an ambiguous send.
    now = datetime.now(UTC)
    if not now - WINDOW < at <= now:
        return
    result = await send_payload(
        get_settings(),
        {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": text, "preview_url": False},
        },
    )
    if not result.accepted:
        logging.getLogger(__name__).warning("WhatsApp redirect unavailable")
