"""Connect the owner's own WhatsApp Business number, and get it ready to send.

The owner keeps the WhatsApp Business app, the number and the chats. typein never registers or
deregisters the number. Meta wants the contacts and old chats to be synced within 24 hours, or the
owner must connect again. So typein asks for them, and customer_webhook throws them away unread.
"""

import logging
import re
from datetime import timedelta

from sqlalchemy import and_, or_, select, update

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.models import CustomerMessage, Merchant, WhatsAppConnection
from app.services import meta_api
from app.services.contact_checks import alert_phone
from app.services.display import first_name, one_line
from app.services.features import customer_messages_allowed
from app.services.owner_alerts import WHATSAPP_LOST, queue_owner_alert
from app.services.payments.security import decrypt, encrypt

logger = logging.getLogger(__name__)
LANGUAGE = "en"
# Meta wants the numbers in the order of the text.
TEMPLATES = {
    "CONFIRMED": (
        "customer_confirmed_v1", "View or change",
        "Hi {{1}}, your {{2}} at {{3}} is confirmed. {{4}} "
        "Tap the button below to view or change it.",
    ),
    "RECEIVED": (
        "customer_received_v1", "View",
        "Hi {{1}}, {{2}} has received your request for {{3}}. {{4}} "
        "You will get a message when it is confirmed.",
    ),
    "NOT_CONFIRMED": (
        "customer_not_confirmed_v1", "Book again",
        "Hi {{1}}, {{2}} could not find your payment for {{3}}, so it is not confirmed. {{4}} "
        "If you paid, please send them a screenshot.",
    ),
    "MOVED": (
        "customer_moved_v1", "View or change",
        "Hi {{1}}, your {{2}} at {{3}} has moved. {{4}} "
        "Tap the button below to view or change it.",
    ),
    "CANCELLED": (
        "customer_cancelled_v1", "Book again",
        "Hi {{1}}, your {{2}} at {{3}} is cancelled. {{4}} "
        "You can book again with the button below.",
    ),
}
BUSINESS_FIRST = {"RECEIVED", "NOT_CONFIRMED"}
ALREADY_THERE = 2388024
PAYMENT_MISSING = 131042
# The test message can fail because of the owner's phone. The connection itself works.
ABOUT_THE_PHONE = {131021, 131026, 131047, 131049, 131050}
CHECK_AGAIN = timedelta(hours=6)
# In Meta's order. Each one works once for each login, and only in this time.
SYNC = (("contacts_asked_at", "smb_app_state_sync"), ("history_asked_at", "history"))
SYNC_TIME = timedelta(hours=24)
CONNECT_FAILED = "Facebook did not finish the connection. Please try again."


def digits(phone):
    return re.sub(r"\D", "", str(phone or ""))


def short_link(code=""):
    return f"{get_settings().public_storefront_url.rstrip('/')}/m/{code}"


def in_order(kind, name, service, business, details):
    middle = (business, service) if kind in BUSINESS_FIRST else (service, business)
    return [one_line(value, 300) for value in (name, *middle, details)]


def template_body(kind):
    name, button, text = TEMPLATES[kind]
    example = in_order(kind, "Anita", "Hair spa", "Glow Studio", {
        "CONFIRMED": "It is on Mon, 5 Jan, 10:00 AM. You can pay ₹500 at your visit.",
        "RECEIVED": "It is for Mon, 5 Jan, 10:00 AM. We will check your payment of ₹500.",
        "NOT_CONFIRMED": "It was for Mon, 5 Jan, 10:00 AM. The amount was ₹500.",
        "MOVED": "The new time is Mon, 5 Jan, 10:00 AM.",
        "CANCELLED": "It was on Mon, 5 Jan, 10:00 AM. We will return your ₹500.",
    }[kind])
    return {
        "name": name, "language": LANGUAGE, "category": "UTILITY",
        "components": [
            {"type": "BODY", "text": text, "example": {"body_text": [example]}},
            {"type": "BUTTONS", "buttons": [{
                "type": "URL", "text": button, "url": short_link("{{1}}"),
                "example": [short_link("s-glow-studio")],
            }]},
        ],
    }


def message_payload(kind, phone, values, code, reference):
    return {
        "messaging_product": "whatsapp", "recipient_type": "individual", "to": digits(phone),
        "type": "template", "biz_opaque_callback_data": str(reference),
        "template": {
            "name": TEMPLATES[kind][0], "language": {"code": LANGUAGE},
            "components": [
                {"type": "body",
                 "parameters": [{"type": "text", "text": value} for value in values]},
                {"type": "button", "sub_type": "url", "index": "0",
                 "parameters": [{"type": "text", "text": code}]},
            ],
        },
    }


async def send_message(phone_number_id, token, payload):
    return await meta_api.call(
        "POST", f"{meta_api.FACEBOOK}/{phone_number_id}/messages", token=token, json=payload,
    )


def message_id(answer):
    rows = answer.data.get("messages")
    first = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}
    return str(first.get("id") or "")[:255] or None


async def own_connection(db, merchant_id, *, lock=False):
    query = select(WhatsAppConnection).where(WhatsAppConnection.merchant_id == merchant_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(query)


def page_status(connection):
    if connection is None:
        return "NOT_CONNECTED"
    if connection.status == "RECONNECT":
        return "RECONNECT"
    if connection.status == "READY" and not connection.needs_payment:
        return "READY"
    prepared = connection.subscribed_at and len(connection.templates) == len(TEMPLATES)
    return "ALMOST_READY" if prepared else "CONNECTING"


async def _token(code):
    settings = get_settings()
    answer = await meta_api.call("GET", f"{meta_api.FACEBOOK}/oauth/access_token", params={
        "client_id": settings.meta_app_id, "code": code,
        "client_secret": settings.whatsapp_app_secret.get_secret_value(),
    })
    if not answer.ok or not answer.data.get("access_token"):
        raise AppError("WHATSAPP_LOGIN", CONNECT_FAILED, 400)
    return answer.data


async def _phone(token, account_id, phone_number_id):
    """The browser only says which number it was. The new access must be able to read it."""
    answer = await meta_api.call(
        "GET", f"{meta_api.FACEBOOK}/{account_id}/phone_numbers", token=token,
        params={"fields": "id,display_phone_number,is_on_biz_app", "limit": 100},
    )
    rows = [row for row in answer.data.get("data") or [] if isinstance(row, dict)]
    if phone_number_id:
        rows = [row for row in rows if str(row.get("id")) == phone_number_id]
    elif len(rows) > 1:
        rows = [row for row in rows if row.get("is_on_biz_app") is True]
    if not answer.ok or len(rows) != 1:
        raise AppError("WHATSAPP_LOGIN", CONNECT_FAILED, 400)
    found = rows[0]
    if found.get("is_on_biz_app") is False:
        raise AppError(
            "WHATSAPP_APP_NEEDED",
            "Please use the number of your WhatsApp Business app.", 409,
        )
    if str(found["id"]) == get_settings().whatsapp_phone_number_id:
        raise AppError("WHATSAPP_IN_USE", "This number cannot be connected.", 409)
    return found


async def connect(db, merchant, payload, now):
    data = await _token(payload.code)
    token = data["access_token"]
    found = await _phone(token, payload.account_id, payload.phone_number_id)
    phone_number_id = str(found["id"])

    await db.scalar(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update(
        key_share=True))
    if await db.scalar(select(WhatsAppConnection.id).where(
        WhatsAppConnection.phone_number_id == phone_number_id,
        WhatsAppConnection.merchant_id != merchant.id,
    )):
        raise AppError(
            "WHATSAPP_IN_USE", "This number is connected to another typein business.", 409,
        )
    connection = await own_connection(db, merchant.id, lock=True)
    if connection is None:
        connection = WhatsAppConnection(merchant_id=merchant.id)
        db.add(connection)
    if connection.phone_number_id != phone_number_id:
        connection.test_status = connection.test_message_id = None
    connection.account_id, connection.phone_number_id = payload.account_id, phone_number_id
    connection.display_phone = str(found.get("display_phone_number") or "")[:32] or None
    connection.token_encrypted = encrypt(token)
    seconds = meta_api.number(data.get("expires_in"))
    connection.token_expires_at = (
        now + timedelta(seconds=seconds) if seconds and seconds > 0 else None
    )
    connection.status, connection.created_at = "SETUP", now
    connection.subscribed_at = connection.checked_at = connection.problem = None
    connection.contacts_asked_at = connection.history_asked_at = None
    connection.templates, connection.needs_payment = {}, False
    await db.commit()
    return connection


async def drop_waiting(db, merchant_id):
    """Drafts take over. Nothing that waited is sent after a new connection."""
    await db.execute(update(CustomerMessage).where(
        CustomerMessage.merchant_id == merchant_id, CustomerMessage.status == "QUEUED",
    ).values(status="SKIPPED", error_code="disconnected", next_attempt_at=None))


async def disconnect(db, merchant):
    """The owner's own choice in typein. The number keeps working in the app."""
    connection = await own_connection(db, merchant.id, lock=True)
    if connection is None:
        return
    account_id, saved = connection.account_id, connection.token_encrypted
    shared = await db.scalar(select(WhatsAppConnection.id).where(
        WhatsAppConnection.account_id == account_id, WhatsAppConnection.id != connection.id,
        WhatsAppConnection.status != "RECONNECT",
    ).limit(1))
    await db.delete(connection)
    await drop_waiting(db, merchant.id)
    await db.commit()
    if saved and not shared:
        await meta_api.call(
            "DELETE", f"{meta_api.FACEBOOK}/{account_id}/subscribed_apps", token=decrypt(saved),
        )


async def lose_connection(db, connection, now):
    """The access ended outside typein. The caller holds the row lock and commits."""
    if connection.status == "RECONNECT":
        return None
    connection.status, connection.token_encrypted = "RECONNECT", None
    connection.token_expires_at = connection.problem = None
    connection.needs_payment = False
    await drop_waiting(db, connection.merchant_id)
    merchant = await db.get(Merchant, connection.merchant_id)
    # created_at is the time of the last login, so the owner hears about each loss once.
    return await queue_owner_alert(
        db, merchant, WHATSAPP_LOST, f"whatsapp:{connection.id}:{connection.created_at}", now,
        "/dashboard/settings", "Settings page",
        email_prefix="Your WhatsApp number is not connected any more, so customer messages are "
                     "drafts again. Please connect it again.",
    )


async def lose_token(db, merchant_id, token, now):
    """A new login may have replaced the token while a call was running."""
    connection = await own_connection(db, merchant_id, lock=True)
    if (connection is not None and connection.token_encrypted
            and decrypt(connection.token_encrypted) == token):
        await lose_connection(db, connection, now)


def _template_state(row):
    """A template that Meta made a marketing message is never used."""
    status = str(row.get("status") or "").upper()
    category = str(row.get("category") or "UTILITY").upper()
    return "MARKETING" if status == "APPROVED" and category != "UTILITY" else status[:32]


def _button_url(row):
    for part in row.get("components") or []:
        for button in part.get("buttons") or []:
            if button.get("url"):
                return button["url"]
    return None


async def _listed_templates(account_id, token):
    wanted, found = {item[0] for item in TEMPLATES.values()}, {}
    params = {"fields": "id,name,language,status,category,components", "limit": 100}
    for _ in range(20):
        answer = await meta_api.call(
            "GET", f"{meta_api.FACEBOOK}/{account_id}/message_templates", token=token,
            params=params,
        )
        if not answer.ok:
            return None, answer
        for row in answer.data.get("data") or []:
            if row.get("name") in wanted and row.get("language") == LANGUAGE:
                found[row["name"]] = row
        paging = answer.data.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after")
        if not paging.get("next") or not after or len(found) == len(wanted):
            break
        params = {**params, "after": after}
    return found, answer


async def _templates(account_id, token):
    """Create what is missing, and return the state of each template and a stopping answer."""
    found, answer = await _listed_templates(account_id, token)
    if found is None:
        return None, answer
    states = {}
    for kind in TEMPLATES:
        body = template_body(kind)
        row = found.get(body["name"])
        if row is None:
            answer = await meta_api.call(
                "POST", f"{meta_api.FACEBOOK}/{account_id}/message_templates", token=token,
                json=body,
            )
            if answer.subcode == ALREADY_THERE:
                states[body["name"]] = "PENDING"
                continue
            state = _template_state(answer.data) or "PENDING"
        elif _button_url(row) not in (None, short_link("{{1}}")):
            # It was made with another store address.
            answer = await meta_api.call(
                "POST", f"{meta_api.FACEBOOK}/{row['id']}", token=token,
                json={"components": body["components"]},
            )
            state = "PENDING"
        else:
            states[body["name"]] = _template_state(row)
            continue
        if not answer.ok:
            return states, answer
        states[body["name"]] = state
    return states, None


def template_problem(states):
    return "template" if any(state not in {"APPROVED", "PENDING", "IN_APPEAL"}
                             for state in states.values()) else None


def approved(connection, kind):
    return connection.templates.get(TEMPLATES[kind][0]) == "APPROVED"


async def _can_send(phone_number_id, token):
    answer = await meta_api.call(
        "GET", f"{meta_api.FACEBOOK}/{phone_number_id}", token=token,
        params={"fields": "health_status"},
    )
    health = answer.data.get("health_status")
    return answer, isinstance(health, dict) and health.get(
        "can_send_message") in {"AVAILABLE", "LIMITED"}


async def _ask_for_sync(phone_number_id, token, missing):
    """Return what Meta accepted, and the answer when the access has ended.

    A refusal is not shown to the owner: it is also Meta's answer when the sync was done before.
    """
    accepted = []
    for column, kind in missing:
        answer = await meta_api.call(
            "POST", f"{meta_api.FACEBOOK}/{phone_number_id}/smb_app_data", token=token,
            json={"messaging_product": "whatsapp", "sync_type": kind},
        )
        if answer.ok:
            accepted.append(column)
            continue
        logger.warning("WhatsApp sync %s was not accepted: %s", kind, answer.error)
        if answer.token_ended:
            return accepted, answer
    return accepted, None


async def advance(identifier):
    """One step towards Ready. The login, the webhook and the job may all call it."""
    now = utc_now()
    async with SessionLocal() as db, db.begin():
        connection = await db.scalar(select(WhatsAppConnection).where(
            WhatsAppConnection.id == identifier, WhatsAppConnection.status != "RECONNECT",
        ).with_for_update(skip_locked=True))
        if connection is None:
            return
        merchant = await db.get(Merchant, connection.merchant_id)
        if not customer_messages_allowed(merchant) or not merchant.is_active:
            return
        connection.checked_at = now
        token, saved = decrypt(connection.token_encrypted), connection.token_encrypted
        if connection.token_expires_at and connection.token_expires_at <= now:
            await lose_connection(db, connection, now)
            return
        subscribed, needs_payment = connection.subscribed_at, connection.needs_payment
        account_id, phone_number_id = connection.account_id, connection.phone_number_id
        missing = [item for item in SYNC if getattr(connection, item[0]) is None
                   ] if now < connection.created_at + SYNC_TIME else []

    problem, states, accepted = None, None, []
    answer = None
    if not subscribed:
        answer = await meta_api.call(
            "POST", f"{meta_api.FACEBOOK}/{account_id}/subscribed_apps", token=token)
        subscribed = answer.ok
        problem = None if answer.ok else "subscribe"
    if subscribed:
        # After the webhook is on, because Meta sends the sync there.
        accepted, answer = await _ask_for_sync(phone_number_id, token, missing)
    if subscribed and answer is None:
        states, answer = await _templates(account_id, token)
        problem = "template" if answer else template_problem(states)
        if answer is None and needs_payment:
            answer, working = await _can_send(phone_number_id, token)
            needs_payment = not working
    if answer is not None and answer.outcome in {"retry", "unknown"}:
        problem = None  # Only a short interruption. The job tries again.

    async with SessionLocal() as db, db.begin():
        connection = await db.scalar(select(WhatsAppConnection).where(
            WhatsAppConnection.id == identifier, WhatsAppConnection.token_encrypted == saved,
        ).with_for_update())
        if connection is None:
            return
        if answer is not None and answer.token_ended:
            await lose_connection(db, connection, now)
            return
        if subscribed and connection.subscribed_at is None:
            connection.subscribed_at = now
        for column in accepted:
            setattr(connection, column, now)
        if states:
            connection.templates = {**connection.templates, **states}
        connection.needs_payment, connection.problem = needs_payment, problem
        done = connection.templates
        waiting = (
            connection.status != "SETUP" or needs_payment
            or [done.get(item[0]) for item in TEMPLATES.values()] != ["APPROVED"] * len(TEMPLATES)
        )
    if not waiting:
        await _test(identifier)


async def _test(identifier):
    """One test message to the owner's alert phone. It is never sent twice."""
    async with SessionLocal() as db, db.begin():
        connection = await db.scalar(select(WhatsAppConnection).where(
            WhatsAppConnection.id == identifier, WhatsAppConnection.status == "SETUP",
        ).with_for_update())
        if connection is None or connection.test_status == "SENDING":
            return
        merchant = await db.get(Merchant, connection.merchant_id)
        phone = digits(alert_phone(merchant))
        if (connection.test_status == "SENT" or connection.test_message_id
                or not phone or phone == digits(connection.display_phone)):
            # WhatsApp cannot send from a number to the same number.
            connection.status = "READY"
            return
        connection.test_status = "SENDING"
        token, sender = decrypt(connection.token_encrypted), connection.phone_number_id
        values = in_order(
            "CONFIRMED", first_name(merchant.owner_name) or "there", "test message",
            merchant.business_name, "Your customers now get messages like this one.",
        )
        payload = message_payload(
            "CONFIRMED", phone, values, f"s-{merchant.slug}", f"test:{identifier}")
    answer = await send_message(sender, token, payload)
    now = utc_now()
    async with SessionLocal() as db, db.begin():
        connection = await db.scalar(select(WhatsAppConnection).where(
            WhatsAppConnection.id == identifier).with_for_update())
        if connection is None:
            return
        if answer.token_ended:
            connection.test_status = None
            await lose_connection(db, connection, now)
        elif answer.ok or answer.outcome == "unknown" or answer.code in ABOUT_THE_PHONE:
            connection.test_status = "SENT" if answer.outcome != "rejected" else "FAILED"
            connection.test_message_id = message_id(answer)
            if connection.status == "SETUP":
                connection.status = "READY"
        elif answer.code == PAYMENT_MISSING:
            connection.test_status, connection.needs_payment = None, True
        else:
            connection.test_status = None
            connection.problem = "test" if answer.outcome == "rejected" else None


async def waiting_connections(make_session, now):
    """Unfinished connections in every run of the job, and the others a few times a day."""
    async with make_session() as db:
        # The process stopped during the test message, so it may have arrived.
        await db.execute(update(WhatsAppConnection).where(
            WhatsAppConnection.test_status == "SENDING",
            WhatsAppConnection.checked_at < now - timedelta(minutes=5),
        ).values(test_status="SENT"))
        await db.commit()
        return list(await db.scalars(select(WhatsAppConnection.id).where(
            WhatsAppConnection.status != "RECONNECT",
            or_(WhatsAppConnection.status == "SETUP", WhatsAppConnection.needs_payment.is_(True),
                WhatsAppConnection.checked_at.is_(None),
                and_(WhatsAppConnection.created_at > now - SYNC_TIME,
                     or_(WhatsAppConnection.contacts_asked_at.is_(None),
                         WhatsAppConnection.history_asked_at.is_(None))),
                WhatsAppConnection.checked_at <= now - CHECK_AGAIN),
        ).order_by(WhatsAppConnection.checked_at.asc().nulls_first()).limit(200)))
