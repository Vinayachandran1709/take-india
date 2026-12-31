"""The Instagram part of the 10-minute job. It never changes the result of the owner alerts."""

import time
from functools import partial

from app.services import instagram_dms
from app.services.instagram_account import refresh_tokens

# One slow account must not hold up the next run of the job.
LONGEST = 240


async def run(make_session, now):
    from app.core.observability import report_job_error

    result, started = {}, time.monotonic()

    async def step(name, work):
        if time.monotonic() - started > LONGEST:
            result["instagram_stopped"] = "time"
            return None
        try:
            return await work()
        except Exception as error:
            report_job_error(error)
            result["instagram_errors"] = result.get("instagram_errors", 0) + 1
            result["instagram_failed_step"] = name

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
    return {**result, "instagram_accounts": checked, "instagram_due": len(due)}
