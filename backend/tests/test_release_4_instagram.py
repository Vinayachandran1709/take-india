"""Instagram comment to DM on the disposable database, against a small fake Meta."""

import asyncio
import base64
import hashlib
import hmac
import json
import uuid
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.api.dependencies import get_clock, get_current_merchant
from app.core.config import get_settings
from app.jobs import instagram as job
from app.models import (
    InstagramAutoDm,
    InstagramComment,
    InstagramConnection,
    Merchant,
    MessageLog,
)
from app.services import instagram_dms
from app.v1_main import app
from tests.conftest import FIXED_NOW
from tests.fake_meta import LONG, SECRETS, FakeMeta, error, feature_settings
from tests.helpers import merchant, service
from tests.test_vertical_workflows import v1_client  # noqa: F401

PAGE = "/api/v1/merchants/me/instagram"
HOOK = "/api/v1/webhooks/instagram"
TEXT = "Hi! Thanks for your comment. You can see our times and book here: {link}"
REPLY = "Sent you a DM 😊"


@pytest_asyncio.fixture
async def world(v1_client, session_maker, monkeypatch):  # noqa: F811
    """One business with one connected account. `at` moves the clock of everything."""
    feature_settings(monkeypatch)
    state = SimpleNamespace(
        client=v1_client, make=session_maker, meta=FakeMeta().install(monkeypatch),
        at=FIXED_NOW, monkeypatch=monkeypatch,
    )
    state.meta.account("glow", "1001")
    app.dependency_overrides[get_clock] = lambda: lambda: state.at
    monkeypatch.setattr(instagram_dms, "SessionLocal", session_maker)
    monkeypatch.setattr(instagram_dms, "utc_now", lambda: state.at)
    async with session_maker() as db:
        state.owner = await merchant(db, slug="glow-studio")
        state.owner.trial_ends_at = FIXED_NOW + timedelta(days=200)
        state.service = await service(db, state.owner.id)
        await db.commit()
    sign_in(state.owner)
    return state


def sign_in(owner):
    async def current():
        return owner
    app.dependency_overrides[get_current_merchant] = current


async def login(world, code="glow"):
    url = (await world.client.post(f"{PAGE}/login")).json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    return await world.client.post(f"{PAGE}/connect", json={"code": code, "state": state})


async def add(world, identifier=None, **changes):
    body = {"words": ["BOOK"], "dm_text": TEXT, "reply_text": REPLY, "is_active": True, **changes}
    answer = await world.client.put(f"{PAGE}/auto-dms/{identifier or uuid.uuid4()}", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()["auto_dms"]


async def ready(world, **changes):
    assert (await login(world)).status_code == 200
    await add(world, **changes)
    world.at += timedelta(minutes=5)


def comment(identifier="c1", text="Book pls!", person="77", media="500", **value):
    return {"id": identifier, "text": text, "from": {"id": person, "username": f"user{person}"},
            "media": {"id": media, "media_product_type": "FEED"}, **value}


async def hook(world, *comments, account="1001", secret="instagram_app_secret", nested=False,
               at=None):
    when = int((at or world.at).timestamp())
    entries = [
        {"id": account, "time": when, "changes": [{"field": "comments", "value": item}]}
        if nested else {"id": account, "time": when, "field": "comments", "value": item}
        for item in comments
    ]
    body = json.dumps({"object": "instagram", "entry": entries}).encode()
    signature = hmac.new(SECRETS[secret].encode(), body, hashlib.sha256).hexdigest()
    return await world.client.post(
        HOOK, content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})


async def rows(world):
    async with world.make() as db:
        return list(await db.scalars(select(InstagramComment).order_by(
            InstagramComment.commented_at, InstagramComment.comment_id)))


def listed(world, identifier="c1", text="book", person="77", ago=1, **more):
    return {"id": identifier, "text": text, "username": f"user{person}", "from": {"id": person},
            "timestamp": (world.at - timedelta(minutes=ago)).strftime("%Y-%m-%dT%H:%M:%S+0000"),
            **more}


def post(world, identifier="500", days=1, **more):
    return {"id": identifier, "comments_count": 3, "media_type": "IMAGE", "timestamp": (
        world.at - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S+0000"), **more}


# Connecting.

async def test_connect_keeps_the_token_secret_and_the_login_works_once(world):
    assert (await world.client.get(PAGE)).json()["status"] == "NOT_CONNECTED"
    url = (await world.client.post(f"{PAGE}/login")).json()["url"]
    query = {name: value[0] for name, value in parse_qs(urlsplit(url).query).items()}
    assert url.startswith("https://www.facebook.com/v27.0/dialog/oauth?")
    assert query["redirect_uri"].endswith("/dashboard/instagram")
    # Meta keeps the permissions in the configuration. The login page offers Instagram too.
    assert (query["client_id"], query["config_id"]) == ("111", "444")
    assert (query["response_type"], query["prompt"]) == ("code", "login")
    # Meta adds this to the login address that it makes itself.
    assert query["override_default_response_type"] == "true"
    assert "scope" not in query
    body = {"code": "glow", "state": query["state"]}
    answer = await world.client.post(f"{PAGE}/connect", json=body)
    assert answer.json()["status"] == "CONNECTED" and answer.json()["username"] == "glow"
    assert LONG not in answer.text
    async with world.make() as db:
        saved = await db.scalar(select(InstagramConnection))
        assert saved.account_id == "1001" and LONG not in saved.token_encrypted
        assert saved.token_expires_at is None
    assert world.meta.sent("/1001/subscribed_apps")[0].query == {"subscribed_fields": "comments"}
    calls = len(world.meta.calls)
    assert (await world.client.post(f"{PAGE}/connect", json=body)).status_code == 400
    assert len(world.meta.calls) == calls


async def test_wrong_old_and_foreign_logins_are_refused(world):
    async with world.make() as db:
        other = await merchant(db, slug="other-studio", email="other@example.com")
        await db.commit()
    url = (await world.client.post(f"{PAGE}/login")).json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    connect = f"{PAGE}/connect"
    assert (await world.client.post(
        connect, json={"code": "glow", "state": state + "x"})).status_code == 400
    sign_in(other)
    assert (await world.client.post(
        connect, json={"code": "glow", "state": state})).status_code == 400
    sign_in(world.owner)
    world.at += timedelta(minutes=16)
    assert (await world.client.post(
        connect, json={"code": "glow", "state": state})).status_code == 400
    assert not world.meta.calls


async def test_no_account_and_missing_permission_are_not_connected(world):
    world.meta.account("private", "1002")
    world.meta.shared["private"] = []
    assert (await login(world, "private")).json()["error"]["code"] == "INSTAGRAM_NONE"
    world.meta.permissions = ["instagram_basic"]
    assert (await login(world)).json()["error"]["code"] == "INSTAGRAM_PERMISSIONS"
    assert (await login(world, "wrong-code")).json()["error"]["code"] == "INSTAGRAM_LOGIN"
    assert (await world.client.get(PAGE)).json()["status"] == "NOT_CONNECTED"


async def test_an_account_belongs_to_one_business(world):
    await login(world)
    async with world.make() as db:
        other = await merchant(db, slug="other-studio", email="other@example.com")
        await db.commit()
    sign_in(other)
    assert (await login(world)).json()["error"]["code"] == "INSTAGRAM_IN_USE"
    assert (await world.client.get(PAGE)).json()["status"] == "NOT_CONNECTED"


async def test_several_shared_accounts(world):
    one, two = {"id": "1001", "username": "glow"}, {"id": "1005", "username": "spa"}
    world.meta.shared["glow"] = [one, two]
    # typein cannot know which one is meant.
    assert (await login(world)).json()["error"]["code"] == "INSTAGRAM_SEVERAL"
    assert not world.meta.sent("/subscribed_apps")
    world.meta.shared["glow"] = [two]
    assert (await login(world)).json()["username"] == "spa"
    # Connecting again keeps the account, also when Meta shares one more.
    world.meta.shared["glow"] = [one, two]
    assert (await login(world)).json()["username"] == "spa"
    # A second business of the same owner gets the account that is still free.
    async with world.make() as db:
        other = await merchant(db, slug="other-studio", email="other@example.com")
        await db.commit()
    sign_in(other)
    assert (await login(world)).json()["username"] == "glow"


async def test_disconnect_removes_the_token_and_keeps_the_auto_dms(world):
    await ready(world)
    answer = await world.client.delete(PAGE)
    assert answer.json()["status"] == "NOT_CONNECTED" and len(answer.json()["auto_dms"]) == 1
    async with world.make() as db:
        assert await db.scalar(select(func.count(InstagramConnection.id))) == 0
        assert await db.scalar(select(func.count(MessageLog.id))) == 0
    assert any(call.method == "DELETE" for call in world.meta.calls)
    await hook(world, comment())
    assert not await rows(world)
    # Comments from the time without a connection get no answer later.
    away = world.at
    world.at += timedelta(hours=1)
    await login(world)
    await hook(world, comment(), at=away)
    assert not await rows(world)


async def test_weekly_check_and_an_ended_access_tells_the_owner_once(world):
    await ready(world)
    calls = len(world.meta.calls)
    await job.run(world.make, world.at)
    assert not [call for call in world.meta.calls[calls:] if call.path.endswith("_accounts")]
    world.at += timedelta(days=8)
    result = await job.run(world.make, world.at)
    assert result["instagram_access"] == {"checked": 1, "lost": 0}
    assert len(world.meta.sent("/1001/subscribed_apps")) == 2
    assert (await job.run(world.make, world.at))["instagram_access"]["checked"] == 0
    world.meta.answers["/assigned_instagram_accounts"] = error(190)
    world.at += timedelta(days=8)
    for _ in range(3):
        await job.run(world.make, world.at)
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"
    async with world.make() as db:
        saved = await db.scalar(select(InstagramConnection))
        assert saved.token_encrypted is None
        alerts = list(await db.scalars(select(MessageLog)))
        assert [item.kind for item in alerts] == ["INSTAGRAM_LOST"]
        assert alerts[0].template_name == "email-only"
    del world.meta.answers["/assigned_instagram_accounts"]
    assert (await login(world)).json()["status"] == "CONNECTED"


async def test_a_short_problem_at_meta_does_not_end_the_connection(world):
    await ready(world)
    world.at += timedelta(days=8)
    world.meta.answers["/assigned_instagram_accounts"] = error(2, status=500)
    world.at += timedelta(days=100)
    await job.run(world.make, world.at)
    assert (await world.client.get(PAGE)).json()["status"] == "CONNECTED"


async def test_an_account_that_is_no_longer_shared_must_connect_again(world):
    await ready(world)
    world.meta.shared["glow"] = []
    world.at += timedelta(days=8)
    assert (await job.run(world.make, world.at))["instagram_access"] == {"checked": 0, "lost": 1}
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"


async def test_an_access_with_an_end_date_ends_on_that_day(world):
    world.meta.ends_at = int((world.at + timedelta(days=5)).timestamp())
    await ready(world)
    world.at += timedelta(days=4)
    await job.run(world.make, world.at)
    assert (await world.client.get(PAGE)).json()["status"] == "CONNECTED"
    world.at += timedelta(days=1)
    await job.run(world.make, world.at)
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"


# The owner's form.

async def test_form_limits_and_one_auto_dm_for_a_double_tap(world):
    await login(world)
    identifier = uuid.uuid4()
    await asyncio.gather(add(world, identifier), add(world, identifier))
    assert len(await add(world, identifier, words=["BOOK", "book!", "ബുക്ക്"])) == 1
    async with world.make() as db:
        saved = await db.scalar(select(InstagramAutoDm))
        assert saved.words == ["BOOK", "ബുക്ക്"]
    for bad in ({"words": []}, {"words": ["😊"]}, {"words": list("abcdef")},
                {"dm_text": "x" * 901}, {"dm_text": "ബ" * 340},
                {"service_id": str(uuid.uuid4())},
                {"media_id": "5", "media_url": "https://evil.example/p/1"}):
        body = {"words": ["BOOK"], "dm_text": TEXT, "is_active": True, **bad}
        answer = await world.client.put(f"{PAGE}/auto-dms/{uuid.uuid4()}", json=body)
        assert answer.status_code in (400, 404), bad
    for _ in range(19):
        await add(world)
    answer = await world.client.put(f"{PAGE}/auto-dms/{uuid.uuid4()}", json={
        "words": ["BOOK"], "dm_text": TEXT, "is_active": True})
    assert answer.json()["error"]["code"] == "AUTO_DM_LIMIT"


async def test_posts_have_a_picture_and_a_lost_access_is_shown(world):
    await login(world)
    world.meta.media["1001"] = [
        post(world, media_url="https://cdn.example/a.jpg", permalink="https://instagram.com/p/a"),
        post(world, "501", media_type="VIDEO", media_url="https://cdn.example/b.mp4",
             thumbnail_url="https://cdn.example/b.jpg"),
        post(world, "502", media_type="VIDEO", media_url="https://cdn.example/c.mp4"),
    ]
    pictures = [item["picture"] for item in (await world.client.get(f"{PAGE}/media")).json()]
    assert pictures == ["https://cdn.example/a.jpg", "https://cdn.example/b.jpg", None]
    world.meta.answers["/media"] = error(190)
    answer = await world.client.get(f"{PAGE}/media")
    assert answer.json()["error"]["code"] == "INSTAGRAM_RECONNECT"
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"


# Answering.

@pytest.mark.parametrize("nested", [False, True])
async def test_comment_gets_one_dm_then_one_public_reply(world, nested):
    await ready(world)
    for _ in range(3):
        answer = await hook(world, comment(), nested=nested)
        assert answer.json() == {"status": "ok"}
    [dm], [reply] = world.meta.sent("/1001/messages"), world.meta.sent("/c1/replies")
    assert dm.data == {"recipient": {"comment_id": "c1"}, "message": {
        "text": TEXT.replace("{link}", "https://typein.co/glow-studio")}}
    assert reply.data == {"message": REPLY}
    assert world.meta.calls.index(dm) < world.meta.calls.index(reply)
    [row] = await rows(world)
    assert (row.status, row.reply_status) == ("SENT", "SENT")
    assert row.person_hash != "77" and len(row.person_hash) == 64
    assert (await world.client.get(PAGE)).json()["auto_dms"][0]["sent_count"] == 1


async def test_the_whatsapp_app_cannot_sign_an_instagram_call(world):
    await ready(world)
    assert (await hook(world, comment(), secret="whatsapp_app_secret")).status_code == 403
    for path in ("deauthorize", "data-deletion"):
        assert (await world.client.post(f"{HOOK}/{path}", data={
            "signed_request": signed_request("91001", "whatsapp_app_secret")})).status_code == 403
    assert not await rows(world) and not world.meta.sent("/messages")
    assert (await world.client.get(PAGE)).json()["status"] == "CONNECTED"


async def test_service_link_is_always_included(world):
    await ready(world, service_id=str(world.service.id), dm_text="Hello", reply_text=None)
    await hook(world, comment())
    [dm] = world.meta.sent("/messages")
    link = f"https://typein.co/glow-studio/services/{world.service.id}"
    assert dm.data["message"]["text"] == f"Hello {link}"
    assert not world.meta.sent("/replies")


async def test_comments_that_get_no_answer(world):
    await ready(world)
    before = world.at - timedelta(minutes=10)
    await hook(world, comment("own", person="1001"))
    await hook(world, comment("own2", person="91001"))
    await hook(world, {**comment("own3"), "from": {"id": "4", "username": "glow"}})
    await hook(world, comment("reply", parent_id="c0"))
    await hook(world, {**comment("live"), "media": {"id": "5", "media_product_type": "LIVE"}})
    await hook(world, comment("word", text="facebook"))
    await hook(world, comment("old"), at=before)
    await hook(world, comment("else"), account="4444")
    assert not await rows(world)
    # The same person within 24 hours, then again after it.
    await hook(world, comment("a"))
    await hook(world, comment("b"))
    world.at += timedelta(hours=25)
    await hook(world, comment("c"))
    assert [row.status for row in await rows(world)] == ["SENT", "SKIPPED", "SENT"]
    assert len(world.meta.sent("/messages")) == 2


async def test_wrong_signature_and_shape(world):
    await ready(world)
    answer = await world.client.post(HOOK, content=b"{}", headers={"X-Hub-Signature-256": "sha256=0"})
    assert answer.status_code == 403
    for value in ({}, {"id": 5}, {"from": "x", "media": [], "text": None}):
        assert (await hook(world, value)).status_code == 200
    assert not await rows(world)
    good = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"}
    assert (await world.client.get(HOOK, params=good)).text == "42"
    answer = await world.client.get(HOOK, params={**good, "hub.verify_token": "no"})
    assert answer.status_code == 403


async def test_one_post_wins_over_all_posts(world):
    await ready(world, dm_text="All {link}")
    await add(world, media_id="500", any_comment=True, words=[], dm_text="One {link}")
    world.at += timedelta(minutes=5)
    await hook(world, comment("a", person="1"), comment("b", person="2", media="501"))
    texts = {call.data["recipient"]["comment_id"]: call.data["message"]["text"][:3]
             for call in world.meta.sent("/messages")}
    assert texts == {"a": "One", "b": "All"}


async def test_refused_dm_has_no_public_reply(world):
    await ready(world)
    world.meta.answers["/messages"] = error(100, 2534025)
    await hook(world, comment())
    [row] = await rows(world)
    assert (row.status, row.reply_status, row.error_code) == ("FAILED", None, "100/2534025")
    assert not world.meta.sent("/replies")
    assert (await world.client.get(PAGE)).json()["auto_dms"][0]["sent_count"] == 0


async def test_temporary_error_is_tried_again_and_a_lost_answer_is_not(world):
    await ready(world)
    world.meta.answers["/messages"] = [error(4), httpx.ConnectError("no")]
    await hook(world, comment("a", person="1"))
    for minutes in (2, 6):
        world.at += timedelta(minutes=minutes)
        await job.run(world.make, world.at)
    assert len(world.meta.sent("/messages")) == 3
    assert [row.status for row in await rows(world)] == ["SENT"]
    world.meta.answers["/messages"] = [httpx.ReadTimeout("lost")]
    await hook(world, comment("b", person="2"))
    world.at += timedelta(hours=3)
    await job.run(world.make, world.at)
    row = next(row for row in await rows(world) if row.comment_id == "b")
    assert (row.status, row.reply_status) == ("UNKNOWN", None)
    assert len(world.meta.sent("/messages")) == 4


async def test_public_reply_problem_never_sends_the_dm_again(world):
    await ready(world)
    world.meta.answers["/replies"] = [error(2, status=500)]
    await hook(world, comment())
    assert [row.reply_status for row in await rows(world)] == ["QUEUED"]
    world.at += timedelta(minutes=2)
    await job.run(world.make, world.at)
    assert [row.reply_status for row in await rows(world)] == ["SENT"]
    assert len(world.meta.sent("/messages")) == 1


async def test_stopped_process_never_sends_again(world):
    await ready(world)
    await hook(world, comment())
    async with world.make() as db:
        await db.execute(update(InstagramComment).values(
            status="SENDING", reply_status=None, sent_at=None,
            locked_until=world.at + timedelta(minutes=3)))
        await db.commit()
    world.at += timedelta(minutes=4)
    await job.run(world.make, world.at)
    assert [row.status for row in await rows(world)] == ["UNKNOWN"]
    assert len(world.meta.sent("/messages")) == 1


async def test_hourly_limit_waits(world, monkeypatch):
    monkeypatch.setattr(instagram_dms, "HOURLY_LIMIT", 1)
    await ready(world, reply_text=None)
    await hook(world, comment("a", person="1"))
    await hook(world, comment("b", person="2"))
    assert [row.status for row in await rows(world)] == ["SENT", "QUEUED"]
    world.at += timedelta(minutes=61)
    await job.run(world.make, world.at)
    assert [row.status for row in await rows(world)] == ["SENT", "SENT"]


async def test_ended_access_while_sending(world):
    await ready(world)
    world.meta.answers["/messages"] = error(190)
    await hook(world, comment())
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"
    async with world.make() as db:
        assert await db.scalar(select(func.count(MessageLog.id))) == 1


# The backup check.

async def test_webhook_and_backup_check_together_send_once(world):
    await ready(world)
    world.meta.media["1001"] = [post(world), post(world, "501", days=40)]
    world.meta.comments["500"] = [listed(world)]
    world.meta.comments["501"] = [listed(world, "old-post", person="8")]
    await asyncio.gather(
        hook(world, comment()), job.run(world.make, world.at), hook(world, comment()),
        job.run(world.make, world.at),
    )
    await job.run(world.make, world.at)
    assert len(world.meta.sent("/messages")) == 1 and len(world.meta.sent("/replies")) == 1
    assert not [call for call in world.meta.calls if call.path.endswith("/501/comments")]


async def test_backup_check_uses_the_same_rules(world):
    await ready(world)
    world.meta.media["1001"] = [post(world), post(world, "502", comments_count=0)]
    world.meta.comments["500"] = [
        listed(world, "new", person="1", ago=1), listed(world, "own", person="1001"),
        listed(world, "answer", person="2", parent_id="x"), listed(world, "no", "facebook", "3"),
        listed(world, "early", person="4", ago=60),
    ]
    await job.run(world.make, world.at)
    assert [row.comment_id for row in await rows(world)] == ["new"]
    assert not [call for call in world.meta.calls if call.path.endswith("/502/comments")]
    # Without an active auto DM nothing is read.
    item = (await world.client.get(PAGE)).json()["auto_dms"][0]["id"]
    await world.client.patch(f"{PAGE}/auto-dms/{item}", json={"is_active": False})
    calls = len(world.meta.calls)
    await job.run(world.make, world.at)
    assert len(world.meta.calls) == calls
    # Switched on again: comments from the time it was off get no answer.
    world.at += timedelta(hours=1)
    await world.client.patch(f"{PAGE}/auto-dms/{item}", json={"is_active": True})
    world.meta.comments["500"] = [listed(world, "while-off", person="9", ago=30)]
    await job.run(world.make, world.at)
    assert len(await rows(world)) == 1


async def test_long_comment_lists_are_read_page_by_page(world):
    await ready(world)
    world.meta.media["1001"] = [post(world)]
    world.meta.answers["/500/comments"] = [
        httpx.Response(200, json={"data": [listed(world, "p1", person="1")],
                                  "paging": {"cursors": {"after": "next"}}}),
        httpx.Response(200, json={"data": [listed(world, "p2", person="2", ago=2)]}),
    ]
    await job.run(world.make, world.at)
    assert sorted(row.comment_id for row in await rows(world)) == ["p1", "p2"]


# Who may use it.

async def test_locked_demo_and_switched_off_businesses_send_nothing(world):
    await ready(world)
    world.meta.media["1001"] = [post(world)]
    world.meta.comments["500"] = [listed(world)]
    for values in ({"trial_ends_at": world.at - timedelta(days=30)},
                   {"is_demo_store": True, "slug": "demo-glow"}):
        async with world.make() as db:
            old = {name: getattr(await db.get(Merchant, world.owner.id), name) for name in values}
            await db.execute(update(Merchant).values(**values))
            await db.commit()
        await hook(world, comment())
        await job.run(world.make, world.at)
        assert not await rows(world)
        async with world.make() as db:
            await db.execute(update(Merchant).values(**old))
            await db.commit()
    settings = get_settings()
    world.monkeypatch.setattr(settings, "instagram_dm_enabled", False)
    await hook(world, comment())
    assert not await rows(world)
    assert (await world.client.get(PAGE)).status_code == 404
    world.monkeypatch.setattr(settings, "instagram_dm_test_merchants", ["glow-studio"])
    assert (await world.client.get(PAGE)).status_code == 200
    await hook(world, comment())
    assert [row.status for row in await rows(world)] == ["SENT"]


async def test_two_businesses_are_kept_apart(world):
    await ready(world, dm_text="Glow {link}")
    async with world.make() as db:
        clinic = await merchant(db, slug="city-clinic", email="clinic@example.com")
        clinic.business_vertical = "BEAUTY_CLINIC"
        await db.commit()
    world.meta.account("clinic", "2002")
    sign_in(clinic)
    await login(world, "clinic")
    [own] = await add(world, dm_text="Clinic {link}")
    world.at += timedelta(minutes=1)
    await hook(world, comment("g", person="5"))
    await hook(world, comment("k", person="5"), account="2002")
    sent = {call.path.split("/")[-2]: (call.token, call.data["message"]["text"])
            for call in world.meta.sent("/messages")}
    assert sent["1001"][0].startswith(LONG + "glow") and "glow-studio" in sent["1001"][1]
    assert sent["2002"][0].startswith(LONG + "clinic") and "city-clinic" in sent["2002"][1]
    hashes = {row.person_hash for row in await rows(world)}
    assert len(hashes) == 2
    sign_in(world.owner)
    address = f"{PAGE}/auto-dms/{own['id']}"
    assert (await world.client.patch(address, json={"is_active": False})).status_code == 404
    assert (await world.client.delete(address)).status_code == 404
    assert (await world.client.put(address, json={
        "words": ["X"], "dm_text": "Hi", "is_active": True})).status_code == 404


# Leaving.

def signed_request(user, secret="instagram_app_secret"):
    payload = base64.urlsafe_b64encode(json.dumps({"user_id": user}).encode()).rstrip(b"=")
    signature = hmac.new(SECRETS[secret].encode(), payload, hashlib.sha256).digest()
    return (base64.urlsafe_b64encode(signature).rstrip(b"=") + b"." + payload).decode()


async def test_access_removed_in_instagram_and_data_deletion(world):
    await ready(world)
    await hook(world, comment())
    for path in ("deauthorize", "data-deletion"):
        assert (await world.client.post(f"{HOOK}/{path}", data={
            "signed_request": signed_request("91001") + "x"})).status_code == 403
    answer = await world.client.post(
        f"{HOOK}/deauthorize", data={
            "signed_request": signed_request("91001")})
    assert answer.status_code == 200
    assert (await world.client.get(PAGE)).json()["status"] == "RECONNECT"
    answer = (await world.client.post(
        f"{HOOK}/data-deletion", data={"signed_request": signed_request("1001")})).json()
    assert answer["url"].endswith(answer["confirmation_code"])
    shown = (await world.client.get(urlsplit(answer["url"]).path)).text
    assert "Disconnect" in shown
    assert (await world.client.get(f"{HOOK}/data-deletion/{'0' * 32}")).status_code == 404
    page = (await world.client.get(PAGE)).json()
    assert page["status"] == "NOT_CONNECTED" and not page["auto_dms"]
    assert not await rows(world)


async def test_the_comment_log_is_deleted_and_a_deleted_auto_dm_stops(world):
    await ready(world)
    world.meta.answers["/messages"] = [error(4)]
    await hook(world, comment())
    item = (await world.client.get(PAGE)).json()["auto_dms"][0]["id"]
    assert not (await world.client.delete(f"{PAGE}/auto-dms/{item}")).json()["auto_dms"]
    world.at += timedelta(minutes=10)
    await job.run(world.make, world.at)
    assert [row.status for row in await rows(world)] == ["SKIPPED"]
    assert len(world.meta.sent("/messages")) == 1
    world.at += timedelta(days=30)
    await job.run(world.make, world.at)
    assert not await rows(world)


async def test_a_broken_step_is_counted_and_the_rest_still_runs(world, monkeypatch):
    await ready(world)
    await hook(world, comment())

    async def broken(*_):
        raise RuntimeError("no")
    monkeypatch.setattr(job, "check_access", broken)
    result = await job.run(world.make, world.at)
    assert result["instagram_errors"] == 1 and result["instagram_accounts"] == 1
