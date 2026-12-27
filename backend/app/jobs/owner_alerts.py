"""Deliver due owner alerts from a scheduled process, or report counts only."""

import argparse
import asyncio
import json
import os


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
            "whatsapp_configured": bool(
                settings.whatsapp_phone_number_id and settings.whatsapp_api_token
            ),
        }
    if not settings.database_url or (args.deliver_due and (not configured or not delivery)):
        return 2, {"mode": "refused", "ready": False}

    from sqlalchemy import select, text, update

    from app.core.clock import utc_now
    from app.core.database import SessionLocal, engine
    from app.models import MessageLog
    from app.services.money_reports import queue_monthly_reports
    from app.services.owner_alerts import (
        FALLBACK_AGE,
        can_claim,
        create_morning_alerts,
        create_payment_reminders,
        deliver_owner_alert,
        fallback_eligible,
        fallback_outcome,
    )

    if SessionLocal is None:
        return 2, {"mode": "refused", "ready": False}
    try:
        now = utc_now()
        if args.deliver_due:
            # Finish the queue sweep before taking merchant and booking locks.
            async with SessionLocal() as db, db.begin():
                await db.execute(update(MessageLog).where(
                    MessageLog.kind.is_not(None), MessageLog.status == "queued",
                    MessageLog.attempts == 5, MessageLog.locked_until < now,
                ).values(status="failed", error_code="attempts_exhausted",
                         locked_until=None, next_attempt_at=None))
                await db.execute(update(MessageLog).where(
                    MessageLog.kind.is_not(None), MessageLog.payload.is_not(None),
                    MessageLog.created_at <= now - FALLBACK_AGE,
                ).values(payload=None))
            async with SessionLocal() as db, db.begin():
                reminders = await create_payment_reminders(db, now)
            async with SessionLocal() as db, db.begin():
                morning = await create_morning_alerts(db, now)
            async with SessionLocal() as db, db.begin():
                reports = await queue_monthly_reports(db, now)
        async with SessionLocal() as db, db.begin():
            if not args.deliver_due:
                await db.execute(text("SET TRANSACTION READ ONLY"))
                reminders = await create_payment_reminders(db, now, dry_run=True)
                morning = await create_morning_alerts(db, now, dry_run=True)
                reports = await queue_monthly_reports(db, now, dry_run=True)
            due = select(MessageLog.id).where(*can_claim(now)).order_by(
                MessageLog.created_at, MessageLog.id
            ).limit(100)
            failures = select(MessageLog.id).where(
                *fallback_eligible(now),
            ).order_by(MessageLog.created_at).limit(100)
            if args.deliver_due:
                due = due.with_for_update(skip_locked=True)
                failures = failures.with_for_update(skip_locked=True)
            ids = list(await db.scalars(due))
            fallback = list(await db.scalars(failures))
        if not args.deliver_due:
            return 0, {
                "mode": "dry_run", "due": len(ids), "email_due": len(fallback),
                "reminders_created": reminders, "morning_candidates": morning,
                "report_candidates": reports,
            }
        counts = dict.fromkeys((
            "sent", "queued", "emailed", "resolved", "email_unconfirmed", "skipped",
            "reminders_created",
        ), 0)
        counts["reminders_created"] = reminders
        counts["morning_created"] = morning
        counts["reports_created"] = reports
        for identifier in ids:
            counts[await deliver_owner_alert(identifier)] += 1
        for identifier in fallback:
            counts[await fallback_outcome(identifier)] += 1
        code = int(counts["email_unconfirmed"] > 0)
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
