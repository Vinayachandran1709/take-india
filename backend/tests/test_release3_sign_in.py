"""Release 3: account sign-in limits and password resets on real PostgreSQL."""

import asyncio
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.api.dependencies import get_clock
from app.api.v1 import auth
from app.core import auth_limits
from app.core.config import get_settings
from app.core.security import hash_password
from app.models import AuthSession, LoginAttempt, PasswordReset
from app.services.session_service import opaque_token, token_hash
from app.v1_main import app
from tests.helpers import merchant
from tests.test_stage1_owner_alerts import NOW
from tests.test_vertical_workflows import v1_client as v1_client

LOGIN = "/api/v1/auth/login"
PASSWORD = "synthetic-password-1"
ORIGIN = {"Origin": get_settings().cors_origins[0]}


@pytest.fixture
def now(monkeypatch):
    value = [NOW]
    monkeypatch.setitem(app.dependency_overrides, get_clock, lambda: lambda: value[0])
    # A deploy starts with an empty memory: only the database limit is under test.
    monkeypatch.setattr(auth_limits.limiter, "check", _allow)
    return value


async def _allow(*_args, **_kwargs):
    return None


async def account(db):
    owner = await merchant(db)
    owner.password_hash = hash_password(PASSWORD)
    await db.commit()
    return owner


async def attempt(client, password="wrong-password", email="owner@example.com"):
    return await client.post(LOGIN, json={"email": email, "password": password}, headers=ORIGIN)


def another_browser():
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://test")


async def block(client, email="owner@example.com"):
    for _ in range(40):
        reply = await attempt(client, email=email)
        if reply.status_code == 429:
            return reply
        assert reply.status_code == 401
    raise AssertionError("The account limit never started")


async def test_account_limit_is_saved_and_the_wait_stays_short(v1_client, db, now):
    await account(db)
    blocked = await block(v1_client)
    assert blocked.json()["error"]["details"]["retry_after"] <= 300
    # A correct password does not pass during the wait, so guessing stays slow.
    assert (await attempt(v1_client, PASSWORD)).status_code == 429
    saved = (await db.scalars(select(LoginAttempt))).one()
    assert "owner" not in saved.key_hash and saved.blocked_until - NOW <= timedelta(minutes=5)
    for _ in range(30):
        now[0] += timedelta(minutes=5)
        await attempt(v1_client)
    await db.refresh(saved)
    assert saved.blocked_until - now[0] <= timedelta(minutes=5)
    now[0] += timedelta(minutes=5)
    assert (await attempt(v1_client, PASSWORD)).status_code == 200
    assert await db.scalar(select(func.count()).select_from(LoginAttempt)) == 0


async def test_unknown_email_gets_the_same_answers(v1_client, db, now):
    blocked = await block(v1_client, email="nobody@example.com")
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"


async def test_parallel_guesses_are_all_counted(v1_client, db, now):
    await account(db)
    codes = [reply.status_code for reply in await asyncio.gather(*(
        attempt(v1_client) for _ in range(16)))]
    assert codes.count(401) <= 8 and codes.count(429) >= 8


async def test_a_stranger_cannot_lock_out_a_browser_the_owner_uses(v1_client, db, now):
    await account(db)
    assert (await attempt(v1_client, PASSWORD)).status_code == 200
    async with another_browser() as stranger:
        await block(stranger)
        stranger.cookies.set("typein_device", "x" * 43 + "." + "0" * 64)
        assert (await attempt(stranger, PASSWORD)).status_code == 429
    v1_client.cookies.delete("typein_access")
    assert (await attempt(v1_client, PASSWORD)).status_code == 200
    # The known browser has its own limit too.
    await block(v1_client)


async def reset_link(db, owner):
    raw = opaque_token()
    db.add(PasswordReset(merchant_id=owner.id, token_hash=token_hash(raw),
                         expires_at=NOW + timedelta(minutes=30)))
    await db.commit()
    return raw


async def test_password_reset_opens_a_blocked_account(v1_client, db, now):
    owner = await account(db)
    raw = await reset_link(db, owner)
    async with another_browser() as stranger:
        await block(stranger)
        changed = await v1_client.post("/api/v1/auth/reset-password", json={
            "token": raw, "password": "synthetic-password-2"}, headers=ORIGIN)
        assert changed.status_code == 200, changed.json()
        await block(stranger)
    assert (await attempt(v1_client, "synthetic-password-2")).status_code == 200


async def test_password_reset_ends_a_session_started_at_the_same_moment(
    v1_client, db, session_maker, now, monkeypatch,
):
    owner = await account(db)
    raw = await reset_link(db, owner)
    checked, resume = asyncio.Event(), asyncio.Event()
    start = auth.start_session if hasattr(auth, "start_session") else auth.new_session

    async def paused(*args, **kwargs):
        # The old password was accepted; the reset now finishes first.
        checked.set()
        await resume.wait()
        return await start(*args, **kwargs)

    monkeypatch.setattr(auth, "start_session" if hasattr(auth, "start_session") else "new_session",
                        paused)
    signing_in = asyncio.create_task(attempt(v1_client, PASSWORD))
    await asyncio.wait_for(checked.wait(), 10)
    async with another_browser() as browser:
        changed = await browser.post("/api/v1/auth/reset-password", json={
            "token": raw, "password": "synthetic-password-2"}, headers=ORIGIN)
    assert changed.status_code == 200
    resume.set()
    late = await signing_in
    async with session_maker() as fresh:
        open_sessions = await fresh.scalar(select(func.count()).select_from(AuthSession).where(
            AuthSession.revoked_at.is_(None)))
    assert late.status_code == 401 and open_sessions == 0
