"""Customer messages from the owner's own number on the disposable database and a fake Meta."""

import asyncio
import hashlib
import hmac
import json
import re
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest_asyncio
from sqlalchemy import func, select, update

from app.api.dependencies import get_clock, get_current_merchant
from app.core.config import get_settings
from app.jobs import customer_messages as job
from app.models import (
    BatchSchedule,
    Booking,
    BookingManagementLink,
    Customer,
    CustomerMessage,
    CustomerMessageTask,
    Merchant,
    MessageLog,
    MetaInboundMessage,
    Person,
    PlanLink,
    WhatsAppConnection,
    WhatsAppWebhookEvent,
)
from app.models.enums import BookingMode
from app.services import customer_sends, customer_webhook, whatsapp_account
from app.services.consents import message_consent
from app.services.whatsapp_account import TEMPLATES
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.fake_meta import SECRETS, FakeMeta, error, feature_settings
from tests.helpers import merchant, monday_hours, service
from tests.test_booking_engine import booking_payload
from tests.test_vertical_workflows import v1_client  # noqa: F401

API = "/api/v1/merchants/me"
PAGE = f"{API}/whatsapp"
HOOK = "/api/v1/webhooks/whatsapp"
PHONE = "919876543211"
NAMES = {item[0]: kind for kind, item in TEMPLATES.items()}


@pytest_asyncio.fixture
async def world(v1_client, session_maker, monkeypatch):  # noqa: F811
    feature_settings(monkeypatch)
    state = SimpleNamespace(
        client=v1_client, make=session_maker, meta=FakeMeta().install(monkeypatch), at=FIXED_NOW,
    )
    state.meta.number("glow-code", "7001", "8001", "+91 90000 00001")
    app.dependency_overrides[get_clock] = lambda: lambda: state.at
    for module in (customer_sends, customer_webhook, whatsapp_account):
        monkeypatch.setattr(module, "SessionLocal", session_maker)
        monkeypatch.setattr(module, "utc_now", lambda: state.at)
    async with session_maker() as db:
        state.owner = await merchant(db, slug="glow-studio")
        state.owner.trial_ends_at = FIXED_NOW + timedelta(days=200)
        state.owner.upi_id, state.owner.upi_payee_name = "glow@upi", "Glow"
        state.service = await service(db, state.owner.id, advance="0")
        db.add(monday_hours(state.owner.id))
        await db.commit()
    sign_in(state.owner)
    return state


def sign_in(owner):
    async def current():
        return owner
    app.dependency_overrides[get_current_merchant] = current


async def connect(world, code="glow-code", account="7001", phone="8001"):
    return await world.client.post(f"{PAGE}/connect", json={
        "code": code, "account_id": account, "phone_number_id": phone})


async def ready(world):
    assert (await connect(world)).status_code == 200
    assert (await world.client.get(PAGE)).json()["status"] == "READY"
    world.meta.calls.clear()


def words(call):
    """The sent message as the customer reads it, and the code in its button."""
    template = call.data["template"]
    values = [item["text"] for item in template["components"][0]["parameters"]]
    assert all(value.strip() and "\n" not in value for value in values)
    text = TEMPLATES[NAMES[template["name"]]][2]
    for number, value in enumerate(values, 1):
        text = text.replace(f"{{{{{number}}}}}", value)
    return NAMES[template["name"]], text, template["components"][1]["parameters"][0]["text"]


def sent(world):
    return [words(call) for call in world.meta.sent("/messages") if "template" in call.data]


async def rows(world, model=CustomerMessage):
    async with world.make() as db:
        return list(await db.scalars(select(model).order_by(
            getattr(model, "created_at", model.id))))


async def book(world, **changes):
    world.at += timedelta(seconds=1)
    payload = booking_payload(
        str(world.service.id), booking_date="2030-01-07", whatsapp_consent=True, **changes)
    if "batch_schedule_id" in payload:
        del payload["start_time"]
    answer = await world.client.post("/api/v1/bookings/initiate", json=payload)
    assert answer.status_code == 201, answer.text
    return answer.json()


async def the_booking(world):
    async with world.make() as db:
        return await db.scalar(select(Booking).order_by(Booking.created_at.desc()).limit(1))


async def change(world, model, *conditions, **values):
    async with world.make() as db:
        await db.execute(update(model).where(*conditions).values(**values))
        await db.commit()


async def hook(world, value, field="messages", account="7001"):
    body = json.dumps({"object": "whatsapp_business_account", "entry": [
        {"id": account, "changes": [{"field": field, "value": value}]}]}).encode()
    signature = hmac.new(SECRETS["whatsapp_app_secret"].encode(), body, hashlib.sha256).hexdigest()
    answer = await world.client.post(
        HOOK, content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})
    assert answer.status_code == 200, answer.text
    return answer.json()


def report(status, identifier, code=None, phone="8001", **extra):
    return {"messaging_product": "whatsapp", "metadata": {"phone_number_id": phone}, "statuses": [{
        "id": identifier, "status": status, "recipient_id": PHONE,
        **({"errors": [{"code": code, "title": "private"}]} if code else {}), **extra}]}


def chat(text, phone="8001", sender=PHONE):
    return {"messaging_product": "whatsapp", "metadata": {"phone_number_id": phone},
            "contacts": [{"wa_id": sender}], "messages": [{
                "id": f"in-{uuid4()}", "from": sender, "type": "text",
                "timestamp": str(int(FIXED_NOW.timestamp())), "text": {"body": text}}]}


# Connection

async def test_connect_prepares_everything_and_hides_the_token(world):
    assert (await world.client.get(PAGE)).json()["status"] == "NOT_CONNECTED"
    answer = await connect(world)
    assert answer.status_code == 200 and answer.json()["status"] == "CONNECTING"
    page = await world.client.get(PAGE)
    assert page.json()["status"] == "READY" and page.json()["phone"] == "+91 90000 00001"
    assert "glow-code" not in page.text and "token" not in page.text
    assert page.headers["cache-control"] == "no-store"
    paths = [call.path for call in world.meta.calls]
    assert not any("register" in path for path in paths)
    made = world.meta.sent("/message_templates")
    assert {call.data["name"] for call in made} == set(NAMES)
    for call in made:
        body, buttons = call.data["components"]
        numbers = re.findall(r"{{(\d)}}", body["text"])
        assert numbers == ["1", "2", "3", "4"] and len(body["example"]["body_text"][0]) == 4
        assert buttons["buttons"][0]["url"] == "https://typein.co/m/{{1}}"
        assert (call.data["category"], call.data["language"]) == ("UTILITY", "en")
    tests = world.meta.sent("/messages")
    assert len(tests) == 1 and tests[0].data["to"] == "919876543210"
    async with world.make() as db:
        saved = await db.scalar(select(WhatsAppConnection))
        assert saved.token_encrypted and "glow-code" not in saved.token_encrypted
    # Later runs of the job never send the test again.
    world.at += timedelta(hours=7)
    await job.run(world.make, world.at)
    assert len(world.meta.sent("/messages")) == 1
    assert len(world.meta.sent("/message_templates")) == 5


def asked(world):
    return [call.data["sync_type"] for call in world.meta.sent("/smb_app_data")]


async def test_sync_is_asked_once_after_the_webhook_is_on(world):
    await connect(world)
    assert asked(world) == ["smb_app_state_sync", "history"]
    calls = [call for call in world.meta.calls if call.method == "POST"]
    assert [call.path.rsplit("/", 1)[-1] for call in calls[:3]] == [
        "subscribed_apps", "smb_app_data", "smb_app_data"]
    assert calls[1].path.endswith("/8001/smb_app_data")
    assert calls[1].data["messaging_product"] == "whatsapp"
    for hours in (1, 7, 30):
        world.at += timedelta(hours=hours)
        await job.run(world.make, world.at)
    assert len(asked(world)) == 2
    # Meta wants it again after every new login.
    await connect(world)
    assert len(asked(world)) == 4


async def test_sync_is_tried_again_only_within_24_hours(world):
    busy = error(131000)
    world.meta.answers["/smb_app_data"] = [busy, busy]
    await connect(world)
    # The other steps do not wait for it, and the owner sees no problem.
    page = (await world.client.get(PAGE)).json()
    assert page["status"] == "READY" and page["problem"] is False
    world.at += timedelta(minutes=10)
    await job.run(world.make, world.at)
    assert asked(world) == ["smb_app_state_sync", "history"] * 2
    world.at += timedelta(minutes=10)
    await job.run(world.make, world.at)
    assert len(asked(world)) == 4

    world.meta.calls.clear()
    world.meta.answers["/smb_app_data"] = error(100)
    await connect(world)
    world.at += timedelta(hours=23)
    await job.run(world.make, world.at)
    assert len(asked(world)) == 4
    world.at += timedelta(hours=2)
    await job.run(world.make, world.at)
    assert len(asked(world)) == 4


async def test_sync_with_ended_access_asks_the_owner_to_connect_again(world):
    world.meta.answers["/smb_app_data"] = error(190)
    await connect(world)
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"
    assert world.meta.sent("/message_templates") == []


async def test_old_chats_and_contacts_are_thrown_away_unread(world, caplog):
    await ready(world)
    await book(world)
    world.meta.calls.clear()
    caplog.clear()
    caplog.set_level("DEBUG", logger="app")
    about = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "8001"}}
    secret, other = "PRIVATE-CHAT-WORDS", "919811112222"
    old = {"from": PHONE, "id": "wamid.old", "timestamp": "1", "type": "text",
           "text": {"body": "STOP"}}
    before = len(await rows(world, WhatsAppWebhookEvent))
    people = len(await rows(world, Customer))
    for field, value in (
        ("history", {**about, "history": [{
            "metadata": {"phase": 0, "chunk_order": 1, "progress": 100},
            "threads": [{"id": other, "messages": [{**old, "text": {"body": secret}}]}]}]}),
        # Pictures of old chats come as messages of their own.
        ("history", {**about, "contacts": [{"wa_id": PHONE}], "messages": [old]}),
        ("history", {**about, "history": [{"errors": [{"code": 2593109, "message": secret}]}]}),
        ("smb_app_state_sync", {**about, "state_sync": [{"type": "contact", "action": "add",
            "contact": {"full_name": secret, "phone_number": other}}]}),
        ("smb_message_echoes", {**about, "message_echoes": [{**old, "to": other}]}),
        # typein's own number is treated in the same way.
        ("history", {"metadata": {"phone_number_id": "9999"}, "messages": [old]}),
    ):
        assert await hook(world, value, field) == {"status": "ok"}
    assert len(await rows(world, WhatsAppWebhookEvent)) == before
    assert await rows(world, MetaInboundMessage) == []
    assert len(await rows(world, Customer)) == people
    assert world.meta.calls == []
    assert secret not in caplog.text and other not in caplog.text and PHONE not in caplog.text
    async with world.make() as db:
        saved = await db.scalar(select(Customer).where(Customer.phone_number == f"+{PHONE}"))
        assert saved is not None and message_consent(saved)
    refused = await world.client.post(HOOK, content=b"{}", headers={
        "X-Hub-Signature-256": "sha256=wrong"})
    assert refused.status_code == 403


async def test_a_new_message_beside_old_chats_still_counts(world):
    await ready(world)
    await book(world)
    body = json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "7001", "changes": [
        {"field": "history", "value": {"metadata": {"phone_number_id": "8001"}, "history": []}},
        {"field": "messages", "value": chat("STOP")},
    ]}]}).encode()
    signature = hmac.new(SECRETS["whatsapp_app_secret"].encode(), body, hashlib.sha256).hexdigest()
    answer = await world.client.post(
        HOOK, content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})
    assert answer.status_code == 200
    async with world.make() as db:
        saved = await db.scalar(select(Customer).where(Customer.phone_number == f"+{PHONE}"))
        assert not message_consent(saved)


async def test_connect_refuses_wrong_codes_numbers_and_other_owners(world):
    meta = world.meta
    assert (await connect(world, code="wrong")).json()["error"]["code"] == "WHATSAPP_LOGIN"
    assert (await connect(world, phone="8009")).json()["error"]["code"] == "WHATSAPP_LOGIN"
    meta.number("cloud", "7002", "8002", "+91 90000 00002", on_app=False)
    refused = await connect(world, "cloud", "7002", "8002")
    assert refused.json()["error"]["code"] == "WHATSAPP_APP_NEEDED"
    meta.number("typein", "7003", "9999", "+91 90000 00003")
    assert (await connect(world, "typein", "7003", "9999")).status_code == 409
    assert (await connect(world, account="../me")).status_code == 400
    assert await rows(world, WhatsAppConnection) == []
    await ready(world)
    async with world.make() as db:
        other = await merchant(db, slug="other-studio", email="other@example.com")
        await db.commit()
    sign_in(other)
    assert (await world.client.get(PAGE)).json()["status"] == "NOT_CONNECTED"
    assert (await connect(world)).json()["error"]["code"] == "WHATSAPP_IN_USE"
    # Meta's older window does not name the number.
    sign_in(world.owner)
    answer = await world.client.post(
        f"{PAGE}/connect", json={"code": "glow-code", "account_id": "7001"})
    assert answer.status_code == 200


async def test_hidden_when_off_and_for_demo_stores(world, monkeypatch):
    monkeypatch.setattr(get_settings(), "customer_messages_enabled", False)
    assert (await world.client.get(PAGE)).status_code == 404
    assert (await connect(world)).status_code == 404
    monkeypatch.setattr(get_settings(), "customer_messages_test_merchants", ["glow-studio"])
    await ready(world)
    monkeypatch.setattr(get_settings(), "customer_messages_test_merchants", ["someone-else"])
    await book(world)
    assert sent(world) == [] and await rows(world) == []
    world.owner.is_demo_store = True
    monkeypatch.setattr(get_settings(), "customer_messages_enabled", True)
    assert (await world.client.get(PAGE)).status_code == 404


async def test_templates_waiting_rejected_and_moved_to_marketing(world):
    world.meta.first_state = "PENDING"
    await connect(world)
    page = (await world.client.get(PAGE)).json()
    assert page["status"] == "ALMOST_READY" and page["problem"] is False
    await book(world)
    assert await rows(world) == [] and world.meta.sent("/messages") == []
    assert [task.status for task in await rows(world, CustomerMessageTask)] == ["PENDING"]
    templates = world.meta.templates["7001"]
    for row in templates.values():
        row["status"] = "APPROVED"
    templates["customer_moved_v1"]["status"] = "REJECTED"
    event = {"event": "REJECTED", "message_template_name": "customer_moved_v1",
             "message_template_language": "en"}
    await hook(world, event, "message_template_status_update")
    page = (await world.client.get(PAGE)).json()
    assert page["status"] == "ALMOST_READY" and page["problem"] is True
    templates["customer_moved_v1"].update(status="APPROVED", category="MARKETING")
    await hook(world, {**event, "event": "PENDING"}, "message_template_status_update")
    assert (await world.client.get(PAGE)).json()["problem"] is True
    templates["customer_moved_v1"]["category"] = "UTILITY"
    await hook(world, {**event, "event": "APPROVED"}, "message_template_status_update")
    assert (await world.client.get(PAGE)).json()["status"] == "READY"
    # One text that stops later uses the draft. The others go on.
    templates["customer_confirmed_v1"]["status"] = "PAUSED"
    await hook(world, {**event, "message_template_name": "customer_confirmed_v1",
                       "event": "PAUSED"}, "message_template_status_update")
    world.meta.calls.clear()
    await book(world, start_time="12:00", customer_phone="9876543212")
    assert sent(world) == [] and (await rows(world))[0].error_code == "template"


async def test_existing_templates_are_used_and_get_the_right_address(world):
    await ready(world)
    templates = world.meta.templates["7001"]
    button = templates["customer_moved_v1"]["components"][1]["buttons"][0]
    button["url"] = "https://staging.example/m/{{1}}"
    await world.client.delete(PAGE)
    await connect(world)
    assert world.meta.sent("/message_templates") == []
    edited = world.meta.sent("/" + templates["customer_moved_v1"]["id"])
    assert edited[0].data["components"][1]["buttons"][0]["url"] == "https://typein.co/m/{{1}}"
    assert (await world.client.get(PAGE)).json()["status"] == "ALMOST_READY"


async def test_missing_payment_uses_drafts_until_meta_can_send(world):
    world.meta.answers["/messages"] = [error(131042)]
    await connect(world)
    page = (await world.client.get(PAGE)).json()
    assert page["needs_payment"] and page["status"] == "ALMOST_READY"
    assert page["payment_url"].startswith("https://business.facebook.com/")
    world.meta.health = "BLOCKED"
    await job.run(world.make, world.at)
    assert (await world.client.get(PAGE)).json()["needs_payment"] is True
    world.meta.health = "AVAILABLE"
    await job.run(world.make, world.at)
    assert (await world.client.get(PAGE)).json()["status"] == "READY"
    # Meta often tells it only later, about a message that it accepted.
    await book(world)
    message = (await rows(world))[0]
    assert (await rows(world, CustomerMessageTask))[0].status == "SENT"
    await hook(world, report("failed", message.provider_message_id, 131042))
    assert (await world.client.get(PAGE)).json()["needs_payment"] is True
    assert (await rows(world))[0].error_code == "131042"
    assert (await rows(world, CustomerMessageTask))[0].status == "PENDING"
    world.meta.calls.clear()
    await book(world, start_time="12:00", customer_phone="9876543212")
    assert sent(world) == [] and len(await rows(world)) == 1
    async with world.make() as db:
        assert await db.scalar(select(func.count(MessageLog.id)).where(
            MessageLog.kind == "WHATSAPP_LOST")) == 0


async def test_disconnect_in_typein_and_in_the_app(world):
    await ready(world)
    world.meta.answers["/messages"] = [httpx.ConnectError("no")]
    await book(world)
    assert (await rows(world))[0].status == "QUEUED"
    assert (await world.client.delete(PAGE)).json()["status"] == "NOT_CONNECTED"
    assert [call.path.endswith("/subscribed_apps") for call in world.meta.calls
            if call.method == "DELETE"] == [True]
    assert not any("deregister" in call.path for call in world.meta.calls)
    world.at += timedelta(hours=1)
    await job.run(world.make, world.at)
    assert (await rows(world))[0].status == "SKIPPED"
    assert (await rows(world, CustomerMessageTask))[0].status == "PENDING"

    await connect(world)
    event = {"event": "PARTNER_REMOVED", "waba_info": {"waba_id": "7001"}}
    for _ in range(2):
        await hook(world, event, "account_update")
        await hook(world, {**event, "extra": str(uuid4())}, "account_update")
    page = (await world.client.get(PAGE)).json()
    assert page["status"] == "RECONNECT"
    lost = [row for row in await rows(world, MessageLog) if row.kind == "WHATSAPP_LOST"]
    assert len(lost) == 1 and lost[0].template_name == "email-only"
    async with world.make() as db:
        assert (await db.scalar(select(WhatsAppConnection))).token_encrypted is None
    world.meta.calls.clear()
    await book(world, start_time="12:00", customer_phone="9876543212")
    assert world.meta.calls == []
    # A second loss after a new connection is told again.
    world.at += timedelta(minutes=5)
    await connect(world)
    assert (await world.client.get(PAGE)).json()["status"] == "READY"
    world.meta.answers["/messages"] = [error(190)]
    await book(world, start_time="14:00", customer_phone="9876543213")
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"
    assert len([row for row in await rows(world, MessageLog)
                if row.kind == "WHATSAPP_LOST"]) == 2


# Events of a booking

async def test_store_booking_moved_and_cancelled_by_the_customer(world):
    await ready(world)
    token = (await book(world))["management_token"]
    kind, text, code = sent(world)[0]
    assert kind == "CONFIRMED" and text == (
        "Hi A, your Hair spa at Test Studio is confirmed. It is on Mon, 7 Jan, 10:00 AM. "
        "You can pay ₹1,500 at your visit. Tap the button below to view or change it.")
    assert code.startswith("b-") and code[2:] != token
    assert (await world.client.get(f"/api/v1/manage/{code[2:]}")).status_code == 200
    async with world.make() as db:
        hashes = list(await db.scalars(select(BookingManagementLink.token_hash)))
    assert hashes == [hashlib.sha256(code[2:].encode()).hexdigest()]
    assert (await rows(world, CustomerMessageTask))[0].status == "SENT"
    page = (await world.client.get(f"{API}/message-tasks")).json()
    assert page["total"] == 0

    world.at += timedelta(minutes=1)
    moved = await world.client.post(f"/api/v1/manage/{token}/reschedule", json={
        "new_booking_date": "2030-01-14", "new_start_time": "11:00"})
    assert moved.status_code == 200, moved.text
    world.at += timedelta(minutes=1)
    assert (await world.client.post(f"/api/v1/manage/{token}/cancel")).status_code == 200
    assert (await world.client.post(f"/api/v1/manage/{token}/cancel")).status_code == 400
    messages = sent(world)
    assert [item[0] for item in messages] == ["CONFIRMED", "MOVED", "CANCELLED"]
    assert "The new time is Mon, 14 Jan, 11:00 AM." in messages[1][1]
    assert messages[1][2].startswith("b-")
    assert "It was on Mon, 14 Jan, 11:00 AM." in messages[2][1]
    assert messages[2][2] == "s-glow-studio"
    assert all(call.path.endswith("/8001/messages") and call.data["to"] == PHONE
               for call in world.meta.sent("/messages"))


async def test_advance_payment_received_and_not_received(world):
    await ready(world)
    await change(world, type(world.service), type(world.service).id == world.service.id,
                 advance_token_amount=300, payment_mode="ADVANCE")
    first = await book(world)
    assert first["booking_status"] == "PENDING_PAYMENT" and sent(world) == []
    claim = f"/api/v1/manage/{first['management_token']}/payment-claim"
    for _ in range(2):
        assert (await world.client.post(claim, json={})).status_code == 200
    assert [item[0] for item in sent(world)] == ["RECEIVED"]
    assert sent(world)[0][1] == (
        "Hi A, Test Studio has received your request for Hair spa. It is for Mon, 7 Jan, "
        "10:00 AM. We will check your payment of ₹300. "
        "You will get a message when it is confirmed.")
    booking = await the_booking(world)
    path = f"{API}/bookings/{booking.id}"
    world.at += timedelta(minutes=1)
    for _ in range(2):
        received = await world.client.post(f"{path}/payment/received", json={
            "received": True, "method": "UPI"})
        assert received.status_code == 200, received.text
    assert [item[0] for item in sent(world)] == ["RECEIVED", "CONFIRMED"]
    assert "We received ₹300. ₹1,200 is left to pay at your visit." in sent(world)[1][1]
    world.at += timedelta(minutes=1)
    await world.client.post(f"{path}/cancel")
    assert "We will return your ₹300." in sent(world)[2][1]

    second = await book(world, start_time="12:00", customer_phone="9876543212")
    await world.client.post(
        f"/api/v1/manage/{second['management_token']}/payment-claim", json={})
    booking = await the_booking(world)
    world.at += timedelta(minutes=1)
    for _ in range(2):
        await world.client.post(f"{API}/bookings/{booking.id}/payment/not-received")
    kind, text, code = sent(world)[-1]
    assert (kind, code) == ("NOT_CONFIRMED", "s-glow-studio") and len(sent(world)) == 5
    assert "could not find your payment for Hair spa, so it is not confirmed." in text
    assert "The amount was ₹300." in text


async def test_owner_booking_series_move_and_cancel(world):
    await ready(world)
    booking = {**booking_payload(str(world.service.id), booking_date="2030-01-07"),
               "whatsapp_consent": True, "request_id": str(uuid4())}
    for _ in range(2):
        answer = await world.client.post("/api/v1/bookings/manual", json=booking)
        assert answer.status_code == 201, answer.text
        assert answer.json()["sends_message"] is True
    assert [item[0] for item in sent(world)] == ["CONFIRMED"]
    identifier = (await the_booking(world)).id
    world.at += timedelta(minutes=1)
    move = {"new_booking_date": "2030-01-14", "new_start_time": "11:00", "customer_agreed": True}
    for _ in range(2):
        assert (await world.client.post(
            f"{API}/bookings/{identifier}/reschedule", json=move)).status_code == 200
    assert [item[0] for item in sent(world)] == ["CONFIRMED", "MOVED"]

    world.meta.calls.clear()
    series = {"request_id": str(uuid4()), "weekdays": [0], "count": 4, "booking": {
        **booking, "start_time": "15:00", "customer_phone": "9876543212",
        "request_id": str(uuid4())}}
    for _ in range(2):
        answer = await world.client.post("/api/v1/bookings/series", json=series)
        assert answer.status_code == 201, answer.text
    assert len(sent(world)) == 1
    assert "The first of 4 visits is on Mon, 7 Jan, 3:00 PM." in sent(world)[0][1]
    waiting = [task for task in await rows(world, CustomerMessageTask)
               if task.status == "PENDING"]
    assert waiting == []
    async with world.make() as db:
        second = (await db.scalars(select(Booking.id).where(
            Booking.series_id.is_not(None)).order_by(Booking.booking_date))).all()[1]
    world.at += timedelta(minutes=1)
    await world.client.post(f"{API}/bookings/{second}/cancel", json={
        "reason": "CUSTOMER_REQUEST", "this_and_later": True})
    assert len(sent(world)) == 2
    assert "3 visits are cancelled, the first one on Mon, 14 Jan, 3:00 PM." in sent(world)[1][1]


async def test_free_trial_clinic_and_another_person(world):
    await ready(world)
    await change(world, type(world.service), type(world.service).id == world.service.id,
                 is_free_demo=True, price=0)
    await book(world, for_other_name="Mia")
    text = sent(world)[0][1]
    assert "your Hair spa for Mia at" in text and "It is a free trial." in text
    await change(world, Merchant, Merchant.id == world.owner.id,
                 business_vertical="BEAUTY_CLINIC")
    token = (await book(world, start_time="12:00", customer_phone="9876543212"))[
        "management_token"]
    world.at += timedelta(minutes=1)
    await world.client.post(f"/api/v1/manage/{token}/cancel")
    assert len(sent(world)) == 3
    assert all("your visit at Test Studio" in item[1] and "Hair" not in item[1]
               for item in sent(world)[1:])


async def test_class_cancelled_tells_every_student_once(world):
    await ready(world)
    async with world.make() as db:
        yoga = await service(db, world.owner.id, mode=BookingMode.BATCH, title="Yoga",
                             advance="0", capacity=10)
        from datetime import time
        batch = BatchSchedule(merchant_id=world.owner.id, service_id=yoga.id, day_of_week=1,
                              start_time=time(7), end_time=time(8), max_capacity=10)
        db.add(batch)
        await db.commit()
    world.service = yoga
    for phone in ("9876543211", "9876543212"):
        await book(world, customer_phone=phone, batch_schedule_id=str(batch.id))
    assert [item[0] for item in sent(world)] == ["CONFIRMED"] * 2
    world.at += timedelta(minutes=1)
    plan = {"action": "create", "request_id": str(uuid4()), "draft": {
        "kind": "CANCEL_SESSION", "booking_date": "2030-01-07",
        "batch_schedule_id": str(batch.id)}}
    preview = await world.client.post(f"{API}/schedule-exceptions/preview", json=plan)
    assert preview.status_code == 200, preview.text
    done = await world.client.post(f"{API}/schedule-exceptions/confirm", json={
        "operation": plan, "preview_hash": preview.json()["preview_hash"],
        "confirm_cancellations": True})
    assert done.status_code in {200, 201}, done.text
    assert sorted(call.data["to"] for call in world.meta.sent("/messages")[2:]) == [
        "919876543211", "919876543212"]
    assert all("your Yoga at Test Studio is cancelled" in item[1] for item in sent(world)[2:])


# Plans

async def plan_offer(world, **changes):
    offer = {"name": "Monthly hair care", "kind": "SESSIONS", "price": "2000", "sessions": 5,
             "valid_days": 30, "service_ids": [str(world.service.id)], "show_on_store": True,
             "request_id": str(uuid4()), **changes}
    answer = await world.client.post(f"{API}/plan-offers", json=offer)
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


async def join(world, offer, phone="9876543211"):
    world.at += timedelta(seconds=1)
    answer = await world.client.post(f"/api/v1/storefront/glow-studio/plans/{offer}", json={
        "customer_name": "Anita Rao", "customer_phone": phone, "starts_on": "2030-01-07"})
    assert answer.status_code == 201, answer.text
    return answer.json()["token"]


async def owner_plan(world, status):
    page = (await world.client.get(f"{API}/plans", params={"status": status})).json()
    items = page["items"] if isinstance(page, dict) else page
    return items[0]["id"]


async def test_plan_request_payment_and_decisions(world):
    await ready(world)
    offer = await plan_offer(world)
    token = await join(world, offer)
    assert sent(world)[0][:2] == ("RECEIVED", (
        "Hi Anita, Test Studio has received your request for Monthly hair care. "
        "It starts on 7 Jan. You will get a message when it is confirmed."))
    code = sent(world)[0][2]
    assert code.startswith("p-")
    assert (await world.client.get(f"/api/v1/plans/{code[2:]}")).status_code == 200
    async with world.make() as db:
        assert hashlib.sha256(code[2:].encode()).hexdigest() in set(
            await db.scalars(select(PlanLink.token_hash)))
        plan_id = await db.scalar(select(CustomerMessage.client_plan_id))
    world.at += timedelta(minutes=1)
    for _ in range(2):
        await world.client.post(f"/api/v1/plans/{token}/payment-claim", json={})
    assert [item[0] for item in sent(world)] == ["RECEIVED", "RECEIVED"]
    assert "We will check your payment of ₹2,000." in sent(world)[1][1]
    world.at += timedelta(minutes=1)
    paid = {"action": "RECEIVED", "payment": {
        "amount": "2000", "method": "UPI", "request_id": str(uuid4())}}
    for _ in range(2):
        answer = await world.client.post(f"{API}/plans/{plan_id}/decision", json=paid)
        # The message goes by itself, so the owner app gets no draft to offer.
        assert answer.status_code == 200 and "can_prepare_message" not in answer.json()
    confirmed = [item for item in sent(world) if item[0] == "CONFIRMED"]
    assert "your Monthly hair care at Test Studio is confirmed. 5 sessions are left, " \
           "to use by 6 Feb." in confirmed[0][1]

    world.meta.calls.clear()
    token = await join(world, offer, "9876543212")
    await world.client.post(f"/api/v1/plans/{token}/payment-claim", json={})
    async with world.make() as db:
        plan_id = await db.scalar(select(CustomerMessage.client_plan_id).order_by(
            CustomerMessage.created_at.desc()).limit(1))
    world.at += timedelta(minutes=1)
    for _ in range(2):
        await world.client.post(
            f"{API}/plans/{plan_id}/decision", json={"action": "NOT_RECEIVED"})
    kind, text, code = sent(world)[-1]
    assert (kind, code) == ("NOT_CONFIRMED", "s-glow-studio") and "₹2,000" in text

    await change(world, Merchant, Merchant.id == world.owner.id, upi_id=None, upi_payee_name=None,
                 business_vertical="HEALTH_WELLNESS")
    world.meta.calls.clear()
    await join(world, offer, "9876543213")
    async with world.make() as db:
        plan_id = await db.scalar(select(CustomerMessage.client_plan_id).order_by(
            CustomerMessage.created_at.desc()).limit(1))
    world.at += timedelta(minutes=1)
    await world.client.post(f"{API}/plans/{plan_id}/decision", json={"action": "DECLINE"})
    assert [item[0] for item in sent(world)] == ["RECEIVED", "CANCELLED"]


async def test_owner_gives_a_plan_and_ends_it(world):
    await ready(world)
    offer = await plan_offer(world)
    async with world.make() as db:
        client = Customer(merchant_id=world.owner.id, full_name="Anita Rao",
                          phone_number=f"+{PHONE}", messages_ok_at=FIXED_NOW)
        db.add(client)
        await db.flush()
        person = Person(merchant_id=world.owner.id, customer_id=client.id, name="Anita Rao")
        db.add(person)
        await db.commit()
    given = {"offer_id": offer, "person_id": str(person.id), "starts_on": "2030-01-07",
             "request_id": str(uuid4()),
             "payment": {"amount": "2000", "method": "CASH", "request_id": str(uuid4())}}
    for _ in range(2):
        plan = await world.client.post(f"{API}/plans", json=given)
        assert plan.status_code == 201, plan.text
    assert [item[0] for item in sent(world)] == ["CONFIRMED"]
    token = sent(world)[0][2][2:]
    for day, start in (("2030-01-14", "10:00"), ("2030-01-14", "12:00")):
        world.at += timedelta(minutes=1)
        booked = await world.client.post("/api/v1/plans/book", json={
            "token": token, "service_id": str(world.service.id), "booking_date": day,
            "start_time": start})
        assert booked.status_code == 201, booked.text
    assert len(sent(world)) == 3
    async with world.make() as db:
        visits = [str(item) for item in await db.scalars(select(Booking.id))]
    world.at += timedelta(minutes=1)
    ended = await world.client.post(f"{API}/plans/{plan.json()['id']}/end", json={
        "last_day": "2030-01-07", "keep": [], "cancel": visits})
    assert ended.status_code == 200, ended.text
    assert len(sent(world)) == 4 and "2 visits are cancelled" in sent(world)[3][1]
    assert not [task for task in await rows(world, CustomerMessageTask)
                if task.status == "PENDING"]


# Sending rules

async def test_not_connected_no_permission_and_locked_keep_the_draft(world):
    await book(world)
    assert world.meta.calls == [] and await rows(world) == []
    assert (await rows(world, CustomerMessageTask))[0].status == "PENDING"
    await ready(world)
    async with world.make() as db:
        await db.execute(update(Customer).values(messages_stopped_at=world.at,
                                                 messages_ok_at=world.at - timedelta(days=1)))
        await db.commit()
    booking = await the_booking(world)
    await world.client.post(f"{API}/bookings/{booking.id}/cancel")
    assert sent(world) == [] and await rows(world) == []


async def test_locked_business_sends_nothing(world):
    await ready(world)
    world.meta.answers["/messages"] = [httpx.ConnectError("no")]
    await book(world)
    await change(world, Merchant, Merchant.id == world.owner.id,
                 trial_ends_at=world.at - timedelta(days=1), subscription_status="trialing")
    world.meta.calls.clear()
    world.at += timedelta(minutes=10)
    await job.run(world.make, world.at)
    assert sent(world) == [] and (await rows(world))[0].error_code == "not_allowed"
    assert (await rows(world, CustomerMessageTask))[0].status == "PENDING"


async def test_retry_lost_answer_and_rejection(world):
    await ready(world)
    world.meta.answers["/messages"] = [error(130429), httpx.ConnectError("no")]
    await book(world)
    row = (await rows(world))[0]
    assert (row.status, row.attempts, row.error_code) == ("QUEUED", 1, "130429")
    async with world.make() as db:
        assert await db.scalar(select(func.count()).select_from(BookingManagementLink)) == 0
    await job.run(world.make, world.at)
    assert (await rows(world))[0].attempts == 1
    for minutes in (2, 6):
        world.at += timedelta(minutes=minutes)
        assert (await job.run(world.make, world.at))["customer_messages_due"] == 1
    assert (await rows(world))[0].status == "SENT" and len(sent(world)) == 3

    # A lost answer is never sent again. Meta's report settles it.
    world.meta.answers["/messages"] = [httpx.ReadTimeout("lost")]
    await book(world, start_time="12:00", customer_phone="9876543212")
    lost = (await rows(world))[1]
    assert lost.status == "UNKNOWN"
    assert (await rows(world, CustomerMessageTask))[1].status == "PENDING"
    world.at += timedelta(hours=3)
    await job.run(world.make, world.at)
    assert len(sent(world)) == 4
    await hook(world, report("delivered", "wamid.lost", biz_opaque_callback_data=str(lost.id)))
    lost = (await rows(world))[1]
    assert (lost.status, lost.provider_message_id) == ("DELIVERED", "wamid.lost")
    assert (await rows(world, CustomerMessageTask))[1].status == "SENT"

    world.meta.answers["/messages"] = [error(131026)]
    await book(world, start_time="14:00", customer_phone="9876543213")
    failed = (await rows(world))[2]
    assert (failed.status, failed.error_code) == ("FAILED", "131026")
    assert (await rows(world, CustomerMessageTask))[2].status == "PENDING"
    async with world.make() as db:
        kinds = set(await db.scalars(select(MessageLog.kind)))
    assert kinds == {"OWNER_NEW_BOOKING"}


async def test_stopped_process_never_sends_twice_and_two_workers_send_once(world):
    await ready(world)
    world.meta.answers["/messages"] = [httpx.ConnectError("no")]
    await book(world)
    row = (await rows(world))[0]
    world.at += timedelta(minutes=2)
    await asyncio.gather(*(customer_sends.send_customer_message(row.id) for _ in range(3)))
    assert len(sent(world)) == 2
    await change(world, CustomerMessage, CustomerMessage.id == row.id, status="SENDING",
                 locked_until=world.at + timedelta(minutes=3))
    world.at += timedelta(minutes=5)
    await job.run(world.make, world.at)
    assert (await rows(world))[0].status == "UNKNOWN" and len(sent(world)) == 2


async def test_old_news_is_never_sent_after_new_news(world):
    await ready(world)
    world.meta.answers["/messages"] = [httpx.ConnectError("no"), httpx.ConnectError("no")]
    token = (await book(world))["management_token"]
    world.at += timedelta(seconds=20)
    await world.client.post(f"/api/v1/manage/{token}/cancel")
    world.meta.calls.clear()
    world.at += timedelta(minutes=5)
    await job.run(world.make, world.at)
    assert [item[0] for item in sent(world)] == ["CANCELLED"]
    assert [(row.kind, row.status, row.error_code) for row in await rows(world)] == [
        ("CONFIRMED", "SKIPPED", "newer"), ("CANCELLED", "SENT", None)]
    # A visit that already started is not confirmed any more, and a used draft is not repeated.
    world.meta.answers["/messages"] = [httpx.ConnectError("no")] * 2
    await book(world, start_time="12:00", customer_phone="9876543212")
    await book(world, start_time="14:00", customer_phone="9876543213")
    task = next(item for item in (await world.client.get(
        f"{API}/message-tasks")).json()["items"] if "2:00 PM" in item["when"])
    await world.client.post(f"{API}/message-tasks/{task['id']}/status", json={"status": "OPENED"})
    world.meta.calls.clear()
    world.at = FIXED_NOW + timedelta(days=1, hours=7)
    await change(world, CustomerMessage, CustomerMessage.status == "QUEUED",
                 created_at=world.at - timedelta(hours=1), next_attempt_at=world.at)
    await change(world, CustomerMessageTask, CustomerMessageTask.status == "OPENED",
                 closed_at=world.at)
    await job.run(world.make, world.at)
    assert sent(world) == []
    assert {row.error_code for row in (await rows(world))[2:]} == {"changed", "owner_did_it"}


async def test_delivery_reports_line_on_the_booking_and_reopened_draft(world):
    await ready(world)
    await book(world)
    booking, message = await the_booking(world), (await rows(world))[0]

    async def line():
        page = await world.client.get(f"{API}/bookings/{booking.id}")
        return page.json()["auto_message"]["status"]

    assert await line() == "SENT"
    for status, shown in (("read", "READ"), ("delivered", "READ"), ("failed", "READ")):
        await hook(world, report(status, message.provider_message_id))
        assert await line() == shown
    await book(world, start_time="12:00", customer_phone="9876543212")
    booking, message = await the_booking(world), (await rows(world))[1]
    # The number of another business can never change this message.
    await hook(world, report("failed", message.provider_message_id, 131026, phone="8055"))
    assert await line() == "SENT"
    await hook(world, report("failed", message.provider_message_id, 131026))
    assert await line() == "NOT_SENT"
    tasks = await rows(world, CustomerMessageTask)
    assert [task.status for task in tasks] == ["SENT", "PENDING"]


async def test_stop_once_and_normal_chats_leave_no_trace(world):
    await ready(world)
    await book(world)
    world.meta.calls.clear()
    for text in ("Hello, can I come earlier?", "please stop by", "stopped"):
        await hook(world, chat(text))
    await hook(world, chat("STOP", sender="919000000099"))
    echo = {"metadata": {"phone_number_id": "8001"}, "message_echoes": [{"id": "e1"}]}
    await hook(world, echo, "smb_message_echoes")
    await hook(world, {"metadata": {"phone_number_id": "8001"}, "history": [{}]}, "history")
    assert world.meta.calls == [] and await rows(world, MetaInboundMessage) == []
    await hook(world, chat(" Stop. "))
    await hook(world, chat("STOP"))
    replies = world.meta.sent("/messages")
    assert len(replies) == 1 and replies[0].data["to"] == PHONE
    assert "automatic messages from Test Studio" in replies[0].data["text"]["body"]
    booking = await the_booking(world)
    world.meta.calls.clear()
    await world.client.post(f"{API}/bookings/{booking.id}/cancel")
    assert world.meta.calls == [] and await rows(world, MetaInboundMessage) == []


async def test_two_businesses_never_use_each_others_number(world):
    await ready(world)
    first = world.service
    async with world.make() as db:
        other = await merchant(db, slug="other-studio", email="other@example.com")
        other.trial_ends_at = FIXED_NOW + timedelta(days=200)
        other.business_name = "Other Studio"
        second = await service(db, other.id, advance="0", title="Nails")
        db.add(monday_hours(other.id))
        await db.commit()
    world.meta.number("other-code", "7002", "8002", "+91 90000 00002")
    sign_in(other)
    assert (await connect(world, "other-code", "7002", "8002")).status_code == 200
    world.meta.calls.clear()
    world.service = second
    await book(world)
    world.service = first
    await book(world)
    calls = world.meta.sent("/messages")
    assert [(call.path.split("/")[-2], call.token) for call in calls] == [
        ("8002", "other-code"), ("8001", "glow-code")]
    # STOP to one business leaves the other one alone.
    await hook(world, chat("STOP", phone="8002"), account="7002")
    async with world.make() as db:
        stopped = dict((await db.execute(select(
            Customer.merchant_id, Customer.messages_stopped_at))).all())
    assert stopped[other.id] and stopped[world.owner.id] is None
    messages = {row.merchant_id: row for row in await rows(world)}
    await hook(world, report("failed", messages[world.owner.id].provider_message_id, 131026,
                             phone="8002", biz_opaque_callback_data=str(
                                 messages[world.owner.id].id)), account="7002")
    assert (await rows(world))[1].status == "SENT"
    booking = await the_booking(world)
    assert booking.merchant_id == world.owner.id
    assert (await world.client.get(f"{API}/bookings/{booking.id}")).status_code == 404


async def test_job_errors_never_reach_the_owner_alerts(world, monkeypatch):
    await ready(world)
    world.meta.answers["/messages"] = [httpx.ConnectError("no")]
    await book(world)
    world.at += timedelta(minutes=5)

    async def broken(*_):
        raise RuntimeError("private words")

    monkeypatch.setattr(customer_sends, "_claim", broken)
    result = await job.run(world.make, world.at)
    assert result["customer_messages_errors"] == 1 and "private" not in json.dumps(result)


