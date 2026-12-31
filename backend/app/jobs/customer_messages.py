"""The customer message part of the 10-minute job."""

from functools import partial

from app.jobs.steps import Steps
from app.services import customer_sends, whatsapp_account


async def run(make_session, now):
    step = Steps("customer_messages")
    await step("clean_up", lambda: customer_sends.clean_up(make_session, now))
    waiting = await step(
        "connections", lambda: whatsapp_account.waiting_connections(make_session, now)) or []
    for identifier in waiting:
        await step("connect", partial(whatsapp_account.advance, identifier))
    due = await step("due", lambda: customer_sends.due(make_session, now)) or []
    for identifier in due:
        await step("send", partial(customer_sends.send_customer_message, identifier))
    return {**step.report, "customer_messages_due": len(due),
            "whatsapp_connections_checked": len(waiting)}
