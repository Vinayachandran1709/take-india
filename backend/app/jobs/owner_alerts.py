"""Deliver due owner alerts from a scheduled process, or report counts only."""

import argparse
import asyncio
import json
import os
from datetime import timedelta


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-config", action="store_true")
    mode.add_argument("--deliver-due", action="store_true")
    return parser.parse_args(argv)


async def run_operator(settings, args):
    configured = bool(settings.database_url and settings.email_from and settings.resend_api_key)
    delivery = settings.owner_alert_delivery_enabled
    if args.check_config:
        return (0 if configured else 2), {
            "mode": "configuration", "ready": configured, "due_delivery": delivery,
        }
    if not settings.database_url or (args.deliver_due and (not configured or not delivery)):
        return 2, {"mode": "refused", "ready": False}

    from sqlalchemy import select, text, update

    from app.core.clock import utc_now
    from app.core.database import SessionLocal, engine
    from app.models import MessageLog
    from app.services.owner_alerts import can_claim, deliver_owner_alert, send_fallback

    if SessionLocal is None:
        return 2, {"mode": "refused", "ready": False}
    try:
        now = utc_now()
        async with SessionLocal() as db, db.begin():
            if not args.deliver_due:
                await db.execute(text("SET TRANSACTION READ ONLY"))
            if args.deliver_due:
                await db.execute(update(MessageLog).where(
                    MessageLog.kind.is_not(None), MessageLog.status == "queued",
                    MessageLog.attempts == 5, MessageLog.locked_until < now,
                ).values(status="failed", error_code="attempts_exhausted", payload=None,
                         locked_until=None, next_attempt_at=None))
            due = select(MessageLog.id).where(*can_claim(now)).order_by(
                MessageLog.created_at, MessageLog.id
            ).limit(100)
            failures = select(MessageLog.id).where(
                MessageLog.kind.is_not(None), MessageLog.status == "failed",
                MessageLog.email_sent_at.is_(None),
                MessageLog.created_at > now - timedelta(hours=24),
                MessageLog.error_code.is_distinct_from("resolved"),
            ).order_by(MessageLog.created_at).limit(100)
            if args.deliver_due:
                due = due.with_for_update(skip_locked=True)
                failures = failures.with_for_update(skip_locked=True)
            ids = list(await db.scalars(due))
            fallback = list(await db.scalars(failures))
            if args.deliver_due:
                await db.execute(update(MessageLog).where(
                    MessageLog.kind.is_not(None), MessageLog.payload.is_not(None),
                    MessageLog.created_at < now - timedelta(days=7),
                ).values(payload=None))
        if not args.deliver_due:
            return 0, {"mode": "dry_run", "due": len(ids), "email_due": len(fallback)}
        counts = {"sent": 0, "queued": 0, "failed": 0, "skipped": 0,
                  "email_sent": 0, "email_unconfirmed": 0}
        for identifier in ids:
            counts[await deliver_owner_alert(identifier)] += 1
        for identifier in fallback:
            key = "email_sent" if await send_fallback(identifier) else "email_unconfirmed"
            counts[key] += 1
        code = 1 if counts["failed"] or counts["email_unconfirmed"] else 0
        return code, {"mode": "delivery", **counts}
    finally:
        await engine.dispose()


async def main(argv=None):
    args = arguments(argv)
    os.environ["TAKE_INDIA_ENV_FILE"] = ""
    try:
        from app.core.config import get_settings

        code, report = await run_operator(get_settings(), args)
    except Exception:
        code, report = 2, {"mode": "refused", "ready": False}
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
