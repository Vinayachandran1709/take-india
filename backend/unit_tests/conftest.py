"""Keep independent request tests from sharing the process-wide booking rate limit."""

import pytest

from app.core import auth_limits, booking_limits
from app.core.auth_limits import AuthRateLimiter


@pytest.fixture(autouse=True)
def isolated_public_booking_limiter(monkeypatch):
    monkeypatch.setattr(booking_limits, "creation_limiter", AuthRateLimiter())
    monkeypatch.setattr(auth_limits, "limiter", AuthRateLimiter())
