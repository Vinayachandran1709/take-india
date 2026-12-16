import math
import uuid
from datetime import timedelta

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.clock import Clock, utc_now
from app.core.config import get_settings
from app.core.exceptions import AppError

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def _jwt_secret() -> str:
    secret_value = get_settings().jwt_secret_key
    if secret_value is None or len(secret_value.get_secret_value()) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    return secret_value.get_secret_value()


def create_access_token(
    merchant_id: uuid.UUID, clock: Clock = utc_now, *, session_id: uuid.UUID | None = None,
    auth_version: int = 0,
) -> str:
    settings = get_settings()
    now = clock()
    payload = {
        "sub": str(merchant_id),
        "type": "access",
        "av": auth_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    if session_id is not None:
        payload["sid"] = str(session_id)
    return jwt.encode(payload, _jwt_secret(), algorithm=settings.jwt_algorithm)


def decode_access_claims(token: str, clock: Clock = utc_now) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=[settings.jwt_algorithm], options={
            "verify_exp": False, "verify_iat": False, "verify_nbf": False,
            "require": ["sub", "type", "iat", "exp"],
        })
        if payload.get("type") != "access":
            raise InvalidTokenError("Invalid token type")
        uuid.UUID(payload["sub"])
        if payload.get("sid") is not None:
            uuid.UUID(payload["sid"])
        if type(payload.get("av", 0)) is not int or payload.get("av", 0) < 0:
            raise InvalidTokenError("Invalid authentication version")
        for field in ("iat", "exp", "nbf"):
            value = payload.get(field)
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                raise InvalidTokenError("Invalid token time")
        now = clock().timestamp()
        if (payload["exp"] <= now or payload["iat"] > now
                or payload["exp"] <= payload["iat"] or payload.get("nbf", 0) > now):
            raise InvalidTokenError("Invalid or expired token time")
        return payload
    except (InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise AppError(
            "AUTHENTICATION_REQUIRED", "A valid access token is required", 401
        ) from exc


def decode_access_token(token: str, clock: Clock = utc_now) -> uuid.UUID:
    return uuid.UUID(decode_access_claims(token, clock)["sub"])

