"""Real cookie/JWT/CSRF/reset handlers over synthetic in-memory query doubles."""

import re
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_clock
from app.api.v1 import auth_sessions
from app.core import security
from app.core.config import Settings
from app.core.database import get_db
from app.models import AuthSession, Merchant, MerchantSlugAlias, PasswordReset
from app.services import session_service
from app.v1_main import app

ORIGIN = "https://app.typein.co"


class AuthDatabase:
    def __init__(self):
        self.now = datetime.now(UTC)
        self.password = secrets.token_urlsafe(18)
        self.merchant = Merchant(
            customer_cancellations_allowed=True, show_staff_to_customers=True,
            id=uuid4(), business_name="Synthetic Studio", slug="synthetic-studio",
            business_type="SALON", owner_name="Synthetic Owner", phone_number="+919000000001",
            email="owner@example.com", password_hash=security.hash_password(self.password),
            timezone="Asia/Kolkata", is_active=True, auth_version=0, onboarding_status="complete",
            monthly_report_email=True, public_booking_limit=5, setup_marks={},
            change_cutoff_hours=24, trial_ends_at=self.now + timedelta(days=30),
            subscription_status="trialing", cancel_at_period_end=False,
            created_at=self.now, updated_at=self.now)
        self.rows = {
            Merchant: [self.merchant], MerchantSlugAlias: [], AuthSession: [], PasswordReset: [],
        }
        self.queries, self.emails = [], []
        self.commits = 0

    async def scalar(self, query):
        self.queries.append(query)
        if getattr(query, "is_insert", False):
            assert query.table.name == "login_attempts"
            return "counted"
        entity = query.column_descriptions[0]["entity"]
        params = query.compile().params
        sql = str(query)
        result = []
        for row in self.rows[entity]:
            if entity is Merchant:
                if "email_1" in params:
                    matching = row.email == params["email_1"]
                    if "slug_1" in params and " OR " in sql:
                        matching = matching or row.slug == params["slug_1"]
                    if not matching:
                        continue
                elif "slug_1" in params and row.slug != params["slug_1"]:
                    continue
                if "id_1" in params and ((row.id == params["id_1"]) == ("merchants.id !=" in sql)):
                    continue
                if "merchants.is_active IS true" in sql and not row.is_active:
                    continue
                if "onboarding_status_1" in params and row.onboarding_status != params[
                    "onboarding_status_1"
                ]:
                    continue
            elif entity is AuthSession:
                if "refresh_hash_1" in params and params["refresh_hash_1"] not in (
                    row.refresh_hash, row.previous_refresh_hash,
                ):
                    continue
                if "id_1" in params and row.id != params["id_1"]:
                    continue
                if "merchant_id_1" in params and row.merchant_id != params["merchant_id_1"]:
                    continue
                if "auth_sessions.revoked_at IS NULL" in sql and row.revoked_at is not None:
                    continue
                if "refresh_expires_at_1" in params and row.refresh_expires_at <= params[
                    "refresh_expires_at_1"
                ]:
                    continue
            elif entity is MerchantSlugAlias:
                if row.slug != params["slug_1"] or row.merchant_id == params.get("merchant_id_1"):
                    continue
            elif entity is PasswordReset:
                if row.token_hash != params["token_hash_1"]:
                    continue
                if "merchant_id_1" in params and row.merchant_id != params["merchant_id_1"]:
                    continue
            result.append(row)
        row = result[0] if result else None
        name = query.column_descriptions[0]["name"]
        return getattr(row, name) if row is not None and name in {"id", "merchant_id"} else row

    async def execute(self, query):
        self.queries.append(query)
        if getattr(query, "is_update", False):
            params = query.compile().params
            assert "merchant_id_1" in params  # Every bulk revocation is tenant-scoped.
            model = AuthSession if query.table.name == "auth_sessions" else PasswordReset
            for row in self.rows[model]:
                if row.merchant_id != params["merchant_id_1"]:
                    continue
                different_id = getattr(row, "id", None) != params.get("id_1")
                if "id_1" in params and different_id != ("auth_sessions.id !=" in str(query)):
                    continue
                if "auth_sessions.revoked_at IS NULL" in str(query) and row.revoked_at is not None:
                    continue
                for field in ("used_at", "revoked_at"):
                    if field in params:
                        setattr(row, field, params[field])

    def add(self, item):
        if hasattr(item, "id") and item.id is None:
            item.id = uuid4()
        for column in item.__table__.columns:
            if getattr(item, column.name, None) is None and column.default is not None:
                if column.default.is_scalar:
                    setattr(item, column.name, column.default.arg)
        if isinstance(item, Merchant):
            if item.monthly_report_email is None:
                item.monthly_report_email = True
            if item.public_booking_limit is None:
                item.public_booking_limit = 5
            if item.setup_marks is None:
                item.setup_marks = {}
        if hasattr(item, "created_at") and item.created_at is None:
            item.created_at = self.now
        if hasattr(item, "updated_at") and item.updated_at is None:
            item.updated_at = self.now
        self.rows[type(item)].append(item)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def refresh(self, item):
        pass


@pytest.fixture
def auth_runtime(monkeypatch):
    settings = Settings(_env_file=None, environment="test", public_api_url="http://test",
                        jwt_secret_key=secrets.token_urlsafe(40), cors_origins=[ORIGIN])
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(session_service, "get_settings", lambda: settings)
    return settings


@asynccontextmanager
async def client_for_auth(db):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_clock] = lambda: lambda: db.now
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                               headers={"Origin": ORIGIN}) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def login(client, db):
    response = await client.post("/api/v1/auth/login",
        json={"email": db.merchant.email, "password": db.password})
    assert response.status_code == 200
    return response.json()["csrf_token"]


async def test_browser_login_uses_http_only_cookies_and_hash_only_refresh(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        response = await client.post("/api/v1/auth/login",
            json={"email": db.merchant.email, "password": db.password})
        assert response.status_code == 200
        body_hides_access = response.json()["access_token"] == ""
        assert body_hides_access
        attributes = [value.split(";", 1)[1] for value in response.headers.get_list("set-cookie")]
        # Access, refresh and the known-browser cookie.
        assert len(attributes) == 3 and all("HttpOnly" in value for value in attributes)
        assert all("SameSite=lax" in value for value in attributes)
        assert (await client.get("/api/v1/auth/me")).status_code == 200
        raw = client.cookies.get(session_service.REFRESH_COOKIE)
        only_hash = db.rows[AuthSession][0].refresh_hash == session_service.token_hash(raw)
        assert only_hash
        assert db.rows[AuthSession][0].refresh_expires_at == db.now + timedelta(days=30)


async def test_cookie_mutations_require_correct_csrf_and_exact_origin(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        url = "/api/v1/merchant/me"
        payload = {"business_name": "Changed synthetic studio"}
        assert (await client.patch(url, json=payload)).status_code == 403
        rejected = await client.patch(url, json=payload,
            headers={"Origin": "https://untrusted.example", "X-CSRF-Token": nonce})
        assert rejected.status_code == 403
        assert db.commits == 2
        assert (await client.patch(url, json=payload,
            headers={"X-CSRF-Token": nonce})).status_code == 200
    assert db.commits == 3
    assert db.merchant.business_name == "Changed synthetic studio"


async def test_refresh_after_access_expiry_rotates_once_and_extends_session(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        original_deadline = db.rows[AuthSession][0].refresh_expires_at
        old = client.cookies.get(session_service.REFRESH_COOKIE)
        db.now += timedelta(minutes=61)
        assert (await client.get("/api/v1/auth/me")).status_code == 401
        response = await client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": nonce})
        assert response.status_code == 200
        assert (await client.get("/api/v1/auth/me")).status_code == 200
        rotated = old != client.cookies.get(session_service.REFRESH_COOKIE)
        assert rotated
        extended_deadline = original_deadline + timedelta(minutes=61)
        assert db.rows[AuthSession][0].refresh_expires_at == extended_deadline
        old_headers = {"Cookie": f"{session_service.REFRESH_COOKIE}={old}", "X-CSRF-Token": nonce}
        overlapping = await client.post("/api/v1/auth/refresh", headers=old_headers)
        assert overlapping.status_code == 409
        assert not overlapping.headers.get_list("set-cookie")
        db.now += timedelta(seconds=31)
        assert (await client.post("/api/v1/auth/refresh", headers=old_headers)).status_code == 401
        assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_refresh_at_absolute_month_deadline_fails(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        db.now += timedelta(days=30)
        assert (await client.post("/api/v1/auth/refresh",
                                  headers={"X-CSRF-Token": nonce})).status_code == 401
    assert db.commits == 2


async def test_logout_revokes_session_and_rejects_cross_origin(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        nonce = await login(client, db)
        rejected = await client.post("/api/v1/auth/logout",
            headers={"Origin": "https://untrusted.example", "X-CSRF-Token": nonce})
        assert rejected.status_code == 403
        assert db.rows[AuthSession][0].revoked_at is None
        assert (await client.post("/api/v1/auth/logout",
                                  headers={"X-CSRF-Token": nonce})).status_code == 204
        assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert db.rows[AuthSession][0].revoked_at == db.now


def capture_emails(monkeypatch, db):
    async def send(to, subject, html, text, **kwargs):
        assert db.commits > 0
        db.emails.append((to, text))
        return True
    monkeypatch.setattr(auth_sessions, "send_email", send)


async def test_forgot_response_is_generic_and_email_after_commit_without_returned_token(
    auth_runtime, monkeypatch,
):
    db = AuthDatabase()
    capture_emails(monkeypatch, db)
    async with client_for_auth(db) as client:
        known = await client.post("/api/v1/auth/forgot-password", json={"email": db.merchant.email})
        unknown = await client.post("/api/v1/auth/forgot-password",
                                    json={"email": "unknown@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert len(db.emails) == len(db.rows[PasswordReset]) == db.commits == 1
    raw = re.search(r"#token=([A-Za-z0-9_-]{43})", db.emails[0][1]).group(1)
    hidden = raw not in known.text and db.rows[PasswordReset][0].token_hash != raw
    assert hidden


async def test_reset_is_single_use_revokes_existing_auth_and_accepts_new_password(
    auth_runtime, monkeypatch,
):
    db = AuthDatabase()
    capture_emails(monkeypatch, db)
    async with client_for_auth(db) as client:
        await login(client, db)
        old_access = client.cookies.get(session_service.ACCESS_COOKIE)
        await client.post("/api/v1/auth/forgot-password", json={"email": db.merchant.email})
        raw = re.search(r"#token=([A-Za-z0-9_-]{43})", db.emails[0][1]).group(1)
        new_password = secrets.token_urlsafe(18)
        payload = {"token": raw, "password": new_password}
        assert (await client.post("/api/v1/auth/reset-password", json=payload)).status_code == 200
        assert (await client.post("/api/v1/auth/reset-password", json=payload)).status_code == 400
        assert (await client.get("/api/v1/auth/me",
            headers={"Authorization": f"Bearer {old_access}"})).status_code == 401
        assert (await client.post("/api/v1/auth/login",
            json={"email": db.merchant.email, "password": db.password})).status_code == 401
        assert (await client.post("/api/v1/auth/login",
            json={"email": db.merchant.email, "password": new_password})).status_code == 200
    assert db.merchant.auth_version == 1
    assert db.rows[AuthSession][0].revoked_at is not None
    assert db.rows[PasswordReset][0].used_at is not None


async def test_reset_at_exact_expiry_is_rejected(auth_runtime, monkeypatch):
    db = AuthDatabase()
    capture_emails(monkeypatch, db)
    async with client_for_auth(db) as client:
        await client.post("/api/v1/auth/forgot-password", json={"email": db.merchant.email})
        raw = re.search(r"#token=([A-Za-z0-9_-]{43})", db.emails[0][1]).group(1)
        db.now += timedelta(minutes=30)
        result = await client.post("/api/v1/auth/reset-password",
                                   json={"token": raw, "password": secrets.token_urlsafe(18)})
    assert result.status_code == 400
    assert db.rows[PasswordReset][0].used_at is None
    assert db.merchant.auth_version == 0


def test_production_cookie_flags_and_reset_origin_validation(auth_runtime):
    auth_runtime.environment = "production"
    auth_runtime.public_api_url = "https://api.typein.co"
    policy = session_service.cookie_policy()
    assert policy == {"domain": ".typein.co", "httponly": True, "secure": True, "samesite": "lax"}
    auth_runtime.public_dashboard_url = "http://untrusted.example"
    with pytest.raises(RuntimeError):
        session_service.dashboard_origin()

async def test_active_refresh_extends_session_but_an_unused_session_expires(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        csrf = await login(client, db)
        original_end = db.rows[AuthSession][0].refresh_expires_at
        db.now += timedelta(days=28)
        r = await client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
        assert r.status_code == 200
        assert db.rows[AuthSession][0].refresh_expires_at == db.now + timedelta(days=30)
        assert db.rows[AuthSession][0].refresh_expires_at > original_end
        db.now += timedelta(days=31)
        expired = await client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
        assert expired.status_code == 401


async def test_sign_out_other_phones_is_tenant_scoped_and_idempotent(auth_runtime):
    db = AuthDatabase()
    async with client_for_auth(db) as client:
        csrf = await login(client, db)
        current = db.rows[AuthSession][0]
        other, _ = await session_service.new_session(db, db.merchant, db.now)
        unrelated = AuthSession(
            id=uuid4(), merchant_id=uuid4(), refresh_hash="f" * 64,
            refresh_expires_at=db.now + timedelta(days=1),
        )
        db.add(unrelated)
        for _ in range(2):
            r = await client.post("/api/v1/auth/sessions/sign-out-others",
                                  headers={"X-CSRF-Token": csrf})
            assert r.status_code == 204
            assert r.headers["Cache-Control"] == "no-store"
        assert current.revoked_at is None
        assert unrelated.revoked_at is None
        assert other.revoked_at == db.now
        assert (await client.get("/api/v1/auth/me")).status_code == 200
