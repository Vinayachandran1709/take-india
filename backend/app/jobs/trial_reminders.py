"""Environment-only reminder operator. Defaults to a read-only eligibility dry run."""

import argparse
import asyncio
import json
import os
import re
from html import escape


class OperatorRefusal(ValueError):
    pass


class TrialReminderJobFailed(Exception):
    """Carries no details: counts are in the job log."""


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "REMINDER_OPERATOR=REFUSED arguments\n")


def arguments(argv=None):
    parser = SafeParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--check-config", action="store_true")
    mode.add_argument("--deliver-due", action="store_true")
    mode.add_argument("--send-preview", action="store_true")
    parser.add_argument("--merchant-slug")
    parser.add_argument(
        "--preview-kind", choices=("three_days", "one_day", "ended"), default="three_days"
    )
    parser.add_argument("--preview-key", help="Reuse one non-secret key for the same preview")
    return parser.parse_args(argv)


async def ledger_health(db, now, slug):
    from sqlalchemy import text

    from app.services.trial_reminders import (
        FIRST_ATTEMPT,
        MAX_ATTEMPTS,
        RETRY_DELAY,
        RETRY_WINDOW,
    )

    row = (
        await db.execute(
            text(f"""
        SELECT count(*) FILTER (WHERE d.status = 'sent') AS sent,
               count(*) FILTER (WHERE d.status = 'failed') AS failed,
               count(*) FILTER (WHERE d.status != 'sent' AND
                   (d.attempt_count >= :attempts OR {FIRST_ATTEMPT} <= :stale)) AS blocked,
               count(*) FILTER (WHERE d.status != 'sent' AND
                   d.attempt_count < :attempts AND d.last_attempt_at > :recent) AS waiting
        FROM trial_reminder_deliveries d JOIN merchants m ON m.id = d.merchant_id
        WHERE (CAST(:slug AS text) IS NULL OR m.slug = :slug)
    """),
            {
                "slug": slug,
                "attempts": MAX_ATTEMPTS,
                "stale": now - RETRY_WINDOW,
                "recent": now - RETRY_DELAY,
            },
        )
    ).one()
    return {
        "ledger_sent": int(row.sent),
        "ledger_failed": int(row.failed),
        "manual_recovery_required": int(row.blocked),
        "retry_wait": int(row.waiting),
    }


async def run_operator(settings, args, db=None, *, send=None, now=None):
    from sqlalchemy import select, text

    from app.core.clock import utc_now
    from app.models import Merchant
    from app.services.email_service import get_last_response_details, send_email
    from app.services.trial_reminders import (
        candidate_query,
        notice,
        reminder_kind,
        run_trial_reminders,
    )

    slug = args.merchant_slug or settings.trial_reminder_merchant_slug
    staging = settings.environment == "staging"
    production = settings.environment == "production"
    recipient = settings.trial_reminder_test_recipient
    sender_ready = bool(settings.resend_api_key and settings.email_from)
    if args.check_config:
        ready = bool(
            (staging or production)
            and settings.database_url
            and sender_ready
            and (production or (slug and recipient))
        )
        return (0 if ready else 2), {
            "mode": "configuration",
            "ready": ready,
            "environment_supported": staging or production,
            "database_configured": bool(settings.database_url),
            "sender_configured": sender_ready,
            "scope_configured": bool(slug),
            "controlled_recipient_configured": bool(recipient),
            "due_delivery_enabled": settings.trial_reminder_delivery_enabled,
        }
    if not (staging or production) or db is None:
        raise OperatorRefusal("configuration")
    if slug and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise OperatorRefusal("scope")
    if args.send_preview or args.deliver_due:
        if not sender_ready:
            raise OperatorRefusal("sender")
        if staging and not (slug and recipient):
            raise OperatorRefusal("controlled_scope")
    if args.send_preview and (
        not staging
        or not re.fullmatch(
            r"[A-Za-z0-9_-]{8,64}",
            args.preview_key or "",
        )
    ):
        raise OperatorRefusal("preview_gate")
    if args.deliver_due and not settings.trial_reminder_delivery_enabled:
        raise OperatorRefusal("delivery_disabled")
    now = now or utc_now()

    # Eligibility and preview read only. No preview can touch the delivery ledger.
    if not args.deliver_due or staging:
        await db.execute(text("SET TRANSACTION READ ONLY"))
    if args.send_preview or (args.deliver_due and staging):
        merchant = await db.scalar(select(Merchant).where(Merchant.slug == slug))
        if merchant is None or merchant.email.strip().casefold() != recipient.strip().casefold():
            raise OperatorRefusal("owner_match")
        business_name = merchant.business_name
    if args.send_preview:
        subject, body = notice(args.preview_kind, business_name)
        body = (
            "PREVIEW ONLY: This does not report your trial dates or eligibility. "
            "Your subscription and reminder history are unchanged.\n\n" + body
        )
        await db.rollback()
        accepted = await (send or send_email)(
            recipient,
            "[PREVIEW ONLY] " + subject,
            f"<p>{escape(body)}</p>",
            body,
            idempotency_key=f"typein-trial-preview-{slug}-{args.preview_kind}-{args.preview_key}",
            max_attempts=1,
        )
        status, reference = get_last_response_details() if send is None else (None, None)
        return (0 if accepted else 1), {
            "mode": "preview",
            "accepted": accepted,
            "http_status": status,
            "provider_reference_present": bool(reference),
            "ledger_changed": False,
            "due_reminder": False,
        }
    if args.deliver_due:
        if staging:
            await db.rollback()
        stats = await run_trial_reminders(
            db,
            now,
            delivery_enabled=True,
            test_recipient=recipient,
            production=production,
            merchant_slug=slug,
            send=send or send_email,
        )
        await db.execute(text("SET TRANSACTION READ ONLY"))
        health = await ledger_health(db, now, slug)
        await db.rollback()
        failed = stats["failed"] or health["ledger_failed"] or health["manual_recovery_required"]
        return (1 if failed else 0), {"mode": "due_delivery", **stats, **health}
    dates = list(
        await db.scalars(
            candidate_query(now, slug).with_only_columns(
                Merchant.trial_ends_at,
            )
        )
    )
    health = await ledger_health(db, now, slug)
    await db.rollback()
    counts = {kind: 0 for kind in ("three_days", "one_day", "ended")}
    for trial_end in dates:
        kind = reminder_kind(trial_end, now)
        if kind:
            counts[kind] += 1
    failed = health["ledger_failed"] or health["manual_recovery_required"]
    return (1 if failed else 0), {
        "mode": "eligibility_dry_run",
        "eligible": sum(counts.values()),
        **counts,
        **health,
    }


async def main(argv=None):
    args = arguments(argv)
    # Empty explicitly means no dotenv files; applies before database/email imports.
    os.environ["TAKE_INDIA_ENV_FILE"] = ""
    from app.core import observability

    try:
        from app.core.config import get_settings

        get_settings.cache_clear()
        settings = get_settings()
        observability.initialize_error_reporting(settings)
        if args.check_config:
            code, report = await run_operator(settings, args)
        else:
            from app.core.database import SessionLocal, engine

            if SessionLocal is None:
                raise OperatorRefusal("database")
            try:
                async with SessionLocal() as db:
                    code, report = await run_operator(settings, args, db)
            finally:
                await engine.dispose()
        # An old reminder that can never be sent keeps the exit code, but is not a new error.
        if code and report.get("failed", 1):
            observability.report_job_error(TrialReminderJobFailed())
        print(json.dumps(report, sort_keys=True))
        return code
    except Exception as error:
        observability.report_job_error(error)
        # Never print validation inputs, provider bodies, SQL or connection errors.
        print("REMINDER_OPERATOR=REFUSED configuration_or_execution")
        return 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
