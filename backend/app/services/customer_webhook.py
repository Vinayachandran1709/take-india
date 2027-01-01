"""Meta's events about the owners' own connected numbers.

Normal chats are read only to find the word STOP. They are never stored and never answered.
Old chats, contacts and messages from the owner's app are thrown away before anything reads them.
Every step can run twice, because Meta may send an event again.
"""

import re
import uuid

from sqlalchemy import or_, select

from app.core.clock import utc_now
from app.core.database import SessionLocal
from app.models import Customer, CustomerMessage, Merchant, WhatsAppConnection
from app.services import meta_api
from app.services.consents import message_consent, stop_client_messages
from app.services.customer_sends import RANK, finish, set_drafts
from app.services.features import customer_messages_allowed
from app.services.payments.security import decrypt
from app.services.whatsapp_account import (
    PAYMENT_MISSING,
    TEMPLATES,
    digits,
    lose_connection,
    send_message,
)

LOST = {"PARTNER_REMOVED", "ACCOUNT_OFFBOARDED", "ACCOUNT_DELETED"}
THROWN_AWAY = {"history", "smb_app_state_sync", "smb_message_echoes"}
OWN_NAMES = {item[0] for item in TEMPLATES.values()}


def is_customer_number(value, own_number):
    """True for a number of an owner. typein's own number and old events keep their way."""
    details = value.get("metadata")
    number = details.get("phone_number_id") if isinstance(details, dict) else None
    return bool(number) and str(number) != own_number


def throw_away_chats(payload):
    """Remove old chats and contacts in place. True when nothing else was in the event."""
    removed = left = 0
    entries = payload.get("entry")
    for entry in entries if isinstance(entries, list) else []:
        rows = entry.get("changes") if isinstance(entry, dict) else None
        if not isinstance(rows, list):
            continue
        entry["changes"] = [row for row in rows if not (
            isinstance(row, dict) and row.get("field") in THROWN_AWAY)]
        removed += len(rows) - len(entry["changes"])
        left += len(entry["changes"])
    return removed > 0 and left == 0


def changes(payload):
    for entry in payload.get("entry") or []:
        for change in (entry.get("changes") or []) if isinstance(entry, dict) else []:
            if isinstance(change, dict) and isinstance(change.get("value"), dict):
                yield str(entry.get("id") or ""), str(change.get("field") or ""), change["value"]


def _objects(value, name):
    rows = value.get(name)
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


async def handle(payload, background_tasks, own_number):
    from app.services.whatsapp_account import advance

    for account_id, field, value in changes(payload):
        if field == "account_update":
            await _account(value, account_id)
        elif field == "message_template_status_update":
            for identifier in await _template(value, account_id):
                background_tasks.add_task(advance, identifier)
        elif field == "messages" and is_customer_number(value, own_number):
            sender = str(value["metadata"]["phone_number_id"])
            for item in _objects(value, "statuses"):
                await _status(sender, item)
            for item in _objects(value, "messages"):
                if reply := await _stop(sender, item):
                    background_tasks.add_task(send_message, *reply)


async def _account(value, account_id):
    if str(value.get("event") or "").upper() not in LOST:
        return
    info = value.get("waba_info")
    account_id = str((info.get("waba_id") if isinstance(info, dict) else None) or account_id)
    phone = digits(value.get("phone_number"))
    async with SessionLocal() as db, db.begin():
        rows = list(await db.scalars(select(WhatsAppConnection).where(
            WhatsAppConnection.account_id == account_id,
        ).order_by(WhatsAppConnection.id).with_for_update()))
        named = [row for row in rows if phone and digits(row.display_phone) == phone]
        for row in named or rows:
            await lose_connection(db, row, utc_now())


async def _template(value, account_id):
    name = str(value.get("message_template_name") or "")
    if name not in OWN_NAMES:
        return []
    async with SessionLocal() as db:
        # The list of Meta tells the state and the category, so read it again.
        return list(await db.scalars(select(WhatsAppConnection.id).where(
            WhatsAppConnection.account_id == account_id,
            WhatsAppConnection.status != "RECONNECT",
        )))


async def _status(sender, item):
    status = str(item.get("status") or "").upper()
    if status not in {"SENT", "DELIVERED", "READ", "FAILED"}:
        return
    errors = _objects(item, "errors")
    code = meta_api.number(errors[0].get("code")) if errors else None
    provider_id, reference = str(item.get("id") or "")[:255], item.get("biz_opaque_callback_data")
    try:
        own_id = uuid.UUID(str(reference))
    except ValueError:
        own_id = None
    now = utc_now()
    async with SessionLocal() as db, db.begin():
        connection = await db.scalar(select(WhatsAppConnection).where(
            WhatsAppConnection.phone_number_id == sender).with_for_update())
        if connection is None:
            return
        if status == "FAILED" and code == PAYMENT_MISSING and connection.status != "RECONNECT":
            connection.needs_payment = True
        if provider_id and provider_id == connection.test_message_id:
            connection.test_status = "FAILED" if status == "FAILED" else "SENT"
            return
        row = await db.scalar(select(CustomerMessage).where(
            CustomerMessage.merchant_id == connection.merchant_id,
            or_(CustomerMessage.provider_message_id == provider_id, CustomerMessage.id == own_id),
        ).limit(1).with_for_update())
        if row is None or row.status not in RANK or RANK[status] <= RANK[row.status]:
            return
        finish(row, status, str(code)[:40] if status == "FAILED" and code else None)
        row.provider_message_id = row.provider_message_id or provider_id or None
        row.sent_at = row.sent_at or now
        await set_drafts(db, row, sent=status != "FAILED", now=now)


def says_stop(item):
    text = item.get("text")
    body = text.get("body") if isinstance(text, dict) else None
    return item.get("type") == "text" and isinstance(body, str) and re.sub(
        r"[\W_]+", "", body[:40]).casefold() == "stop"


async def _stop(sender, item):
    """Stop the automatic messages, and return the one confirmation."""
    phone = str(item.get("from") or "")
    if not says_stop(item) or not re.fullmatch(r"[1-9]\d{6,14}", phone):
        return None
    async with SessionLocal() as db, db.begin():
        merchant = await db.scalar(select(Merchant).join(
            WhatsAppConnection, WhatsAppConnection.merchant_id == Merchant.id,
        ).where(WhatsAppConnection.phone_number_id == sender).with_for_update(of=Merchant))
        if merchant is None:
            return None
        customer = await db.scalar(select(Customer).where(
            Customer.merchant_id == merchant.id, Customer.phone_number == f"+{phone}",
        ).with_for_update())
        if customer is None or not message_consent(customer):
            return None
        await stop_client_messages(
            db, _Client(merchant.id, customer.id), utc_now())
        connection = await db.scalar(select(WhatsAppConnection).where(
            WhatsAppConnection.merchant_id == merchant.id))
        if connection.token_encrypted is None or not customer_messages_allowed(merchant):
            return None
        return sender, decrypt(connection.token_encrypted), {
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": phone,
            "type": "text", "text": {"preview_url": False, "body": (
                "Done. You will not get automatic messages from "
                f"{merchant.business_name} any more.")},
        }


class _Client:
    """stop_client_messages takes anything that names the business and the customer."""

    def __init__(self, merchant_id, customer_id):
        self.merchant_id, self.customer_id = merchant_id, customer_id
