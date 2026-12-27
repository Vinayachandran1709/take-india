from fastapi import APIRouter, Depends, Request, Response
from pwdlib.exceptions import UnknownHashError
from pydantic import BaseModel, Field, SecretStr

from app.api.dependencies import (
    CurrentClock,
    CurrentMerchant,
    DatabaseSession,
    require_billing_access,
)
from app.core.auth_limits import limit_auth_request
from app.core.exceptions import AppError
from app.core.security import hash_password, verify_password
from app.services.settings_pin import (
    PIN_WINDOW,
    clear_unlocks,
    lock_pin_account,
    save_pin_attempt,
    strong_pin,
)

router = APIRouter(
    prefix="/auth/pin", tags=["owner PIN"], dependencies=[Depends(require_billing_access)],
)


class PinValue(BaseModel):
    pin: SecretStr = Field(max_length=12)


class PasswordProof(BaseModel):
    password: SecretStr = Field(max_length=1024)


class PinChange(PasswordProof):
    pin: SecretStr | None = Field(max_length=12)


def matches(secret, digest):
    try:
        return bool(digest and verify_password(secret.get_secret_value(), digest))
    except UnknownHashError:
        return False


def check_password(credential, account):
    if not matches(credential, account.password_hash):
        raise AppError("PASSWORD_INCORRECT", "That account password is incorrect", 403)


@router.put("")
async def change_pin(
    payload: PinChange, request: Request, response: Response,
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
):
    await limit_auth_request(request, "pin-password")
    account, session = await lock_pin_account(db, merchant, request.state.auth_session_id, clock)
    now = clock()
    if account.settings_pin_hash and (
        session.settings_unlocked_until is None or session.settings_unlocked_until <= now
    ):
        raise AppError("PIN_REQUIRED", "Enter the owner PIN to continue", 403)
    check_password(payload.password, account)
    pin = payload.pin.get_secret_value() if payload.pin is not None else None
    if pin is not None and not strong_pin(pin):
        raise AppError("INVALID_PIN", "Use four digits. Avoid repeated digits or sequences.", 400)
    account.settings_pin_hash = hash_password(pin) if pin is not None else None
    account.settings_pin_locked_until = None
    account.settings_pin_failures = 0
    await clear_unlocks(db, account.id)
    if pin is not None:
        session.settings_unlocked_until = now + PIN_WINDOW
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"configured": pin is not None}


@router.post("/unlock")
async def unlock_pin(
    payload: PinValue, request: Request, response: Response,
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
):
    account, session = await lock_pin_account(db, merchant, request.state.auth_session_id, clock)
    now = clock()
    if account.settings_pin_locked_until is not None and account.settings_pin_locked_until > now:
        raise AppError("PIN_LOCKED", "Try again in 15 minutes or use your account password.", 403)
    accepted = not account.settings_pin_hash or matches(payload.pin, account.settings_pin_hash)
    await save_pin_attempt(db, account, session, now, accepted)
    if not accepted:
        message = ("Try again in 15 minutes or use your account password."
                   if account.settings_pin_locked_until else "That PIN is incorrect")
        code = "PIN_LOCKED" if account.settings_pin_locked_until else "PIN_INCORRECT"
        raise AppError(code, message, 403)
    response.headers["Cache-Control"] = "no-store"
    return {"unlocked": True}


@router.post("/recover")
async def recover_pin(
    payload: PasswordProof, request: Request, response: Response,
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
):
    await limit_auth_request(request, "pin-password")
    account, session = await lock_pin_account(db, merchant, request.state.auth_session_id, clock)
    check_password(payload.password, account)
    await save_pin_attempt(db, account, session, clock(), True)
    response.headers["Cache-Control"] = "no-store"
    return {"unlocked": True}


@router.post("/lock", status_code=204)
async def lock_pin(
    request: Request, response: Response,
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
):
    _, session = await lock_pin_account(db, merchant, request.state.auth_session_id, clock)
    session.settings_unlocked_until = None
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
