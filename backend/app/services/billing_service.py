"""Subscription entitlement and Razorpay protocol helpers.

Only the billing API calls Razorpay; importing this module never makes a request.
"""

import hashlib
import hmac
import math
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.core.clock import require_aware_utc
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.models import Merchant

RAZORPAY_API = "https://api.razorpay.com/v1"


def bound_subscription_price(merchant, settings):
    """Unknown plans fail closed; only migration-marked subscriptions may use legacy config."""
    plan = getattr(merchant, "subscription_plan_id", None)
    amount = getattr(merchant, "subscription_amount_paise", None)
    if plan and amount:
        return plan, amount
    if getattr(merchant, "subscription_legacy_eligible", False):
        legacy_plan = getattr(settings, "razorpay_legacy_plan_id", None)
        return (legacy_plan, 149900) if legacy_plan else (None, None)
    return None, None


def manual_access(merchant, now):
    """The last day typein keeps this business open by hand, or None when it has passed."""
    until = getattr(merchant, "manual_access_until", None)
    if not isinstance(until, date) or now.astimezone(ZoneInfo(merchant.timezone)).date() > until:
        return None
    return until


def billing_summary(merchant: Merchant, now: datetime) -> dict[str, Any]:
    """The subscription as Razorpay reported it, opened by hand while that date lasts."""
    summary = subscription_summary(merchant, now)
    if until := manual_access(merchant, require_aware_utc(now)):
        summary.update(locked=False, manual_access_until=until)
    return summary


def subscription_summary(merchant: Merchant, now: datetime) -> dict[str, Any]:
    now = require_aware_utc(now)
    if getattr(merchant, "is_demo_store", False) is True:
        return {
            "effective_status": "demo",
            "trial_ends_at": None,
            "days_left": 0,
            "current_period_end": None,
            "grace_ends_at": None,
            "cancel_at_period_end": False,
            "has_subscription": False,
            "locked": False,
            "authorization_confirmed": False,
            "processing": False,
        }
    if merchant.trial_ends_at is None:
        return {
            "effective_status": "setup",
            "trial_ends_at": None,
            "days_left": 0,
            "current_period_end": None,
            "grace_ends_at": None,
            "cancel_at_period_end": False,
            "has_subscription": False,
            "locked": merchant.onboarding_status == "complete",
            "authorization_confirmed": False,
            "processing": False,
        }
    trial_end = require_aware_utc(merchant.trial_ends_at)
    period_end = (
        require_aware_utc(merchant.current_period_end) if merchant.current_period_end else None
    )
    status = merchant.subscription_status
    delinquent_at = (
        require_aware_utc(merchant.billing_delinquent_at)
        if merchant.billing_delinquent_at
        else None
    )
    grace_end = None
    if status == "trialing" and now >= trial_end:
        status = "expired"
        # Razorpay starts the first charge itself and can be hours late. An approved
        # subscription stays open for the same days as a failed payment.
        if merchant.razorpay_subscription_id and merchant.subscription_authenticated_at:
            grace_end = trial_end + timedelta(days=get_settings().billing_grace_days)
            if now < grace_end:
                status = "payment_pending"
    elif status == "active" and (period_end is None or now >= period_end):
        status = "past_due"
        delinquent_at = delinquent_at or period_end
    if status == "past_due" and delinquent_at:
        grace_end = delinquent_at + timedelta(days=get_settings().billing_grace_days)
    if status in ("trialing", "payment_pending", "active"):
        locked = False
    elif status == "cancelled":
        locked = now >= (period_end or trial_end)
    elif status == "past_due":
        locked = grace_end is None or now >= grace_end
    else:
        locked = True
    return {
        "subscription_amount_paise": bound_subscription_price(merchant, get_settings())[1],
        "new_plan_amount_paise": 199900,
        "effective_status": status,
        "trial_ends_at": trial_end,
        "days_left": max(0, math.ceil((trial_end - now).total_seconds() / 86400))
        if status == "trialing"
        else 0,
        "current_period_end": period_end,
        "grace_ends_at": grace_end,
        "cancel_at_period_end": merchant.cancel_at_period_end,
        "has_subscription": merchant.razorpay_subscription_id is not None,
        "locked": locked,
        "authorization_confirmed": merchant.checkout_confirmed_at is not None
        or merchant.subscription_authenticated_at is not None,
        "processing": merchant.checkout_confirmed_at is not None
        and merchant.subscription_authenticated_at is None
        and now >= trial_end,
    }


def require_billing_config(settings: Settings) -> None:
    if not all(
        (
            settings.razorpay_key_id,
            settings.razorpay_key_secret,
            settings.razorpay_webhook_secret,
            settings.razorpay_plan_id,
        )
    ):
        raise AppError("BILLING_UNAVAILABLE", "Billing is not configured", 503)
    expected = "rzp_live_" if settings.environment.lower() == "production" else "rzp_test_"
    if not settings.razorpay_key_id.startswith(expected):
        raise AppError("BILLING_UNAVAILABLE", "Billing is not configured for this environment", 503)


def subscription_payload(merchant: Merchant, settings: Settings, now: datetime) -> dict[str, Any]:
    """Use a five-minute margin so a nearly elapsed trial does not send a past start_at."""
    data: dict[str, Any] = {
        "plan_id": settings.razorpay_plan_id,
        "total_count": settings.billing_total_count,
        "quantity": 1,
        "customer_notify": 1,
        "notes": {"merchant_id": str(merchant.id)},
    }
    if require_aware_utc(merchant.trial_ends_at) > require_aware_utc(now) + timedelta(minutes=5):
        data["start_at"] = int(merchant.trial_ends_at.timestamp())
    return data


def verify_checkout_signature(
    secret: str, payment_id: str, server_subscription_id: str, signature: str
) -> bool:
    message = f"{payment_id}|{server_subscription_id}".encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def confirmation_problem(
    secret: str, payment_id: str, returned_id: str, saved_id: str, signature: str
) -> str | None:
    """Say why a Checkout confirmation does not match. The answer is safe to log."""
    if returned_id != saved_id:
        return "subscription_id_differs"
    if verify_checkout_signature(secret, payment_id, saved_id, signature):
        return None
    if verify_checkout_signature(secret.strip(), payment_id, saved_id, signature):
        return "saved_secret_has_spaces"
    if verify_checkout_signature(secret, saved_id, payment_id, signature):
        return "other_order"
    return "signature_differs"


def verify_webhook_signature(secret: str, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def validate_plan(plan: dict[str, Any], settings: Settings) -> bool:
    item = plan.get("item")
    return (
        plan.get("id") == settings.razorpay_plan_id
        and plan.get("period") == "monthly"
        and plan.get("interval") == 1
        and isinstance(item, dict)
        and item.get("amount") == settings.billing_plan_amount_paise == 199900
        and item.get("currency") == "INR"
    )


async def razorpay_request(
    settings: Settings, method: str, path: str, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    require_billing_config(settings)
    try:
        async with httpx.AsyncClient(
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret.get_secret_value()),
            timeout=httpx.Timeout(10.0),
        ) as client:
            response = await client.request(method, f"{RAZORPAY_API}{path}", json=payload)
    except httpx.RequestError as exc:
        raise AppError("BILLING_UNAVAILABLE", "Billing provider is unavailable", 503) from exc
    if not response.is_success:
        # Razorpay responses may reflect request data. Do not include their body in logs or errors.
        raise AppError(
            "BILLING_UNAVAILABLE", "Billing provider could not complete the request", 503
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise AppError(
            "BILLING_UNAVAILABLE", "Billing provider returned an invalid response", 503
        ) from exc
    if not isinstance(data, dict):
        raise AppError("BILLING_UNAVAILABLE", "Billing provider returned an invalid response", 503)
    return data
