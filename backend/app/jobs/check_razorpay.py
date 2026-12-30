"""Read-only check of the Razorpay setup. It changes nothing and never prints a value.

Run it where the settings are, for example in the Railway API service:
    python -m app.jobs.check_razorpay
"""

import asyncio

import httpx

from app.api.v1.billing_webhooks import EVENT_STATUS
from app.core.config import Settings
from app.services.billing_service import RAZORPAY_API, validate_plan

WEBHOOK_ADDRESS = "https://api.typein.co/api/v1/webhooks/razorpay"


def show(label, value):
    print(f"{label}: {'yes' if value else 'no'}")
    return bool(value)


async def main() -> int:
    try:
        settings = Settings(_env_file=None)
    except ValueError:
        # Settings validation errors can contain input values: never print them.
        show("Settings can be read", False)
        return 1
    live = settings.environment.lower() == "production"
    key = settings.razorpay_key_id or ""
    kind = "live" if live else "test"
    checks = [
        show(f"The {kind} key is set", key.startswith(f"rzp_{kind}_")),
        show("The key secret is set", settings.razorpay_key_secret),
        show("The webhook secret is set", settings.razorpay_webhook_secret),
        show("The plan is set", settings.razorpay_plan_id),
    ]
    plan = subscriptions = False
    if checks[0] and checks[1] and checks[3]:
        try:
            async with httpx.AsyncClient(
                auth=(key, settings.razorpay_key_secret.get_secret_value()),
                timeout=httpx.Timeout(10.0),
            ) as client:
                found = await client.get(f"{RAZORPAY_API}/plans/{settings.razorpay_plan_id}")
                plan = found.is_success and validate_plan(found.json(), settings)
                listed = await client.get(f"{RAZORPAY_API}/subscriptions", params={"count": 1})
                subscriptions = listed.is_success
        except (httpx.RequestError, ValueError):
            print("Razorpay did not answer. Try again later.")
    checks.append(show("The plan exists at Rs 1,999 a month", plan))
    checks.append(show("Subscriptions can be used", subscriptions))
    if live:
        print("Webhook address to compare in Razorpay: " + WEBHOOK_ADDRESS)
    print("Webhook events to compare in Razorpay:")
    for event in EVENT_STATUS:
        print("  " + event)
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
