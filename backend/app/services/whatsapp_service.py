"""WhatsApp template delivery with bounded retries and minimal persisted metadata."""

import logging
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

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
