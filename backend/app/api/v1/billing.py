"""Authenticated merchant subscription billing API."""

import logging

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import BillingPayment, Merchant
from app.schemas.billing import (
    BillingActionResponse,
    BillingDetail,
    BillingPaymentOut,
    BillingSummary,
    ConfirmRequest,
    SubscribeResponse,
)
from app.services.billing_service import (
    billing_summary,
    bound_subscription_price,
    confirmation_problem,
    razorpay_request,
    require_billing_config,
    subscription_payload,
    validate_plan,
)

router = APIRouter(prefix="/billing", tags=["billing"])
logger = logging.getLogger(__name__)


async def approved_at_razorpay(settings, merchant, subscription_id) -> bool:
    try:
        current = await razorpay_request(settings, "GET", f"/subscriptions/{subscription_id}")
    except AppError:
        return False
    plan_id = bound_subscription_price(merchant, settings)[0]
    return bool(
        plan_id
        and current.get("id") == subscription_id
        and current.get("plan_id") == plan_id
        and current.get("status") in ("authenticated", "active")
    )


async def lock_owner(db, merchant):
    """Lock and reload the business: another request may have saved a subscription meanwhile."""
    return await db.scalar(
        select(Merchant)
        .where(Merchant.id == merchant.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("", response_model=BillingDetail)
async def get_billing(
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock, response: Response
) -> BillingDetail:
    _no_cache(response)
    payments = list(
        await db.scalars(
            select(BillingPayment)
            .where(BillingPayment.merchant_id == merchant.id)
            .order_by(BillingPayment.created_at.desc(), BillingPayment.id.desc())
            .limit(12)
        )
    )
    return BillingDetail(
        summary=BillingSummary.model_validate(billing_summary(merchant, clock())),
        payments=[BillingPaymentOut.model_validate(payment) for payment in payments],
    )


@router.post("/subscribe", response_model=SubscribeResponse)
async def subscribe(
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock, response: Response
) -> SubscribeResponse:
    _no_cache(response)
    if merchant.trial_ends_at is None:
        raise AppError("SETUP_REQUIRED", "Finish setup before subscribing.", 409)
    settings = get_settings()
    require_billing_config(settings)
    locked_merchant = await lock_owner(db, merchant)
    if locked_merchant is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Merchant account is unavailable", 401)
    if (
        locked_merchant.subscription_status == "cancelled"
        and locked_merchant.current_period_end is not None
        and locked_merchant.current_period_end > clock()
    ):
        raise AppError(
            "BILLING_PERIOD_ACTIVE",
            "Your paid period is still active; subscribe after it ends",
            409,
        )
    # "expired" is also saved for a new subscription that waits for its first payment.
    if (locked_merchant.razorpay_subscription_id
            and locked_merchant.subscription_status != "cancelled"):
        current = await razorpay_request(
            settings, "GET", f"/subscriptions/{locked_merchant.razorpay_subscription_id}"
        )
        finished = current.get("status") in ("cancelled", "completed", "expired")
        if current.get("id") != locked_merchant.razorpay_subscription_id or not finished and (
            not bound_subscription_price(locked_merchant, settings)[0]
            or current.get("plan_id") != bound_subscription_price(locked_merchant, settings)[0]
        ):
            raise AppError("BILLING_UNAVAILABLE", "Subscription status could not be verified", 503)
        if current.get("status") in (
            "created",
            "authenticated",
            "active",
            "pending",
            "halted",
            "paused",
            "resumed",
        ):
            return SubscribeResponse(
                subscription_id=locked_merchant.razorpay_subscription_id,
                key_id=settings.razorpay_key_id,
                amount_paise=bound_subscription_price(locked_merchant, settings)[1],
            )
        if not finished:
            raise AppError("BILLING_UNAVAILABLE", "Subscription status could not be verified", 503)
    plan = await razorpay_request(settings, "GET", f"/plans/{settings.razorpay_plan_id}")
    if not validate_plan(plan, settings):
        raise AppError("BILLING_PLAN_MISMATCH", "The billing plan needs verification", 503)
    created = await razorpay_request(
        settings, "POST", "/subscriptions", subscription_payload(locked_merchant, settings, clock())
    )
    subscription_id = created.get("id")
    if (
        not isinstance(subscription_id, str)
        or not subscription_id.startswith("sub_")
        or created.get("plan_id") != settings.razorpay_plan_id
    ):
        raise AppError("BILLING_UNAVAILABLE", "Billing provider returned an invalid response", 503)
    locked_merchant.razorpay_subscription_id = subscription_id
    locked_merchant.subscription_plan_id = settings.razorpay_plan_id
    locked_merchant.subscription_amount_paise = 199900
    locked_merchant.subscription_legacy_eligible = False
    locked_merchant.cancel_at_period_end = False
    locked_merchant.checkout_confirmed_at = None
    locked_merchant.subscription_authenticated_at = None
    # A new subscription does not grant access until Razorpay confirms its first cycle.
    locked_merchant.subscription_status = (
        "trialing" if clock() < locked_merchant.trial_ends_at else "expired"
    )
    locked_merchant.current_period_end = None
    await db.commit()
    return SubscribeResponse(subscription_id=subscription_id, key_id=settings.razorpay_key_id)


@router.post("/confirm", response_model=BillingActionResponse)
async def confirm(
    payload: ConfirmRequest,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
    response: Response,
) -> BillingActionResponse:
    _no_cache(response)
    if merchant.trial_ends_at is None:
        raise AppError("SETUP_REQUIRED", "Finish setup before subscribing.", 409)
    settings = get_settings()
    require_billing_config(settings)
    invalid = AppError("BILLING_CONFIRMATION_INVALID", "Subscription confirmation is invalid", 400)
    subscription_id = merchant.razorpay_subscription_id
    if not subscription_id:
        raise invalid
    problem = confirmation_problem(
        settings.razorpay_key_secret.get_secret_value(),
        payload.razorpay_payment_id,
        payload.razorpay_subscription_id,
        subscription_id,
        payload.razorpay_signature,
    )
    if problem:
        # Ask before taking the lock: Razorpay's webhook needs the same row.
        approved = await approved_at_razorpay(settings, merchant, subscription_id)
        logger.warning(
            "Razorpay confirmation did not match: %s; approved at Razorpay: %s",
            problem, "yes" if approved else "no",
        )
        if not approved:
            raise invalid
    merchant = await lock_owner(db, merchant)
    if merchant is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Merchant account is unavailable", 401)
    if merchant.razorpay_subscription_id != subscription_id:
        raise invalid
    if merchant.subscription_authenticated_at is None:
        merchant.checkout_confirmed_at = clock()
    await db.commit()
    # The webhook, not Checkout, controls entitlement and the effective status.
    return BillingActionResponse(
        status="authorized"
        if (merchant.subscription_authenticated_at or merchant.trial_ends_at > clock())
        else "processing"
    )


@router.post("/cancel", response_model=BillingActionResponse)
async def cancel(
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock, response: Response
) -> BillingActionResponse:
    _no_cache(response)
    settings = get_settings()
    require_billing_config(settings)
    locked_merchant = await lock_owner(db, merchant)
    if locked_merchant is None or not locked_merchant.razorpay_subscription_id:
        raise AppError("BILLING_NOT_FOUND", "There is no subscription to cancel", 404)
    if locked_merchant.subscription_status == "cancelled":
        return BillingActionResponse(status="cancelled")
    if locked_merchant.cancel_at_period_end:
        return BillingActionResponse(status="cancel_scheduled")
    subscription_id = locked_merchant.razorpay_subscription_id
    current = await razorpay_request(settings, "GET", f"/subscriptions/{subscription_id}")
    if (
        not bound_subscription_price(locked_merchant, settings)[0]
        or current.get("id") != subscription_id
        or current.get("plan_id") != bound_subscription_price(locked_merchant, settings)[0]
    ):
        raise AppError("BILLING_UNAVAILABLE", "Subscription status could not be verified", 503)
    provider_status = current.get("status")
    paid_count = current.get("paid_count")
    if not isinstance(paid_count, int) or isinstance(paid_count, bool) or paid_count < 0:
        raise AppError("BILLING_UNAVAILABLE", "Subscription status could not be verified", 503)
    if provider_status == "cancelled":
        locked_merchant.subscription_status = "cancelled"
        locked_merchant.cancel_at_period_end = False
        await db.commit()
        return BillingActionResponse(status="cancelled")
    before_first_cycle = paid_count == 0 and provider_status in ("created", "authenticated")
    if not before_first_cycle and (
        provider_status not in ("active", "resumed")
        or locked_merchant.current_period_end is None
        or locked_merchant.current_period_end <= clock()
    ):
        raise AppError(
            "BILLING_CYCLE_NOT_STARTED",
            "Cancellation is unavailable in the current subscription state",
            409,
        )
    result = await razorpay_request(
        settings,
        "POST",
        f"/subscriptions/{subscription_id}/cancel",
        {"cancel_at_cycle_end": not before_first_cycle},
    )
    if result.get("id") != subscription_id:
        raise AppError("BILLING_UNAVAILABLE", "Billing provider returned an invalid response", 503)
    if before_first_cycle:
        if result.get("status") != "cancelled":
            raise AppError("BILLING_UNAVAILABLE", "Cancellation was not confirmed", 503)
        locked_merchant.subscription_status = "cancelled"
        locked_merchant.current_period_end = None
        locked_merchant.cancel_at_period_end = False
        locked_merchant.checkout_confirmed_at = None
        locked_merchant.subscription_authenticated_at = None
        status = "cancelled"
    else:
        locked_merchant.cancel_at_period_end = True
        status = "cancel_scheduled"
    await db.commit()
    return BillingActionResponse(status=status)
