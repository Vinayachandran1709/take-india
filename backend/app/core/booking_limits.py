"""Public writes only; reuse the bounded, per-instance authentication limiter."""

from fastapi import Request

from app.core.auth_limits import AuthRateLimiter
from app.core.waitlist_rate_limit import client_address

creation_limiter = AuthRateLimiter()


async def limit_public_booking(request: Request):
    await creation_limiter.check(
        f"booking:{client_address(request)}", max_requests=10, window_seconds=60,
    )
