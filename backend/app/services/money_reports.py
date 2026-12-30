from datetime import timedelta
from decimal import Decimal

from sqlalchemy import and_, func, or_, select, tuple_

from app.models import Booking, ClientPlan, MessageLog, MoneyEntry, NextVisit, PlanDue, StaffMember
from app.services.billing_service import billing_summary
from app.services.display import MONTHS, rupee_text
from app.services.owner_alerts import MONTHLY_REPORT, queue_owner_alert
from app.services.quick_add import business_date

REPORT_NOTICE = "This is a record of what you entered. It is not an accounting or tax report."
VISIBLE = ("CONFIRMED", "PAYMENT_UNDER_REVIEW", "COMPLETED", "NO_SHOW")
METRICS = {
    "received": "Received in total",
    "bookings_received": "From bookings",
    "plans_received": "From plans",
    "refunds": "Refunds",
    "fees_due": "Fees due now",
    "store_bookings": "Bookings from the store",
    "owner_bookings": "Bookings added by you",
    "returning_clients": "Clients who came back",
    "next_bookings": "Next visits booked",
    "no_shows": "Visits where nobody came",
}


def month_bounds(day):
    first = day.replace(day=1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, last


def ledger_filter(owner, first, last):
    return (
        MoneyEntry.merchant_id == owner,
        MoneyEntry.voided_at.is_(None),
        MoneyEntry.received_on >= first,
        MoneyEntry.received_on < last,
    )


async def day_money(db, owner, day):
    ledger = ledger_filter(owner, day, day + timedelta(days=1))
    totals = (
        await db.execute(
            select(MoneyEntry.method, func.sum(MoneyEntry.amount))
            .where(
                *ledger,
                MoneyEntry.amount > 0,
            )
            .group_by(MoneyEntry.method)
        )
    ).all()
    team = (
        await db.execute(
            select(StaffMember.id, StaffMember.name)
            .where(
                StaffMember.merchant_id == owner,
            )
            .order_by(StaffMember.name, StaffMember.id)
        )
    ).all()
    visit_counts = dict(
        (
            await db.execute(
                select(
                    Booking.staff_member_id,
                    func.count(Booking.id),
                )
                .where(
                    Booking.merchant_id == owner,
                    Booking.booking_date == day,
                    Booking.booking_status == "COMPLETED",
                )
                .group_by(Booking.staff_member_id)
            )
        ).all()
    )
    staff_income = dict(
        (
            await db.execute(
                select(
                    Booking.staff_member_id,
                    func.sum(MoneyEntry.amount),
                )
                .outerjoin(
                    Booking,
                    and_(
                        Booking.id == MoneyEntry.booking_id,
                        Booking.merchant_id == MoneyEntry.merchant_id,
                    ),
                )
                .where(*ledger, MoneyEntry.amount > 0)
                .group_by(Booking.staff_member_id)
            )
        ).all()
    )
    rows = [
        {
            "name": name,
            "visits": visit_counts.get(identifier, 0),
            "amount": str(staff_income.get(identifier, 0)),
        }
        for identifier, name in team
        if identifier in visit_counts or identifier in staff_income
    ]
    if not team or None in visit_counts or None in staff_income:
        rows.append(
            {
                "name": "Total" if not team else "No staff assigned",
                "visits": visit_counts.get(None, 0),
                "amount": str(staff_income.get(None, 0)),
            }
        )
    return {
        "date": day,
        "methods": {method: str(amount) for method, amount in totals},
        "people": rows,
        "notice": REPORT_NOTICE,
    }


async def month_money(db, owner, chosen, now, today):
    first, last = month_bounds(chosen)
    ledger = ledger_filter(owner, first, last)
    total = func.sum(MoneyEntry.amount)
    booking_income, plan_income, refunded = (
        await db.execute(
            select(
                func.coalesce(
                    total.filter(MoneyEntry.amount > 0, MoneyEntry.booking_id.is_not(None)), 0
                ),
                func.coalesce(
                    total.filter(MoneyEntry.amount > 0, MoneyEntry.client_plan_id.is_not(None)), 0
                ),
                -func.coalesce(func.sum(MoneyEntry.amount).filter(MoneyEntry.kind == "REFUND"), 0),
            ).where(*ledger)
        )
    ).one()
    earlier = Booking.__table__.alias("earlier")
    already_visited = (
        select(earlier.c.id)
        .where(
            earlier.c.merchant_id == owner,
            earlier.c.customer_id == Booking.customer_id,
            earlier.c.booking_status == "COMPLETED",
            tuple_(earlier.c.booking_date, earlier.c.start_time)
            < tuple_(Booking.booking_date, Booking.start_time),
        )
        .correlate(Booking)
        .exists()
    )
    from_store, owner_booked, returning, missed, booking_count = (
        await db.execute(
            select(
                func.count().filter(Booking.source == "STORE", Booking.booking_status.in_(VISIBLE)),
                func.count().filter(Booking.source == "OWNER", Booking.booking_status.in_(VISIBLE)),
                func.count(func.distinct(Booking.customer_id)).filter(
                    Booking.booking_status == "COMPLETED",
                    already_visited,
                ),
                func.count().filter(Booking.booking_status == "NO_SHOW"),
                func.count(),
            ).where(
                Booking.merchant_id == owner,
                Booking.booking_date >= first,
                Booking.booking_date < last,
            )
        )
    ).one()
    next_bookings, has_plan = (
        await db.execute(
            select(
                select(func.count(NextVisit.id))
                .join(
                    Booking,
                    and_(
                        Booking.id == NextVisit.booked_booking_id,
                        Booking.merchant_id == NextVisit.merchant_id,
                    ),
                )
                .where(
                    NextVisit.merchant_id == owner,
                    NextVisit.status == "BOOKED",
                    Booking.booking_date >= first,
                    Booking.booking_date < last,
                )
                .scalar_subquery(),
                select(ClientPlan.id)
                .where(
                    ClientPlan.merchant_id == owner,
                    ClientPlan.starts_on < last,
                    or_(ClientPlan.ended_at.is_(None), func.date(ClientPlan.ended_at) >= first),
                )
                .exists(),
            )
        )
    ).one()
    # Current fees of active monthly plans and any still-open payment claims. Count each plan once.
    due_now = Decimal("0")
    if first <= today < last:
        latest = (
            select(PlanDue.amount)
            .where(
                PlanDue.merchant_id == owner,
                PlanDue.client_plan_id == ClientPlan.id,
                or_(
                    PlanDue.status == "CLAIMED",
                    and_(PlanDue.status == "AWAITING", PlanDue.expires_at > now),
                ),
            )
            .order_by(PlanDue.created_at.desc(), PlanDue.id)
            .limit(1)
            .correlate(ClientPlan)
            .scalar_subquery()
        )
        overdue = and_(
            ClientPlan.status == "ACTIVE",
            ClientPlan.kind == "MONTHLY",
            or_(ClientPlan.paid_till.is_(None), ClientPlan.paid_till < today),
        )
        due_now = await db.scalar(
            select(
                func.coalesce(
                    func.sum(
                        func.coalesce(latest, ClientPlan.price),
                    ),
                    0,
                )
            ).where(
                ClientPlan.merchant_id == owner,
                ClientPlan.status.in_(("ACTIVE", "REQUESTED")),
                or_(overdue, latest.is_not(None)),
            )
        )
    return {
        "received": str(booking_income + plan_income),
        "bookings_received": str(booking_income),
        "plans_received": str(plan_income),
        "refunds": str(refunded),
        "fees_due": str(due_now),
        "store_bookings": from_store,
        "owner_bookings": owner_booked,
        "returning_clients": returning,
        "next_bookings": next_bookings,
        "no_shows": missed,
        "has_activity": bool(booking_count or has_plan),
    }


async def queue_monthly_reports(db, now, *, dry_run=False):
    from app.models import Merchant

    owner_rows = await db.scalars(
        select(Merchant)
        .where(
            Merchant.is_active.is_(True),
            Merchant.onboarding_status == "complete",
            Merchant.monthly_report_email.is_(True),
            Merchant.is_demo_store.is_(False),
        )
        .order_by(Merchant.id)
    )
    count = 0
    for merchant in owner_rows:
        today = business_date(merchant, now)
        if today.day != 1 or billing_summary(merchant, now)["locked"]:
            continue
        previous = today - timedelta(days=1)
        key = f"money-month:{merchant.id}:{previous:%Y-%m}"
        if await db.scalar(
            select(MessageLog.id).where(
                MessageLog.merchant_id == merchant.id,
                MessageLog.dedupe_key == key,
            )
        ):
            continue
        report = await month_money(db, merchant.id, previous, now, today)
        if not report["has_activity"]:
            continue
        if dry_run:
            count += 1
            continue
        lines = [
            f"{label}: {rupee_text(value) if isinstance(value, str) else value}."
            for name, label in METRICS.items()
            if name != "fees_due"
            for value in (report[name],)
        ]
        intro = f"Your Typein report for {MONTHS[previous.month - 1]} {previous.year}."
        item = await queue_owner_alert(
            db,
            merchant,
            MONTHLY_REPORT,
            key,
            now,
            f"/dashboard/money?month={previous:%Y-%m}",
            "report",
            email_prefix=" ".join((intro, *lines, REPORT_NOTICE)),
        )
        count += int(item is not None)
    return count
