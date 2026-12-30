"""Keep one business open by hand until a date. It only checks unless you add --apply.

It never talks to Razorpay and never changes the subscription.
"""

import argparse
import asyncio
import json
import os
from datetime import date


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--business", required=True, help="booking link name")
    parser.add_argument("--until", required=True, type=date.fromisoformat, help="last open day")
    parser.add_argument("--reason", required=True)
    parser.add_argument("--by", required=True, help="who approved this")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    args.reason, args.by = " ".join(args.reason.split()), " ".join(args.by.split())
    if not 3 <= len(args.reason) <= 300 or not 2 <= len(args.by) <= 120:
        parser.error("Give a short reason and a name")
    return args


async def grant_access(db, slug, until, reason, by, now):
    """Return what changes, or a refusal. The caller saves or rolls back."""
    from sqlalchemy import select

    from app.models import ManualAccessRecord, Merchant
    from app.services.billing_service import billing_summary
    from app.services.quick_add import business_date

    merchant = await db.scalar(select(Merchant).where(Merchant.slug == slug).with_for_update())
    if merchant is None:
        return {"refused": "no business has this link name"}
    if merchant.is_demo_store:
        return {"refused": "a demo store never needs access by hand"}
    today = business_date(merchant, now)
    if until < today:
        return {"refused": "the end date has passed"}
    if (until - today).days > 366:
        return {"refused": "the end date is more than one year away"}
    before = merchant.manual_access_until
    report = {
        "business": slug,
        "locked_now": billing_summary(merchant, now)["locked"],
        "date_before": before.isoformat() if before else None,
        "open_until": until.isoformat(),
    }
    latest = await db.scalar(
        select(ManualAccessRecord)
        .where(ManualAccessRecord.merchant_id == merchant.id)
        .order_by(ManualAccessRecord.created_at.desc(), ManualAccessRecord.id)
        .limit(1)
    )
    same = (until, reason, by)
    if before != until or latest is None or (
        latest.until_date, latest.reason, latest.granted_by
    ) != same:
        merchant.manual_access_until = until
        db.add(ManualAccessRecord(
            merchant_id=merchant.id, until_date=until, reason=reason, granted_by=by,
            created_at=now,
        ))
        await db.flush()
    return report


async def main(argv=None):
    args = arguments(argv)
    os.environ["TAKE_INDIA_ENV_FILE"] = ""
    from app.core import observability

    try:
        from app.core.clock import utc_now
        from app.core.config import get_settings
        from app.core.database import SessionLocal, engine

        observability.initialize_error_reporting(get_settings())
        if SessionLocal is None:
            print("MANUAL_ACCESS=REFUSED configuration")
            return 2
        try:
            async with SessionLocal() as db:
                report = await grant_access(
                    db, args.business, args.until, args.reason, args.by, utc_now(),
                )
                if args.apply and "refused" not in report:
                    await db.commit()
                else:
                    await db.rollback()
        finally:
            await engine.dispose()
    except Exception as error:
        observability.report_job_error(error)
        print("MANUAL_ACCESS=REFUSED configuration_or_execution")
        return 2
    if "refused" in report:
        print("MANUAL_ACCESS=REFUSED " + report["refused"])
        return 2
    print(json.dumps({"mode": "saved" if args.apply else "check_only", **report}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
