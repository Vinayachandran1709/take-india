"""Owner-operated privacy requests. Dry run is the default and nothing is scheduled."""

import argparse
import asyncio
import json
import os
from datetime import datetime, time, timedelta
from secrets import token_hex
from uuid import uuid4
from zoneinfo import ZoneInfo


class SubscriptionNotCancelled(Exception):
    """The provider did not confirm the cancellation, so the business must stay."""


async def provider_request(settings, method, path, payload=None):
    from app.services.billing_service import razorpay_request

    return await razorpay_request(settings, method, path, payload)


async def cancel_subscription(settings, subscription_id):
    """Stop future charges now. Anything except a confirmed end raises."""
    from app.core.exceptions import AppError

    finished = {"cancelled", "completed", "expired"}
    try:
        current = await provider_request(settings, "GET", f"/subscriptions/{subscription_id}")
        if current.get("id") == subscription_id and current.get("status") not in finished:
            current = await provider_request(
                settings, "POST", f"/subscriptions/{subscription_id}/cancel",
                {"cancel_at_cycle_end": False},
            )
    except AppError as exc:
        raise SubscriptionNotCancelled from exc
    if current.get("id") != subscription_id or current.get("status") not in finished:
        raise SubscriptionNotCancelled


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--lapsed", action="store_true")
    mode.add_argument("--customer", action="store_true")
    mode.add_argument("--merchant", action="store_true")
    parser.add_argument("--merchant-slug")
    parser.add_argument("--phone")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm")
    parser.add_argument("--owner-requested", action="store_true")
    args = parser.parse_args(argv)
    if (
        (args.lapsed and (args.apply or args.merchant_slug or args.phone or args.confirm
                          or args.owner_requested))
        or (not args.lapsed and not args.merchant_slug)
        or (args.customer != bool(args.phone))
        or (args.apply and args.confirm != args.merchant_slug)
        or (args.owner_requested and not args.merchant)
    ):
        parser.error("Select one scope and repeat the merchant slug to apply")
    return args


def locked_since(merchant, now):
    """The 60 days count from the last day the business could be used."""
    start = subscription_locked_since(merchant, now)
    if start is None or merchant.manual_access_until is None:
        return start
    zone = ZoneInfo(merchant.timezone)
    closed = datetime.combine(merchant.manual_access_until + timedelta(days=1), time(), zone)
    return max(start, closed)


def subscription_locked_since(merchant, now):
    from app.services.billing_service import billing_summary

    billing = billing_summary(merchant, now)
    if not billing["locked"]:
        return None
    status = billing["effective_status"]
    if status == "past_due":
        return billing["grace_ends_at"]
    if status == "cancelled":
        return billing["current_period_end"] or billing["trial_ends_at"]
    if status == "expired":
        return billing["grace_ends_at"] or billing["trial_ends_at"]
    return None


def qualifies_for_retirement(merchant, now):
    start = locked_since(merchant, now)
    return start is not None and now - start > timedelta(days=60)


async def count_rows(db, model, *conditions):
    from sqlalchemy import func, select

    return int(await db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)


async def erase_customer(db, merchant, phone, *, apply):
    from sqlalchemy import delete, func, or_, select, update

    from app.models import (
        Booking,
        BookingGuest,
        BookingManagementLink,
        ClientMessage,
        ClientPlan,
        Customer,
        CustomerMessage,
        CustomerMessageTask,
        MessageLog,
        MoneyEntry,
        NextVisit,
        Person,
        PlanDue,
        PlanLink,
        PlanUse,
    )

    identifier = await db.scalar(select(Customer.id).where(
        Customer.merchant_id == merchant.id, Customer.phone_number == phone,
    ))
    if identifier is None:
        return {"customers": 0, "bookings": 0, "links": 0, "messages": 0, "tasks": 0}
    booked = select(Booking.id).where(
        Booking.merchant_id == merchant.id, Booking.customer_id == identifier,
    )
    plans = select(ClientPlan.id).where(
        ClientPlan.merchant_id == merchant.id, ClientPlan.customer_id == identifier,
    )
    people = select(Person.id).where(
        Person.merchant_id == merchant.id, Person.customer_id == identifier,
    )
    related = {"links": BookingManagementLink, "messages": MessageLog, "tasks": CustomerMessageTask}
    plan_requests = select(func.concat("plan-request:", ClientPlan.id)).where(
        ClientPlan.merchant_id == merchant.id, ClientPlan.customer_id == identifier,
    )
    plan_key = func.concat("plan-check:", PlanDue.id, ":", PlanDue.client_plan_id)
    plan_payments = select(plan_key).where(
        PlanDue.merchant_id == merchant.id, PlanDue.client_plan_id.in_(plans),
    )
    plan_alerts = or_(
        MessageLog.dedupe_key.in_(plan_requests), MessageLog.dedupe_key.in_(plan_payments),
    )
    results = {
        "customers": 1,
        "bookings": await count_rows(db, Booking, Booking.id.in_(booked)),
    }
    for name, model in related.items():
        results[name] = await count_rows(
            db, model, model.merchant_id == merchant.id, model.booking_id.in_(booked),
        )
    for name, model, relation in (
        ("people", Person, Person.id.in_(people)),
        ("plan_links", PlanLink, PlanLink.client_plan_id.in_(plans)),
        ("client_messages", ClientMessage, ClientMessage.customer_id == identifier),
        ("automatic_messages", CustomerMessage, CustomerMessage.customer_id == identifier),
        ("next_visits", NextVisit, NextVisit.customer_id == identifier),
    ):
        results[name] = await count_rows(db, model, model.merchant_id == merchant.id, relation)
    results["messages"] += await count_rows(
        db, MessageLog, MessageLog.merchant_id == merchant.id, plan_alerts,
    )
    if not apply:
        return results
    await db.execute(plans.order_by(ClientPlan.id).with_for_update())
    await db.execute(booked.order_by(Booking.id).with_for_update())
    customer = await db.scalar(select(Customer).where(
        Customer.merchant_id == merchant.id, Customer.id == identifier,
    ).with_for_update())
    customer.full_name = "Deleted customer"
    customer.phone_number = "deleted-" + token_hex(4)
    customer.offers_opt_in_at = customer.offers_opt_in_version = customer.offers_opt_out_at = None
    customer.messages_ok_at = customer.messages_ok_version = customer.messages_stopped_at = None
    for model, condition in (
        (PlanLink, PlanLink.client_plan_id.in_(plans)),
        (ClientMessage, ClientMessage.customer_id == identifier),
        (CustomerMessage, CustomerMessage.customer_id == identifier),
        (NextVisit, NextVisit.customer_id == identifier),
    ):
        await db.execute(delete(model).where(model.merchant_id == merchant.id, condition))
    await db.execute(update(Person).where(
        Person.merchant_id == merchant.id, Person.id.in_(people),
    ).values(name="Deleted person", notes=None, is_active=False))
    await db.execute(update(BookingGuest).where(
        BookingGuest.merchant_id == merchant.id,
        or_(BookingGuest.booking_id.in_(booked), BookingGuest.person_id.in_(people)),
    ).values(name="Deleted person"))
    await db.execute(update(PlanDue).where(
        PlanDue.merchant_id == merchant.id, PlanDue.client_plan_id.in_(plans),
    ).values(txn_ref=None))
    await db.execute(update(PlanUse).where(
        PlanUse.merchant_id == merchant.id, PlanUse.client_plan_id.in_(plans),
    ).values(note=None))
    await db.execute(update(MoneyEntry).where(
        MoneyEntry.merchant_id == merchant.id,
        or_(MoneyEntry.booking_id.in_(booked), MoneyEntry.client_plan_id.in_(plans)),
    ).values(note=None, before=None))
    await db.execute(delete(MessageLog).where(MessageLog.merchant_id == merchant.id, plan_alerts))
    for model in related.values():
        await db.execute(delete(model).where(
            model.merchant_id == merchant.id, model.booking_id.in_(booked),
        ))
    await db.execute(update(Booking).where(
        Booking.merchant_id == merchant.id, Booking.customer_id == identifier,
    ).values(
        customer_display_name=None, customer_note=None, custom_field_responses={},
        payment_txn_ref=None, public_token_hash=None, management_token_hash=None,
        whatsapp_consent_at=None, consent_text_version=None, retention_disclosed=False,
        refund_note=None,
    ))
    return results


async def merchant_counts(db, merchant):
    from app.models import (
        BillingPayment,
        Booking,
        ClientPlan,
        Customer,
        MediaAsset,
        MerchantFaq,
        MoneyEntry,
        Person,
        Service,
    )

    models = {
        "services": Service, "customers": Customer, "bookings": Booking, "photos": MediaAsset,
        "questions": MerchantFaq, "billing_payments_kept": BillingPayment,
        "people": Person, "plans": ClientPlan, "money_entries": MoneyEntry,
    }
    return {name: await count_rows(db, model, model.merchant_id == merchant.id)
            for name, model in models.items()}


async def erase_merchant(db, merchant, *, apply):
    from sqlalchemy import delete, or_, select

    from app.models import (
        AffiliateDelivery,
        AuthSession,
        BatchSchedule,
        BillingPayment,
        BillingWebhookEvent,
        Booking,
        BookingGuest,
        BookingManagementLink,
        ClassMark,
        ClientMessage,
        ClientPlan,
        ClientPlanService,
        ContactCheck,
        Customer,
        CustomerMessage,
        CustomerMessageTask,
        ImportRun,
        InstagramAutoDm,
        InstagramComment,
        InstagramConnection,
        InstagramLogin,
        ManualAccessRecord,
        MediaAsset,
        MerchantFaq,
        MerchantPaymentConfig,
        MerchantSlugAlias,
        MessageLog,
        MoneyEntry,
        NextVisit,
        OperatingHour,
        PasswordReset,
        PaymentCaptureAnomaly,
        PaymentTransaction,
        PaymentWebhookEvent,
        Person,
        PlanBatch,
        PlanDue,
        PlanLink,
        PlanOffer,
        PlanOfferService,
        PlanUse,
        ScheduleException,
        Service,
        ServiceCustomField,
        ServiceStaff,
        StaffMember,
        WhatsAppConnection,
    )
    from app.services.media import asset_keys

    mid = merchant.id
    report = await merchant_counts(db, merchant)
    if not apply:
        return report, []
    assets = list(await db.scalars(select(MediaAsset).where(MediaAsset.merchant_id == mid)))
    objects = asset_keys(assets)
    merchant.owner_staff_id = merchant.onboarding_first_service_id = None
    await db.flush()
    subscriptions = select(BillingPayment.razorpay_subscription_id).where(
        BillingPayment.merchant_id == mid
    )
    await db.execute(delete(BillingWebhookEvent).where(or_(
        BillingWebhookEvent.subscription_id.in_(subscriptions),
        BillingWebhookEvent.subscription_id == merchant.razorpay_subscription_id
        if merchant.razorpay_subscription_id else False,
    )))
    await db.execute(delete(PaymentCaptureAnomaly).where(
        PaymentCaptureAnomaly.transaction_id.in_(select(PaymentTransaction.id).where(
            PaymentTransaction.merchant_id == mid
        ))
    ))
    await db.execute(delete(PaymentWebhookEvent).where(
        PaymentWebhookEvent.config_id.in_(select(MerchantPaymentConfig.id).where(
            MerchantPaymentConfig.merchant_id == mid
        ))
    ))
    for model in (
        InstagramComment, InstagramAutoDm, InstagramConnection, InstagramLogin,
        CustomerMessage, WhatsAppConnection,
        PaymentTransaction, MerchantPaymentConfig, BookingManagementLink, CustomerMessageTask,
        MessageLog, MediaAsset, ClientMessage, NextVisit, MoneyEntry, PlanUse, ClassMark,
        BookingGuest, Booking, PlanLink, PlanDue, ClientPlanService, PlanBatch, ClientPlan,
        PlanOfferService, PlanOffer, Person, ImportRun, ScheduleException, BatchSchedule,
        ServiceCustomField,
        ServiceStaff, Service, StaffMember, OperatingHour, Customer, MerchantFaq, MerchantSlugAlias,
        ContactCheck, AuthSession, PasswordReset, ManualAccessRecord,
        AffiliateDelivery,
    ):
        await db.execute(delete(model).where(model.merchant_id == mid))
    if report["billing_payments_kept"]:
        placeholder = uuid4().hex
        merchant.is_active = False
        merchant.auth_version += 1
        merchant.slug = "deleted-" + placeholder
        merchant.business_name = "Deleted business"
        merchant.owner_name = "Deleted owner"
        merchant.email = placeholder + "@deleted.invalid"
        merchant.password_hash = "!deleted-" + placeholder
        merchant.phone_number = ""
        merchant.referral_code = merchant.referral_captured_at = merchant.referral_note = None
        for field in (
            "business_vertical", "area", "owner_alert_phone", "maps_url", "city",
            "logo_url", "cover_image_url", "address", "google_place_id", "upi_id",
            "upi_payee_name", "email_verified_at", "alert_phone_verified",
            "onboarding_service_hash", "settings_pin_hash", "settings_pin_locked_until",
            "station_limit", "review_url", "setup_hidden_at",
        ):
            setattr(merchant, field, None)
        merchant.upi_button_enabled = False
        merchant.settings_pin_failures = 0
        merchant.morning_message_hour = None
        merchant.monthly_report_email = False
        merchant.setup_marks = {}
        merchant.manual_access_until = None
    else:
        await db.delete(merchant)
    return report, objects


async def run_operator(args, settings, sessions, now):
    try:
        return await run_request(args, settings, sessions, now)
    except SubscriptionNotCancelled:
        return 2, {"mode": "stopped", "reason": (
            "The Razorpay subscription could not be cancelled. Nothing was deleted. "
            "Cancel it in Razorpay or try again later."
        )}


async def run_request(args, settings, sessions, now):
    from sqlalchemy import select, text
    from starlette.concurrency import run_in_threadpool

    from app.core.phone import normalize_phone_number
    from app.models import Merchant
    from app.services.media import delete_objects, media_config

    if args.apply and (not args.merchant_slug or args.confirm != args.merchant_slug):
        return 2, {"mode": "refused"}
    mode = "applied" if args.apply else "dry_run"
    photo_keys = []
    async with sessions() as db, db.begin():
        if not args.apply:
            await db.execute(text("SET TRANSACTION READ ONLY"))
        if args.lapsed:
            candidates = await db.scalars(select(Merchant).order_by(Merchant.slug))
            return 0, {"mode": "lapsed", "merchants": [
                {"slug": item.slug, **await merchant_counts(db, item)}
                for item in candidates if qualifies_for_retirement(item, now)
            ]}
        query = select(Merchant).where(Merchant.slug == args.merchant_slug)
        if args.apply:
            query = query.with_for_update()
        merchant = await db.scalar(query)
        if merchant is None:
            return 0, {"mode": mode, "merchants": 0}
        if args.customer:
            result = await erase_customer(
                db, merchant, normalize_phone_number(args.phone), apply=args.apply,
            )
        else:
            if (args.apply and settings.environment.lower() == "production"
                    and not args.owner_requested and not qualifies_for_retirement(merchant, now)):
                return 2, {"mode": "refused"}
            subscription = merchant.razorpay_subscription_id
            # "cancelled" is stored only after Razorpay confirmed it.
            if merchant.subscription_status == "cancelled":
                subscription = None
            result, photo_keys = await erase_merchant(db, merchant, apply=args.apply)
            result["subscription_to_cancel"] = int(subscription is not None)
            if photo_keys and not all(media_config(settings).values()):
                # Roll the database back rather than orphaning photos with no storage access.
                raise RuntimeError("Storage configuration unavailable")
            if args.apply and subscription:
                # Last step before the commit: a failure here rolls the whole deletion back.
                await db.flush()
                await cancel_subscription(settings, subscription)
    failed = await run_in_threadpool(delete_objects, photo_keys) if photo_keys else 0
    return int(bool(failed)), {"mode": mode, **result, "photo_cleanup_failed": failed}


async def main(argv=None):
    args = arguments(argv)
    os.environ["TAKE_INDIA_ENV_FILE"] = ""
    from app.core.clock import utc_now
    from app.core.config import get_settings
    from app.core.database import SessionLocal, engine

    status, result = 2, {"mode": "refused"}
    if SessionLocal is not None:
        try:
            status, result = await run_operator(args, get_settings(), SessionLocal, utc_now())
        except Exception:
            status, result = 2, {"mode": "failed"}
        finally:
            await engine.dispose()
    print(json.dumps(result, sort_keys=True))
    return status


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
