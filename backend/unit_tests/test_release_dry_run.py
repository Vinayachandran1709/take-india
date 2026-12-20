"""Dry-run only. No live service credentials, database or network."""

from datetime import timedelta
from unittest.mock import AsyncMock

from httpx import ASGITransport, AsyncClient

from app.services import redirect_reply
from app.v1_main import app
from unit_tests.test_pilot import NOW, inbound


async def test_health_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200 and response.json()["status"] == "ok"


async def test_redirect_rolling_day_and_send_time_recheck(monkeypatch):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    phone, at = inbound()

    class Window:
        last = None

        async def scalar(self, query):
            values = query.compile().params
            current = values["reserved_at"]
            assert phone not in str(values)
            assert "ON CONFLICT" in str(query)
            assert self.last is None or self.last <= current
            if self.last and self.last > current - timedelta(days=1):
                return None
            self.last = current
            return values["sender_hash"]

    db = Window()
    assert await redirect_reply.reserve(db, phone, at)
    assert not await redirect_reply.reserve(db, phone, NOW + timedelta(hours=23, minutes=59))
    assert await redirect_reply.reserve(db, phone, NOW + timedelta(hours=24))
    send = AsyncMock(return_value=SimpleNamespace(accepted=True))
    monkeypatch.setattr(redirect_reply, "send_payload", send)
    await redirect_reply.reply_once(phone, datetime.now(UTC) - timedelta(days=1))
    send.assert_not_called()
    await redirect_reply.reply_once(phone, datetime.now(UTC) - timedelta(seconds=1))
    send.assert_awaited_once()
    text = send.await_args.args[1]["text"]["body"]
    assert "booking page" in text and "WhatsApp" in text and phone not in text
