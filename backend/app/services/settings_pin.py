from datetime import timedelta

from sqlalchemy import select, update

from app.core.exceptions import AppError
from app.models import AuthSession, Merchant

PIN_WINDOW = timedelta(minutes=15)

# This inventory is matched against the mounted owner routes by test_settings_pin.
OPEN_ROUTES = {
    "GET /merchants/me/setup",
    "GET /merchants/me/clients", "POST /merchants/me/clients",
    "GET /merchants/me/clients/{client_id}",
    "PATCH /merchants/me/clients/{client_id}", "POST /merchants/me/clients/{client_id}/stop",
    "PUT /merchants/me/clients/{client_id}/people/{person_id}",
    "GET /auth/me",
    "POST /auth/pin/unlock", "POST /auth/pin/recover", "POST /auth/pin/lock",
    "GET /billing",
    "POST /merchant/bookings/{booking_id}/whatsapp/stop",
    "POST /bookings/manual", "POST /bookings/series", "POST /bookings/series/preview",
    "GET /merchants/me/agenda", "GET /merchants/me/today", "GET /merchants/me/calendar",
    "GET /merchants/me/bookings", "GET /merchants/me/available-slots",
    "GET /merchants/me/bookings/{booking_id}",
    "GET /merchants/me/bookings/{booking_id}/available-slots",
    "POST /merchants/me/bookings/{booking_id}/attendance",
    "POST /merchants/me/bookings/{booking_id}/attendance/undo",
    "POST /merchants/me/bookings/{booking_id}/finish",
    "POST /merchants/me/bookings/{booking_id}/money/{entry_id}/void",
    "POST /merchants/me/bookings/{booking_id}/cancel",
    "POST /merchants/me/bookings/{booking_id}/reschedule",
    "POST /merchants/me/bookings/{booking_id}/payment/received",
    "POST /merchants/me/bookings/{booking_id}/payment/not-received",
    "POST /merchants/me/bookings/{booking_id}/payment/balance",
    "POST /merchants/me/bookings/{booking_id}/refund-resolution",
    "POST /merchants/me/bookings/{booking_id}/manage-link",
    "POST /merchants/me/bookings/{booking_id}/manage-link/reset",
    "POST /merchants/me/bookings/{booking_id}/message-preview",
    "PATCH /merchants/me/bookings/{booking_id}/person",
    "GET /merchants/me/message-tasks", "POST /merchants/me/message-tasks/{task_id}/status",
    "GET /merchants/me/customers", "GET /merchants/me/clients/suggest",
    "GET /merchants/me/next-free", "GET /merchants/me/quick-services",
    "GET /merchants/me/quick-staff",
    "GET /merchants/me/quick-services/{service_id}/questions",
    "GET /merchants/me/quick-services/{service_id}/batches", "GET /merchants/me/quick-plan-offers",
    "GET /merchants/me/follow-up", "PATCH /merchants/me/next-visits/{visit_id}",
    "POST /merchants/me/trials/{booking_id}/close",
    "POST /merchants/me/plans/{plan_id}/message-preview",
    "GET /merchants/me/whatsapp",
    "GET /merchants/me/share", "GET /merchants/me/share/free-times",
    "GET /merchants/me/share/group", "GET /merchants/me/share/choices",
    "GET /merchants/me/classes/{schedule_id}/{day}",
    "POST /merchants/me/classes/{schedule_id}/{day}/marks",
    "POST /merchants/me/plans/{plan_id}/move-student",
    "GET /merchants/me/schedule-exceptions", "POST /merchants/me/schedule-exceptions/preview",
    "POST /merchants/me/schedule-exceptions/confirm",
    "GET /merchants/me/plans", "POST /merchants/me/plans", "GET /merchants/me/plans/{plan_id}",
    "POST /merchants/me/plans/{plan_id}/decision", "POST /merchants/me/plans/{plan_id}/sessions",
    "POST /merchants/me/plans/{plan_id}/money/{entry_id}/void",
    "POST /merchants/me/plans/{plan_id}/end", "POST /merchants/me/plans/{plan_id}/link",
}

PROTECTED_ROUTES = {
    "POST /merchants/me/whatsapp/connect", "DELETE /merchants/me/whatsapp",
    "POST /merchants/me/classes/workshops",
    "PUT /merchants/me/setup/mark", "POST /merchants/me/setup/test/{booking_id}/cancel",
    "POST /merchants/me/setup/services",
    "GET /merchants/me/clients/export.csv", "GET /merchants/me/clients/example.csv",
    "POST /merchants/me/clients/import/preview", "POST /merchants/me/clients/import",
    "DELETE /merchants/me/clients/{client_id}",
    "GET /merchants/me/money/day", "GET /merchants/me/money/month",
    "GET /merchants/me/money/month.csv",
    "GET /merchant/me", "PATCH /merchant/me", "GET /merchant/me/change-policy",
    "PUT /auth/pin", "POST /auth/sessions/sign-out-others",
    "GET /onboarding", "POST /onboarding/identity",
    "POST /onboarding/first-service", "POST /onboarding/finish",
    "POST /billing/subscribe", "POST /billing/confirm", "POST /billing/cancel",
    "GET /merchants/me/customers/export.csv",
    "POST /merchants/me/contact-check/email", "POST /merchants/me/contact-check/phone",
    "GET /merchants/me/media", "POST /merchants/me/media", "DELETE /merchants/me/media/{asset_id}",
    "PUT /merchants/me/services/{service_id}/photos/order",
    "GET /merchants/me/faqs", "PUT /merchants/me/faqs", "GET /merchants/me/plan-offers",
    "POST /merchants/me/plan-offers", "PUT /merchants/me/plan-offers/{offer_id}",
    "GET /services", "POST /services", "GET /services/{service_id}", "PATCH /services/{service_id}",
    "DELETE /services/{service_id}", "GET /services/{service_id}/custom-fields",
    "POST /services/{service_id}/custom-fields",
    "PATCH /services/{service_id}/custom-fields/{field_id}",
    "DELETE /services/{service_id}/custom-fields/{field_id}",
    "GET /operating-hours", "PUT /operating-hours", "GET /services/{service_id}/batch-schedules",
    "POST /services/{service_id}/batch-schedules",
    "PATCH /services/{service_id}/batch-schedules/{schedule_id}",
    "DELETE /services/{service_id}/batch-schedules/{schedule_id}", "GET /staff", "POST /staff",
    "PATCH /staff/{staff_id}", "DELETE /staff/{staff_id}",
    "GET /merchants/me/instagram", "DELETE /merchants/me/instagram",
    "POST /merchants/me/instagram/login", "POST /merchants/me/instagram/connect",
    "GET /merchants/me/instagram/media", "PUT /merchants/me/instagram/auto-dms/{auto_dm_id}",
    "PATCH /merchants/me/instagram/auto-dms/{auto_dm_id}",
    "DELETE /merchants/me/instagram/auto-dms/{auto_dm_id}",
}


def pin_required(message="Enter the owner PIN to continue"):
    return AppError("PIN_REQUIRED", message, 403)


def strong_pin(value):
    return len(value) == 4 and value.isascii() and value.isdecimal() and (
        len(set(value)) > 1 and value not in {"1234", "4321"}
    )


async def lock_pin_account(db, merchant, identifier, clock):
    if identifier is None:
        raise pin_required("Sign in again to use the owner PIN")
    expected_auth_version = merchant.auth_version
    account = await db.scalar(select(Merchant).where(
        Merchant.id == merchant.id, Merchant.is_active.is_(True),
    ).with_for_update().execution_options(populate_existing=True))
    if account is None or account.auth_version != expected_auth_version:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    session = await db.scalar(select(AuthSession).where(
        AuthSession.id == identifier, AuthSession.merchant_id == account.id,
        AuthSession.revoked_at.is_(None), AuthSession.refresh_expires_at > clock(),
    ).with_for_update().execution_options(populate_existing=True))
    if session is None:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue", 401)
    return account, session


async def require_settings_pin(db, merchant, identifier, clock):
    account, session = await lock_pin_account(db, merchant, identifier, clock)
    now = clock()
    if account.settings_pin_hash:
        if session.settings_unlocked_until is None or session.settings_unlocked_until <= now:
            raise pin_required()
        session.settings_unlocked_until = now + PIN_WINDOW
    await db.commit()


async def save_pin_attempt(db, account, session, now, accepted):
    if accepted:
        account.settings_pin_failures = 0
        account.settings_pin_locked_until = None
        session.settings_unlocked_until = now + PIN_WINDOW
    else:
        if account.settings_pin_locked_until and account.settings_pin_locked_until <= now:
            account.settings_pin_failures = 0
            account.settings_pin_locked_until = None
        account.settings_pin_failures += 1
        if account.settings_pin_failures >= 5:
            account.settings_pin_locked_until = now + PIN_WINDOW
            await clear_unlocks(db, account.id)
    await db.commit()


async def clear_unlocks(db, merchant_id):
    await db.execute(update(AuthSession).where(AuthSession.merchant_id == merchant_id)
                     .values(settings_unlocked_until=None))
