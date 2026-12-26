"""WhatsApp template delivery with bounded retries and minimal persisted metadata."""

import asyncio
import logging
import uuid
from dataclasses import dataclass

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import Booking, Merchant, MessageLog
from app.services.email_service import send_email

logger = logging.getLogger(__name__)
# Meta documents these as throughput, rate or temporary platform failures.
_TRANSIENT_CODES = {"80007", "80008", "130429", "131000", "131016"}


@dataclass(frozen=True)
class SendResult:
    accepted: bool
    retryable: bool = False
    provider_message_id: str | None = None
    error_code: str | None = None


def classify_error(status_code: int, code: str | None) -> bool:
    return status_code in {408, 429} or status_code >= 500 or code in _TRANSIENT_CODES


async def _send_template(
    template_name: str, phone_number: str, *parameters: str, button_value: str | None = None
) -> SendResult:
    settings = get_settings()
    if not settings.whatsapp_phone_number_id or not settings.whatsapp_api_token:
        logger.info("WhatsApp delivery skipped: sender is not configured")
        return SendResult(False, error_code="unconfigured")
    payload = {
        "messaging_product": "whatsapp",
        "to": phone_number.lstrip("+"),
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "en"},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": value} for value in parameters],
                }
            ],
        },
    }
    if button_value is not None:
        payload["template"]["components"].append({
            "type": "button", "sub_type": "url", "index": "0",
            "parameters": [{"type": "text", "text": button_value}],
        })
    return await send_payload(settings, payload)


async def send_payload(settings, payload) -> SendResult:
    request_payload = dict(payload)
    # A registered sender can serve multiple messaging accounts with separate templates.
    account_id = getattr(settings, "whatsapp_business_account_id", None)
    if account_id:
        request_payload["messaging_account_id"] = account_id
    url = (
        f"https://graph.facebook.com/{settings.whatsapp_api_version}/"
        f"{settings.whatsapp_phone_number_id}/messages"
    )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {settings.whatsapp_api_token.get_secret_value()}"
                },
                json=request_payload,
            )
    except httpx.RequestError:
        logger.warning("WhatsApp request failed: transport error")
        return SendResult(False, retryable=True, error_code="transport")
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.is_success:
        messages = data.get("messages", []) if isinstance(data, dict) else []
        message_id = messages[0].get("id") if messages and isinstance(messages[0], dict) else None
        if not isinstance(message_id, str) or not message_id:
            return SendResult(False, error_code="missing_message_id")
        return SendResult(True, provider_message_id=message_id)
    error = data.get("error", {}) if isinstance(data, dict) else {}
    code = (
        str(error.get("code"))
        if isinstance(error, dict) and error.get("code") is not None
        else None
    )
    logger.warning("WhatsApp API rejected template status=%s code=%s", response.status_code, code)
    return SendResult(False, classify_error(response.status_code, code), error_code=code)


async def send_booking_confirmation(
    phone_number: str, service_title: str, business_name: str, datetime_str: str, manage_url: str
) -> SendResult:
    return await _send_template(
        get_settings().whatsapp_booking_confirmation_template,
        phone_number,
        service_title,
        business_name,
        datetime_str,
        manage_url,
    )


async def send_reschedule_confirmation(
    phone_number: str, service_title: str, business_name: str, datetime_str: str, manage_url: str
) -> SendResult:
    return await _send_template(
        get_settings().whatsapp_reschedule_confirmation_template,
        phone_number,
        service_title,
        business_name,
        datetime_str,
        manage_url,
    )


async def send_booking_cancelled(
    phone_number: str, service_title: str, business_name: str, datetime_str: str, booking_url: str
) -> SendResult:
    return await _send_template(
        get_settings().whatsapp_booking_cancelled_template,
        phone_number,
        service_title,
        business_name,
        datetime_str,
        booking_url,
    )


async def send_booking_cancelled_by_business(
    phone_number: str, business_name: str, service_title: str, datetime_str: str, booking_url: str
) -> SendResult:
    return await _send_template(
        get_settings().whatsapp_booking_cancelled_by_business_template,
        phone_number,
        business_name,
        service_title,
        datetime_str,
        booking_url,
    )


async def send_owner_new_booking(
    phone_number: str,
    customer_name: str,
    service_title: str,
    datetime_str: str,
    payment: str,
    dashboard_url: str,
) -> SendResult:
    return await _send_template(
        get_settings().whatsapp_owner_new_booking_template,
        phone_number,
        customer_name,
        service_title,
        datetime_str,
        payment,
        dashboard_url,
    )


async def send_owner_booking_changed(
    phone_number: str, customer_name: str, service_title: str, update: str, dashboard_url: str
) -> SendResult:
    return await _send_template(
        get_settings().whatsapp_owner_booking_changed_template,
        phone_number,
        customer_name,
        service_title,
        update,
        dashboard_url,
    )


async def dispatch_booking_message(
    merchant_id: uuid.UUID,
    booking_id: uuid.UUID,
    recipient: str,
    template_name: str,
    parameters: tuple[str, ...],
    *,
    owner_email: str | None = None,
    max_attempts: int = 3,
) -> None:
    """Run after booking commit. Delivery failures never change the booking."""
    if not 1 <= max_attempts <= 3:
        raise ValueError("WhatsApp delivery requires between one and three attempts")
    if SessionLocal is None:
        logger.warning("WhatsApp log skipped: database is not configured")
        return
    record_id = uuid.uuid4()
    try:
        async with SessionLocal() as db:
            # Booking mutations lock merchant before booking. Match that order before
            # the log INSERT acquires its booking/merchant foreign-key locks.
            await db.execute(
                select(Merchant.id).where(Merchant.id == merchant_id).with_for_update()
            )
            db.add(
                MessageLog(
                    id=record_id,
                    merchant_id=merchant_id,
                    booking_id=booking_id,
                    recipient=recipient,
                    template_name=template_name,
                    status="queued",
                    attempts=0,
                )
            )
            await db.commit()
        for attempt in range(1, max_attempts + 1):
            settings = get_settings()
            owner_templates = {
                settings.whatsapp_owner_new_booking_template,
                settings.whatsapp_owner_booking_changed_template,
            }
            if template_name not in owner_templates:
                # Recheck persisted permission before every queued customer attempt/retry.
                # In-flight requests cannot be recalled; never hold booking locks over HTTP.
                async with SessionLocal() as db:
                    permission = await db.scalar(
                        select(Booking.whatsapp_consent_at).where(
                            Booking.id == booking_id,
                            Booking.merchant_id == merchant_id,
                        )
                    )
                    if permission is None:
                        record = await db.get(MessageLog, record_id)
                        if record is not None:
                            record.status = "failed"
                            record.error_code = "consent_withdrawn"
                            await db.commit()
                        return
            result = await _send_template(template_name, recipient, *parameters)
            async with SessionLocal() as db:
                record = await db.get(MessageLog, record_id)
                if record is None:
                    return
                record.attempts = attempt
                record.status = "sent" if result.accepted else "failed"
                record.provider_message_id = result.provider_message_id
                record.error_code = result.error_code
                await db.commit()
            if result.accepted or not result.retryable:
                break
            if attempt < max_attempts:
                await asyncio.sleep(2 ** (attempt - 1))
        if owner_email and not result.accepted:
            await send_email(
                owner_email,
                "typein booking update",
                "<p>A booking update needs your attention. Open your typein dashboard.</p>",
                "A booking update needs your attention. Open your typein dashboard.",
                idempotency_key=f"owner-alert/{record_id}",
                max_attempts=3,
            )
    except Exception:
        # Logging must not include exception text: an HTTP library may include credentials.
        logger.error("WhatsApp background delivery failed")
