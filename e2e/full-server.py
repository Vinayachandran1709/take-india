"""Isolated real API/PostgreSQL runner. NOT an application entrypoint.

Only external providers and the clock are doubled. No app routes, auth or DB
operations are mocked. Owner authorization and owner-applied schema are mandatory.
"""

import asyncio
import hashlib
import hmac
import inspect
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
NONCE = os.environ.get("TYPEIN_FULL_NONCE", "")
TARGET = os.environ.get("TYPEIN_E2E_TARGET")
if TARGET not in {"diagnose", "full"}:
    raise SystemExit("FULL_LOCAL=REFUSED explicit recovery target required")
if not re.fullmatch(r"[0-9a-f]{64}", NONCE):
    raise SystemExit("FULL_LOCAL=REFUSED guarded runner required")
# Metadata-only guard, before importing any app/database/provider fixture.
checked = subprocess.run(["node", str(ROOT / "e2e/local-target.cjs"), "runtime", TARGET],
                         cwd=ROOT, capture_output=True, check=False)
if checked.returncode:
    raise SystemExit("FULL_LOCAL=REFUSED exact owner target/schema authorization")
PORT = json.loads(checked.stdout)["port"]

NOW = datetime(2030, 1, 1, tzinfo=UTC)
runtime_keys = {name: secrets.token_urlsafe(48) for name in (
    "JWT_SECRET_KEY", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET", "WHATSAPP_API_TOKEN",
    "WHATSAPP_APP_SECRET", "WHATSAPP_WEBHOOK_VERIFY_TOKEN", "META_APP_SECRET",
    "META_WEBHOOK_VERIFY_TOKEN", "RESEND_API_KEY", "TURNSTILE_SECRET_KEY")}
os.environ.update(runtime_keys)
os.environ.update({"ENVIRONMENT": "test", "TAKE_INDIA_ENV_FILE": str(ROOT / "__NO_ENV_FILE__"),
    "DATABASE_URL": f"postgresql+asyncpg://typein_e2e@127.0.0.1:{PORT}/typein_mvp_e2e",
    "PUBLIC_API_URL": "http://127.0.0.1:3999", "PUBLIC_STOREFRONT_URL": "http://127.0.0.1:3300",
    "PUBLIC_DASHBOARD_URL": "http://127.0.0.1:3517", "EMAIL_FROM": "typein <test@example.com>",
    "CORS_ORIGINS": "http://127.0.0.1:3517,http://127.0.0.1:3300",
    "RAZORPAY_KEY_ID": "rzp_test_synthetic", "RAZORPAY_PLAN_ID": "plan_synthetic",
    "WHATSAPP_PHONE_NUMBER_ID": "synthetic_sender", "WHATSAPP_BUSINESS_ACCOUNT_ID": "synthetic_waba",
    "WHATSAPP_PUBLIC_NUMBER": "919000000099",
    "APP_REVISION": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                  capture_output=True, text=True, check=True).stdout.strip()})
if Path(os.environ["TAKE_INDIA_ENV_FILE"]).exists():
    raise SystemExit("FULL_LOCAL=REFUSED environment-file marker exists")

original_connect = socket.socket.connect


def connect(sock, address):
    caller = inspect.currentframe().f_back
    if caller.f_code.co_name == "_fallback_socketpair" and caller.f_code.co_filename == socket.__file__:
        return original_connect(sock, address)
    if (not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1"}
            or address[1] not in {PORT, 3999}):
        raise RuntimeError("FULL_LOCAL=REFUSED outbound connection")
    return original_connect(sock, address)


socket.socket.connect = connect
socket.socket.connect_ex = lambda *_: (_ for _ in ()).throw(
    RuntimeError("FULL_LOCAL=REFUSED alternate outbound connection"))
sys.path.insert(0, str(ROOT / "backend"))

import asyncpg
import httpx
import uvicorn
from app.api.dependencies import get_clock
from app.core import auth_limits, booking_limits, observability
from app.core.auth_limits import AuthRateLimiter
from app.core.database import SessionLocal, engine
from app.models import BillingPayment, Booking, Merchant, MessageLog, Service
from app.services import demo_stores, media, owner_alerts
from app.services.demo_upkeep import create_demo_stores
from app.services.trial_reminders import run_trial_reminders
from app.jobs import data_deletion
from app.v1_main import app
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from server_diagnostics import (
    ROUTES, conflict_observation, database_diagnostic, handled_schedule_conflict, safe_exception,
    schedule_route_template, handled_slug_conflict,
)
from sqlalchemy import event, select, text

real_pg_connect = asyncpg.connect


async def isolated_pg_connect(*args, **kwargs):
    if (args or kwargs.get("dsn") or kwargs.get("host") != "127.0.0.1"
            or kwargs.get("port") != PORT or kwargs.get("database") != "typein_mvp_e2e"
            or kwargs.get("user") != "typein_e2e" or kwargs.get("password") not in {None, ""}):
        raise RuntimeError("FULL_LOCAL=REFUSED database connection target")
    return await real_pg_connect(**kwargs)


asyncpg.connect = isolated_pg_connect

logging.getLogger().setLevel(logging.WARNING)
for name in ("httpx", "httpcore", "uvicorn.access"):
    logging.getLogger(name).disabled = True


class State:
    def __init__(self):
        self.active = 0
        self.now = NOW
        self.messages = []
        self.emails = []
        self.subscriptions = {}
        self.mail_keys = {}
        self.failed_whatsapp = False
        self.whatsapp_error_code = None
        self.whatsapp_attempts = []
        self.failures = []
        self.handled_schedule_conflicts = 0
        self.conflict_observations = {}


state = State()
current_route = ContextVar("local_static_route", default="other")
pending_database_errors = ContextVar("local_pending_database_errors", default=None)


def capture_failure(exc):
    value = safe_exception(exc, current_route.get())
    if value not in state.failures and len(state.failures) < 20:
        state.failures.append(value)


# Observe errors through the existing error-reporting boundary/SQLAlchemy event.
# No production handler or real DB operation is replaced.
observability._capture = capture_failure
def observe_database_error(context):
    pending = pending_database_errors.get()
    if pending is None:
        capture_failure(context.original_exception)
    else:
        pending.append(database_diagnostic(context.original_exception, current_route.get()))


event.listen(engine.sync_engine, "handle_error", observe_database_error)
logger = logging.getLogger(__name__)
app.dependency_overrides[get_clock] = lambda: lambda: state.now
owner_alerts.utc_now = lambda: state.now


class PhotoStorage:
    def __init__(self):
        self.objects = {}

    def put(self, key, content, *, content_type="image/webp"):
        self.objects[key] = content

    def delete(self, key):
        self.objects.pop(key, None)

    def read(self, key, *, head=False):
        content = self.objects.get(key)
        if content is None:
            return None
        etag = '"' + hashlib.sha256(content).hexdigest() + '"'
        return media.StoredPhoto(b"" if head else content, len(content), etag)


photo_storage = PhotoStorage()
media.get_storage = lambda: photo_storage
RealClient = httpx.AsyncClient


def external(request):
    host, path = request.url.host, request.url.path
    payload = json.loads(request.content or b"{}")
    if host == "challenges.cloudflare.com" and path == "/turnstile/v0/siteverify":
        success = isinstance(payload.get("response"), str) and payload["response"].startswith("synthetic-")
        return httpx.Response(200, json={"success": success, "hostname": "127.0.0.1",
            "action": "booking", "challenge_ts": state.now.isoformat()})
    if host == "api.resend.com" and path == "/emails":
        key = request.headers.get("idempotency-key")
        if key and key in state.mail_keys:
            return httpx.Response(200, json={"id": state.mail_keys[key]})
        identifier = f"synthetic-email-{uuid4()}"
        match = re.search(r"http://127\.0\.0\.1:3517/reset-password#token=[A-Za-z0-9_-]{43}",
                          payload.get("text", ""))
        verify = re.search(
            r"http://127\.0\.0\.1:3517/verify-email#token=[A-Za-z0-9_-]{43}",
            payload.get("text", ""),
        )
        state.emails.append({"to": payload["to"], "subject": payload["subject"],
                             "reset_url": match.group(0) if match else None,
                             "verify_url": verify.group(0) if verify else None})
        if key:
            state.mail_keys[key] = identifier
        return httpx.Response(200, json={"id": identifier})
    if host == "graph.facebook.com" and path.endswith("/synthetic_sender/messages"):
        if payload.get("type") == "text":
            state.redirects += 1
            return httpx.Response(200,json={"messages":[{"id":str(uuid4())}]})
        state.whatsapp_attempts.append({"template": payload["template"]["name"],
            "recipient": payload["to"]})
        if state.failed_whatsapp or state.whatsapp_error_code:
            return httpx.Response(400, json={"error": {"code": state.whatsapp_error_code or 131026}})
        identifier = f"wamid.synthetic.{uuid4()}"
        state.messages.append({"id": identifier, "recipient": payload["to"],
            "template": payload["template"]["name"],
            "language": payload["template"]["language"]["code"],
            "parameters": [item["text"] for item in payload["template"]["components"][0]["parameters"]]})
        return httpx.Response(200, json={"messages": [{"id": identifier}]})
    if host == "api.razorpay.com":
        if path == "/v1/plans/plan_synthetic" and request.method == "GET":
            return httpx.Response(200, json={"id": "plan_synthetic", "period": "monthly",
                "interval": 1, "item": {"amount": 199900, "currency": "INR"}})
        if path == "/v1/subscriptions" and request.method == "POST":
            identifier = f"sub_{uuid4().hex[:16]}"
            state.subscriptions[identifier] = {**payload, "id": identifier, "status": "created",
                                                "paid_count": 0}
            return httpx.Response(200, json=state.subscriptions[identifier])
        identifier = path.split("/")[3] if path.startswith("/v1/subscriptions/") else ""
        record = state.subscriptions.get(identifier)
        if record is not None:
            if path.endswith("/cancel") and not payload.get("cancel_at_cycle_end"):
                record["status"] = "cancelled"
            return httpx.Response(200, json=record)
    raise RuntimeError("FULL_LOCAL=REFUSED unexpected provider request")


def captured_client(*args, **kwargs):
    if "transport" in kwargs:
        raise RuntimeError("FULL_LOCAL=REFUSED unexpected application transport")
    return RealClient(*args, **kwargs, transport=httpx.MockTransport(external))


httpx.AsyncClient = captured_client
control = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
control.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:3517"],
    allow_credentials=False, allow_methods=["POST", "GET"], allow_headers=["Content-Type", "X-Control-Key"])


@control.middleware("http")
async def restricted(request, call_next):
    if (request.url.path != "/health" and not hmac.compare_digest(
        request.headers.get("x-control-key", ""), NONCE)):
        return JSONResponse({"error": "Unauthorized local control"}, status_code=403)
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001 -- privacy boundary, never log payload-bearing errors.
        logger.warning("Isolated control failed: %s", type(exc).__name__)
        return JSONResponse({"error": "Isolated control failure"}, status_code=500)


@control.get("/health")
async def health():
    return {"mode": "authorized-local-provider-doubles"}


@control.post("/scenario")
async def scenario():
    await idle()
    state.now = NOW
    state.messages, state.emails, state.mail_keys = [], [], {}
    state.failed_whatsapp = False
    state.whatsapp_error_code = None
    state.whatsapp_attempts = []
    state.redirects = 0
    state.failures = []
    state.handled_schedule_conflicts = 0
    state.conflict_observations = {}
    photo_storage.objects.clear()
    auth_limits.limiter = AuthRateLimiter()
    booking_limits.creation_limiter = AuthRateLimiter()
    demo_stores.demo_limiter = AuthRateLimiter()
    return {"now": state.now.isoformat()}


@control.post("/idle")
async def idle():
    async with asyncio.timeout(10):
        while state.active:
            await asyncio.sleep(0.01)
    return {"idle": True}


@control.post("/clock")
async def clock(request: Request):
    data = await request.json()
    chosen = datetime.fromisoformat(data["now"])
    if chosen.utcoffset() is None or not NOW <= chosen <= NOW + timedelta(days=180):
        return JSONResponse({"error": "Clock outside isolated window"}, status_code=400)
    state.now = chosen
    return {"now": state.now.isoformat()}


@control.post("/demo-stores")
async def create_demo():
    async with SessionLocal() as db:
        report = await create_demo_stores(db, state.now)
        await db.commit()
    return report


@control.post("/provider-mode")
async def provider_mode(request: Request):
    data = await request.json()
    code = data.get("whatsapp_error_code")
    if code not in {None, 131026, 132015, 130429}:
        return JSONResponse({"error": "Unknown synthetic provider mode"}, status_code=400)
    state.failed_whatsapp = data.get("failed_whatsapp") is True
    state.whatsapp_error_code = code
    return {"configured": True}


@control.get("/inbox")
async def inbox():
    return {"messages": state.messages, "emails": state.emails, "whatsapp_attempts": state.whatsapp_attempts}


@control.get("/diagnostics")
async def diagnostics():
    return state.failures


@control.get("/subscriptions")
async def subscription_metadata():
    return [{key: value for key, value in record.items() if key in {
        "id", "plan_id", "start_at", "quantity", "total_count", "status", "paid_count"}}
        for record in state.subscriptions.values()]


@control.post("/snapshot")
async def snapshot(request: Request):
    merchant_id = UUID((await request.json())["merchant_id"])
    async with SessionLocal() as db:
        merchant = await db.scalar(select(Merchant).where(Merchant.id == merchant_id))
        if merchant is None:
            return JSONResponse({"error": "Synthetic merchant not found"}, status_code=404)
        bookings = list(await db.scalars(select(Booking).where(Booking.merchant_id == merchant_id)))
        logs = list(await db.scalars(select(MessageLog).where(MessageLog.merchant_id == merchant_id)))
        payments = list(await db.scalars(select(BillingPayment).where(
            BillingPayment.merchant_id == merchant_id)))
        inbox_counts = (await db.execute(text("""SELECT
            (SELECT count(*) FROM whatsapp_webhook_events),
            (SELECT count(*) FROM meta_webhook_events)"""))).one()
        return {"conflict_observations": state.conflict_observations,
                "handled_schedule_conflicts": state.handled_schedule_conflicts, "bookings": [{"id": str(b.id), "reference": b.booking_reference,
            "status": b.booking_status, "advance": b.advance_status, "refund_due": b.refund_due,
            "demo": b.is_demo, "paid": str(b.amount_paid)} for b in bookings],
            "logs": [{"booking_id": str(m.booking_id), "template": m.template_name, "kind": m.kind,
                      "recipient": m.recipient,
                      "status": m.status, "attempts": m.attempts,
                      "provider_id": m.provider_message_id} for m in logs],
            "payment_count": len(payments), "auth_version": merchant.auth_version,
            "inbox_counts": {"whatsapp": inbox_counts[0], "meta": inbox_counts[1]}}


@control.post("/legacy-policy-fixture")
async def legacy_policy_fixture(request: Request):
    # Specific historical fixture unavailable through current APIs. This runner
    # is outside the product/Docker and requires the exact local-write approval.
    identifier = UUID((await request.json())["merchant_id"])
    async with SessionLocal() as db:
        merchant = await db.scalar(select(Merchant).where(Merchant.id == identifier).with_for_update())
        services = list(await db.scalars(select(Service).where(Service.merchant_id == identifier)
                                        .order_by(Service.id)))
        booked = await db.scalar(select(Booking.id).where(Booking.merchant_id == identifier).limit(1))
        if (merchant is None or not merchant.slug.startswith("synthetic-")
                or not merchant.email.endswith("@example.com") or len(services) != 2 or booked):
            return JSONResponse({"error": "Historical synthetic fixture prerequisite"}, status_code=400)
        merchant.change_cutoff_hours = None
        for index, service in enumerate(services):
            service.allow_cancellations = index == 0
            service.cancel_cutoff_hours = 24 if index == 0 else 6
            service.reschedule_cutoff_hours = 12 if index == 0 else 6
        await db.commit()
        return {"cancel_service_id": str(services[0].id)}


async def webhook(path, body, *, bad=False, event_id=None):
    raw = json.dumps(body, separators=(",", ":")).encode()
    billing = path.endswith("razorpay")
    key = runtime_keys["RAZORPAY_WEBHOOK_SECRET" if billing else "WHATSAPP_APP_SECRET"]
    digest = hmac.new(key.encode(), raw, hashlib.sha256).hexdigest()
    if bad:
        digest = "0" * 64
    headers = {"Content-Type": "application/json"}
    if billing:
        headers.update({"X-Razorpay-Signature": digest, "X-Razorpay-Event-Id": event_id or str(uuid4())})
    else:
        headers["X-Hub-Signature-256"] = "sha256=" + digest
    async with RealClient(timeout=10, follow_redirects=False) as client:
        result = await client.post(f"http://127.0.0.1:3999/api/v1/webhooks/{path}",
                                   content=raw, headers=headers)
    return {"http_status": result.status_code, "result": result.json()}


@control.post("/verify-alert-phone")
async def verify_alert_phone(request: Request):
    data = await request.json()
    code, phone = data.get("code", ""), data.get("phone", "")
    if not re.fullmatch(r"[A-Z2-9]{6}", code) or not re.fullmatch(r"9190000000[0-9]{2}", phone):
        return JSONResponse({"error": "Invalid synthetic contact"}, status_code=400)
    message = {"type": "text", "from": phone, "id": str(uuid4()),
               "timestamp": str(int(datetime.now(UTC).timestamp())), "text": {"body": f"VERIFY {code}"}}
    value = {"metadata": {"phone_number_id": "synthetic_sender"},
             "messaging_product": "whatsapp", "messages": [message], "contacts": [{"wa_id": phone}]}
    result = await webhook("whatsapp", {"object": "whatsapp_business_account", "entry": [
        {"id": "synthetic_waba", "changes": [{"field": "messages", "value": value}]},
    ]})
    return {"http_status": result["http_status"]}


@control.post("/stage-1-reminders")
async def stage_1_reminders(request: Request):
    data = await request.json()
    identifier = UUID(data["merchant_id"])
    async with SessionLocal() as db, db.begin():
        merchant = await db.get(Merchant, identifier)
        if not merchant or not merchant.slug.startswith("synthetic-") or not merchant.email.endswith("@example.com"):
            return JSONResponse({"error": "Synthetic merchant required"}, status_code=400)
        return {"created": await owner_alerts.create_payment_reminders(db, state.now)}


@control.post("/stage-1-forget-customer")
async def stage_1_forget_customer(request: Request):
    data = await request.json()
    identifier = UUID(data["merchant_id"])
    phone = data["phone"]
    async with SessionLocal() as db, db.begin():
        merchant = await db.scalar(select(Merchant).where(Merchant.id == identifier).with_for_update())
        if (not merchant or not merchant.slug.startswith("synthetic-")
                or not merchant.email.endswith("@example.com")
                or not re.fullmatch(r"[+]9190000000[0-9]{2}", phone)):
            return JSONResponse({"error": "Synthetic merchant and customer required"}, status_code=400)
        return await data_deletion.erase_customer(db, merchant, phone, apply=True)


@control.post("/retry-owner-alerts")
async def retry_owner_alerts(request: Request):
    merchant_id = UUID((await request.json())["merchant_id"])
    async with SessionLocal() as db:
        ids = list(await db.scalars(select(MessageLog.id).where(
            MessageLog.merchant_id == merchant_id, *owner_alerts.can_claim(state.now),
        ).limit(20)))
    return {"results": [await owner_alerts.deliver_owner_alert(identifier) for identifier in ids]}


@control.post("/inbound-probe")
async def inbound_probe():
    phone="9190"+str(uuid4().int % 100000000).zfill(8)
    async def send(age=0,echo=False):
        msg={"type":"text","from":phone,"id":str(uuid4()),
            "timestamp":str(int(datetime.now(UTC).timestamp())-age),"is_echo":echo}
        value={"metadata":{"phone_number_id":"synthetic_sender"},
            "messaging_product":"whatsapp","messages":[msg],"contacts":[{"wa_id":phone}]}
        return await webhook("whatsapp",{"object":"whatsapp_business_account",
            "entry":[{"id":"synthetic_waba","changes":[{"field":"messages","value":value}]}]})
    responses=[await send(86401),await send(echo=True)]
    before=state.redirects
    responses.extend(await asyncio.gather(send(),send(),send()))
    responses.append(await send())
    return {"before":before,"after":state.redirects,"codes":[r["http_status"] for r in responses]}


@control.post("/whatsapp-status")
async def whatsapp_status(request: Request):
    data = await request.json()
    return await webhook("whatsapp", {"object": "whatsapp_business_account", "entry": [
        {"changes": [{"value": {"statuses": [{"id": data["id"], "status": data["status"]}]}}]}]},
        bad=data.get("bad_signature", False))


@control.post("/checkout")
async def checkout(request: Request):
    data = await request.json()
    identifier = data["subscription_id"]
    if identifier not in state.subscriptions:
        return JSONResponse({"error": "Synthetic subscription not found"}, status_code=404)
    payment = "pay_" + uuid4().hex[:16]
    signature = hmac.new(runtime_keys["RAZORPAY_KEY_SECRET"].encode(),
        f"{payment}|{identifier}".encode(), hashlib.sha256).hexdigest()
    return {"razorpay_payment_id": payment, "razorpay_subscription_id": identifier,
            "razorpay_signature": signature}


@control.post("/billing-event")
async def billing_event(request: Request):
    data = await request.json()
    identifier, event = data["subscription_id"], data["event"]
    record = state.subscriptions[identifier]
    entity = {"id": identifier, "plan_id": data.get("plan_id", "plan_synthetic"), "quantity": 1,
              "current_end": int((state.now + timedelta(days=30)).timestamp())}
    payload = {"subscription": {"entity": entity}}
    if event == "subscription.charged":
        payload["payment"] = {"entity": {"id": data.get("payment_id", "pay_synthetic"),
            "amount": data.get("amount", 199900), "currency": data.get("currency", "INR"),
            "status": "captured", "created_at": int(state.now.timestamp())}}
    if not data.get("bad_signature"):
        record["status"] = event.split(".")[-1]
        if event in {"subscription.activated", "subscription.charged", "subscription.resumed"}:
            record.update(status="active", paid_count=1)
    return await webhook("razorpay", {"event": event,
        "created_at": int(state.now.timestamp()) + data.get("event_offset", 0), "payload": payload},
        bad=data.get("bad_signature", False), event_id=data.get("event_id"))


@control.post("/reminders")
async def reminders():
    async with SessionLocal() as db:
        return await run_trial_reminders(db, state.now, delivery_enabled=True,
            test_recipient="controlled-inbox@example.com", production=False)


async def main():
    async with engine.connect() as connection:
        await connection.execute(text("SET TRANSACTION READ ONLY"))
        row = (await connection.execute(text("SELECT current_database(), current_user"))).one()
        if tuple(row) != ("typein_mvp_e2e", "typein_e2e"):
            raise RuntimeError("FULL_LOCAL=REFUSED database identity")
    async def counted_app(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        state.active += 1
        marker = current_route.set(ROUTES.get(scope.get("path"), "other"))
        pending = []
        database_marker = pending_database_errors.set(pending)
        response_status = None

        async def observed(message):
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = message["status"]
            await send(message)

        try:
            await app(scope, receive, observed)
        finally:
            route_template = schedule_route_template(scope.get("path"), scope.get("method"))
            for value in pending:
                for key, count in conflict_observation(
                    value, route_template, scope.get("method"), response_status
                ).items():
                    state.conflict_observations[key] = state.conflict_observations.get(key, 0) + count
                if handled_schedule_conflict(value, route_template, scope.get("method"), response_status):
                    state.handled_schedule_conflicts += 1
                elif handled_slug_conflict(
                    value, scope.get("path"), scope.get("method"), response_status
                ):
                    pass  # Known constraint plus exact handled route/status only.
                elif value["diagnostic"] not in state.failures and len(state.failures) < 20:
                    state.failures.append(value["diagnostic"])
            pending_database_errors.reset(database_marker)
            current_route.reset(marker)
            state.active -= 1
    configs = [uvicorn.Config(target, host="127.0.0.1", port=port, access_log=False,
        proxy_headers=False, log_level="warning") for target, port in (
            (counted_app, 3999), (control, 3998))]
    await asyncio.gather(*(uvicorn.Server(config).serve() for config in configs))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 -- terminal reports must withhold private details.
        print(f"FULL_LOCAL_SERVER=FAILED {type(exc).__name__}; details withheld", flush=True)
        raise SystemExit(1) from None
