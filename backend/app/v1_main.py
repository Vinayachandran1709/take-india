"""V1 product ASGI app: merchant setup, storefront, and confirmed bookings."""

import asyncio
import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.dependencies import require_billing_access, send_customer_messages
from app.api.v1 import (
    agenda,
    auth,
    auth_sessions,
    billing,
    billing_webhooks,
    classes,
    clients,
    confirmed_bookings,
    contact_checks,
    faqs,
    follow_up,
    instagram,
    instagram_webhooks,
    manage,
    media,
    merchants,
    meta_webhooks,
    money_reports,
    onboarding,
    operations,
    plans,
    public_plans,
    quick_add,
    schedule_exceptions,
    schedules,
    services,
    settings_pin,
    setup,
    share,
    staff,
    storefront,
    today,
    whatsapp_connection,
    whatsapp_webhooks,
)
from app.core.config import get_settings
from app.core.database import engine
from app.core.exceptions import install_exception_handlers
from app.core.observability import PrivateErrorBoundary, initialize_error_reporting
from app.core.runtime_readiness import EXPECTED_SCHEMA_REVISION, require_production_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

settings = get_settings()
require_production_settings(settings)
initialize_error_reporting(settings)
app = FastAPI(title="typein V1 API", version="1.0.0")
app.add_middleware(PrivateErrorBoundary)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)
install_exception_handlers(app)
for router in (
    auth.router,
    auth_sessions.router,
    settings_pin.router,
    onboarding.router,
    agenda.router,
    share.router,
    follow_up.router,
    classes.router,
    today.router,
    operations.router,
    money_reports.router,
    plans.router,
    public_plans.router,
    quick_add.router,
    clients.router,
    clients.consent_router,
    setup.router,
    schedule_exceptions.router,
    merchants.router,
    services.router,
    staff.router,
    schedules.router,
    storefront.router,
    confirmed_bookings.router,
    contact_checks.router,
    faqs.router,
    instagram.router,
    instagram_webhooks.router,
    manage.router,
    media.router,
    media.public,
    billing.router,
    billing_webhooks.router,
    meta_webhooks.router,
    whatsapp_connection.router,
    whatsapp_webhooks.router,
):
    # These can create an automatic customer message.
    sends = [Depends(send_customer_messages)] if router in (
        operations.router, plans.router, public_plans.router, schedule_exceptions.router,
        confirmed_bookings.router, manage.router,
    ) else []
    if router in (
        agenda.router, classes.router, today.router, operations.router, quick_add.router,
        schedule_exceptions.router, plans.router, follow_up.router, share.router,
        services.router, staff.router, schedules.router, contact_checks.router,
        money_reports.router, clients.router, setup.router, instagram.router,
        whatsapp_connection.router,
    ):
        app.include_router(
            router, prefix="/api/v1", dependencies=[Depends(require_billing_access), *sends])
    else:
        app.include_router(router, prefix="/api/v1", dependencies=sends)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", **({"commit": settings.app_revision} if settings.app_revision else {})}


@app.get("/ready", tags=["system"])
async def ready() -> dict[str, str]:
    """Check database reachability without disclosing connection details."""
    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable")
    try:
        async with asyncio.timeout(3):
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
                result = await connection.execute(text(
                    "SELECT version_num FROM alembic_version ORDER BY version_num"))
                versions = result.scalars().all()
                if versions != [EXPECTED_SCHEMA_REVISION]:
                    raise RuntimeError("Schema revision mismatch")
                # Metadata only; no customer/merchant rows or connection details.
                present = (await connection.execute(text("""
                    SELECT to_regclass('public.auth_sessions'), to_regclass('public.message_log'),
                           to_regclass('public.whatsapp_webhook_events'),
                           to_regclass('public.meta_webhook_events')
                """))).one()
                if not all(present):
                    raise RuntimeError("Required schema objects missing")
    except Exception as exc:
        logging.getLogger(__name__).warning("Database readiness failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready", "schema": EXPECTED_SCHEMA_REVISION,
            **({"commit": settings.app_revision} if settings.app_revision else {})}
