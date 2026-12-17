"""One server-side Siteverify call; raw tokens never enter persistent state or logs."""

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Annotated
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, Request

from app.api.dependencies import CurrentClock
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.waitlist_rate_limit import client_address
from app.schemas.api import BookingInitiateRequest


async def validate_token(token, remote_ip, now):
    settings = get_settings()
    if not settings.turnstile_secret_key:
        raise AppError("VERIFICATION_UNAVAILABLE", "Booking verification is unavailable", 503)
    raw = token.get_secret_value() if token is not None else ""
    if not raw or len(raw) > 2048:
        raise AppError("VERIFICATION_REQUIRED", "Complete the booking verification", 400)
    try:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            response = await client.post("https://challenges.cloudflare.com/turnstile/v0/siteverify",
                json={"secret": settings.turnstile_secret_key.get_secret_value(),
                      "response": raw, "remoteip": remote_ip})
        if response.status_code != 200:
            raise ValueError("Siteverify unavailable")
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid Siteverify response")
    except (httpx.RequestError, ValueError) as exc:
        raise AppError(
            "VERIFICATION_UNAVAILABLE", "Booking verification is unavailable", 503,
        ) from exc
    valid = (data.get("success") is True and data.get("action") == "booking"
             and data.get("hostname") == urlsplit(settings.public_storefront_url).hostname)
    try:
        issued = datetime.fromisoformat(data.get("challenge_ts", "").replace("Z", "+00:00"))
        valid = valid and issued.utcoffset() is not None and (
            now - timedelta(seconds=300) < issued <= now + timedelta(seconds=30))
    except (ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise AppError(
            "VERIFICATION_REQUIRED", "Refresh the booking verification and try again", 400,
        )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_turnstile_verifier():
    # Only isolated test runners override this external boundary using FastAPI DI.
    return validate_token


async def verify_public_booking(
    payload: BookingInitiateRequest, request: Request, clock: CurrentClock,
    verifier: Annotated[Callable, Depends(get_turnstile_verifier)],
):
    return await verifier(payload.turnstile_token, client_address(request), clock())
