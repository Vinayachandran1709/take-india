"""The Instagram part of the 10-minute job."""

from functools import partial

from app.jobs.steps import Steps
from app.services import instagram_dms
from app.services.instagram_account import refresh_tokens


async def run(make_session, now):
    step, result = Steps("instagram"), {}
    await step("clean_up", lambda: instagram_dms.clean_up(make_session, now))
    if tokens := await step("refresh", lambda: refresh_tokens(make_session, now)):
        result["instagram_access"] = tokens
    checked = 0
    for identifier in await step("accounts", lambda: instagram_dms.accounts(make_session)) or []:
        await step("check", partial(instagram_dms.check_account, make_session, identifier, now))
        checked += 1
    due = await step("due", lambda: instagram_dms.due(make_session, now)) or []
    for identifier in due:
        await step("send", partial(instagram_dms.send_comment, identifier))
    return {**step.report, **result, "instagram_accounts": checked, "instagram_due": len(due)}
