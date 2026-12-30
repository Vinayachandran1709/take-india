"""Opaque customer booking-management bearer tokens."""

import base64
import hashlib
import hmac
import secrets


def new_management_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, token_digest(token)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def repeatable_management_token(secret: str, request_id) -> tuple[str, str]:
    """The same private link for the same request, so a retry needs no stored token."""
    raw = hmac.new(secret.encode(), f"booking:{request_id}".encode(), hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    return token, token_digest(token)
