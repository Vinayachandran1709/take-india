"""Unit-mode plugin: refuse real database/network connections in every test."""

import inspect
import socket

import pytest


def forbidden(*args, **kwargs):
    raise AssertionError("Real database/provider connections are forbidden in database-free mode")


@pytest.fixture(autouse=True)
def block_real_connections(monkeypatch):
    import asyncpg
    from sqlalchemy.engine import Engine

    from app.core import auth_limits, booking_limits
    from app.core.auth_limits import AuthRateLimiter
    from app.services.turnstile import get_turnstile_verifier
    from app.v1_main import app

    async def synthetic_verifier(*args):
        return None

    previous = app.dependency_overrides.get(get_turnstile_verifier)
    app.dependency_overrides[get_turnstile_verifier] = lambda: synthetic_verifier

    monkeypatch.setattr(booking_limits, "creation_limiter", AuthRateLimiter())
    monkeypatch.setattr(auth_limits, "limiter", AuthRateLimiter())

    original = socket.socket.connect

    def connect(sock, *args, **kwargs):
        caller = inspect.currentframe().f_back
        # Windows asyncio's private wake-up socketpair does not contact a service.
        if (caller.f_code.co_name == "_fallback_socketpair"
                and caller.f_code.co_filename == socket.__file__):
            return original(sock, *args, **kwargs)
        return forbidden()

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(asyncpg, "connect", forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    yield
    if previous is None:
        app.dependency_overrides.pop(get_turnstile_verifier, None)
    else:
        app.dependency_overrides[get_turnstile_verifier] = previous
