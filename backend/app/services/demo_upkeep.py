"""Create the demo stores and keep them fresh. Every write is limited to demo stores."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from secrets import token_urlsafe
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import delete, or_, select, update

from app.core.security import hash_password
from app.models import (
    BatchSchedule,
    Booking,
    ClassMark,
    ClientMessage,
    ClientPlan,
    ClientPlanService,
    Customer,
    Merchant,
    MerchantFaq,
    MerchantSlugAlias,
    MoneyEntry,
    NextVisit,
    OperatingHour,
    Person,
    PlanBatch,
    PlanDue,
    PlanLink,
    PlanOffer,
    PlanOfferService,
    PlanUse,
    Service,
    ServiceStaff,
    StaffMember,
)
from app.services.demo_catalogue import STORES
from app.services.store_slugs import lock_slug

NAMESPACE = UUID("5a0d7c1e-3c5b-5b0e-9a57-6d3f0c2b9e10")
KEEP_FOR = timedelta(hours=24)
FIRST_DAY, LAST_DAY = 7, 21


class NotADemoStore(Exception):
    """A business that is not a demo store already uses this name."""


def fixed_id(*parts):
    return uuid5(NAMESPACE, ":".join(str(part) for part in parts))


def clock_time(value):
    return time.fromisoformat(value)


def ends_at(start, minutes):
    return (datetime.combine(date.min, start) + timedelta(minutes=minutes)).time()


def next_weekday(first: date, weekday: int):
    return first + timedelta(days=(weekday - (first.weekday() + 1)) % 7)


def local_day(merchant, now):
    return now.astimezone(ZoneInfo(merchant.timezone)).date()


async def check_names(db):
    """Look at all nine names before the first write."""
    found = {}
    for entry in STORES:
        slug = entry["slug"]
        await lock_slug(db, slug)
        merchant = await db.scalar(select(Merchant).where(Merchant.slug == slug)
                                   .with_for_update())
        old_name = await db.scalar(select(MerchantSlugAlias.merchant_id).where(
            MerchantSlugAlias.slug == slug,
        ))
        if old_name is not None or (merchant is not None and not merchant.is_demo_store):
            raise NotADemoStore(slug)
        found[slug] = merchant
    return found


def options(slug, entry):
    if not entry.get("variants") and not entry.get("add_ons"):
        return None
    return {
        "allow_combination": False,
        "variants": [
            {"id": str(fixed_id(slug, entry["key"], "variant", key)), "label": label,
             "price": str(price), "minutes": minutes}
            for key, label, price, minutes in entry["variants"]
        ],
        "add_ons": [
            {"id": str(fixed_id(slug, entry["key"], "add-on", key)), "label": label,
             "price": str(price), "minutes": minutes, "exclusive_group": group}
            for key, label, price, minutes, group in entry["add_ons"]
        ],
    }


async def save_store(db, entry, merchant, now):
    slug = entry["slug"]
    if merchant is None:
        merchant = Merchant(
            id=fixed_id(slug), slug=slug, email=f"{slug}@demo.invalid", phone_number="",
            # Nobody knows this password, so nobody can sign in to a demo store.
            password_hash=hash_password(token_urlsafe(48)), is_demo_store=True,
        )
        db.add(merchant)
    for name, value in {
        "business_name": entry["name"], "owner_name": "typein demo",
        "business_type": entry["kind"], "business_vertical": entry["vertical"],
        "timezone": "Asia/Kolkata", "is_active": True, "onboarding_status": "complete",
        "trial_ends_at": None, "change_cutoff_hours": 2, "advance_rule": "REFUND_UNTIL",
        "advance_refund_hours": 0, "morning_message_hour": None, "monthly_report_email": False,
        "min_notice_minutes": 30, "slot_interval_minutes": 30, "booking_window_days": 60,
        "customer_cancellations_allowed": True, "show_staff_to_customers": True,
    }.items():
        setattr(merchant, name, value)
    await db.flush()
    mid = merchant.id
    for day in range(7):
        opened = day in entry["days"]
        await db.merge(OperatingHour(
            id=fixed_id(slug, "hours", day), merchant_id=mid, day_of_week=day,
            is_closed=not opened, open_time=clock_time(entry["opens"]) if opened else None,
            close_time=clock_time(entry["closes"]) if opened else None,
        ))
    staff = [fixed_id(slug, "staff", index) for index in range(len(entry["staff"]))]
    for identifier, name in zip(staff, entry["staff"], strict=True):
        await db.merge(StaffMember(id=identifier, merchant_id=mid, name=name, is_active=True))
    for order, (question, answer) in enumerate(entry["questions"]):
        await db.merge(MerchantFaq(
            id=fixed_id(slug, "question", order), merchant_id=mid, question=question,
            answer=answer, sort_order=order, is_active=True,
        ))
    await db.flush()
    services = {}
    for item in entry["services"]:
        identifier = services[item["key"]] = fixed_id(slug, "service", item["key"])
        await db.merge(Service(
            id=identifier, merchant_id=mid, title=item["title"], description=item["text"],
            category=item["category"], booking_mode=item["mode"], price=Decimal(item["price"]),
            advance_token_amount=Decimal(item["advance"]),
            payment_mode="FULL" if item["full"] else "ADVANCE" if item["advance"] else "NONE",
            duration_minutes=item["minutes"], max_capacity=item.get("seats"),
            demo_seats_per_session=item.get("trial_seats"),
            appointment_options=options(slug, item), before_visit_note=item["note"],
            allow_cancellations=True, cancel_cutoff_hours=0, reschedule_cutoff_hours=0,
            is_active=True,
        ))
    await db.flush()
    for item in entry["services"]:
        identifier = services[item["key"]]
        if item["mode"] == "APPOINTMENT":
            for member in staff:
                await db.merge(ServiceStaff(
                    service_id=identifier, staff_member_id=member, merchant_id=mid,
                ))
        for days, starts, teacher in item.get("classes", ()):
            start = clock_time(starts)
            for day in days:
                await db.merge(BatchSchedule(
                    id=fixed_id(slug, item["key"], day, starts), merchant_id=mid,
                    service_id=identifier, day_of_week=day, start_time=start,
                    end_time=ends_at(start, item["minutes"]), max_capacity=item["seats"],
                    staff_member_id=staff[teacher], is_active=True,
                ))
        if item.get("workshop"):
            day, starts, teacher, first = item["workshop"]
            if not await db.scalar(select(BatchSchedule.id).where(
                BatchSchedule.merchant_id == mid, BatchSchedule.service_id == identifier,
                BatchSchedule.is_active.is_(True),
            ).limit(1)):
                start = clock_time(starts)
                db.add(BatchSchedule(
                    merchant_id=mid, service_id=identifier, day_of_week=day,
                    one_off_date=next_weekday(local_day(merchant, now) + timedelta(days=first),
                                              day),
                    start_time=start, end_time=ends_at(start, item["minutes"]),
                    max_capacity=item["seats"], staff_member_id=staff[teacher], is_active=True,
                ))
    offers = []
    for order, plan in enumerate(entry["plans"]):
        offer = fixed_id(slug, "plan", plan["key"])
        offers.append(offer)
        await db.merge(PlanOffer(
            id=offer, merchant_id=mid, name=plan["name"], kind=plan["kind"],
            price=Decimal(plan["price"]), months=plan.get("months"),
            sessions=plan.get("sessions"), valid_days=plan.get("valid_days"),
            no_show_counts=False, show_on_store=True, is_active=True, sort_order=order,
        ))
        await db.flush()
        for key in plan["services"]:
            await db.merge(PlanOfferService(
                id=fixed_id(slug, "plan", plan["key"], key), merchant_id=mid,
                plan_offer_id=offer, service_id=services[key],
            ))
    # Something taken out of the list stays in the database but leaves the store.
    await db.execute(update(Service).where(
        Service.merchant_id == mid, Service.id.not_in(services.values()),
    ).values(is_active=False))
    await db.execute(update(PlanOffer).where(
        PlanOffer.merchant_id == mid, PlanOffer.id.not_in(offers),
    ).values(is_active=False))
    await db.flush()
    return merchant


async def create_demo_stores(db, now):
    """The caller commits. Running it again changes nothing that visitors see."""
    created = updated = 0
    for slug, merchant in (await check_names(db)).items():
        entry = next(item for item in STORES if item["slug"] == slug)
        created += merchant is None
        updated += merchant is not None
        await save_store(db, entry, merchant, now)
    return {"created": created, "updated": updated}


async def remove_old_visits(db, merchant_id, now):
    old = now - KEEP_FOR
    plans = select(ClientPlan.id).where(
        ClientPlan.merchant_id == merchant_id, ClientPlan.created_at < old,
    )
    old_plans = list(await db.scalars(plans))
    bookings = list(await db.scalars(select(Booking.id).where(
        Booking.merchant_id == merchant_id,
        or_(Booking.created_at < old, Booking.client_plan_id.in_(old_plans)),
    )))
    for model in (MoneyEntry, PlanUse):
        await db.execute(delete(model).where(model.merchant_id == merchant_id, or_(
            model.booking_id.in_(bookings), model.client_plan_id.in_(old_plans),
        )))
    await db.execute(delete(NextVisit).where(
        NextVisit.merchant_id == merchant_id, NextVisit.from_booking_id.in_(bookings),
    ))
    await db.execute(delete(ClientMessage).where(
        ClientMessage.merchant_id == merchant_id, ClientMessage.created_at < old,
    ))
    removed = (await db.execute(delete(Booking).where(
        Booking.merchant_id == merchant_id, Booking.id.in_(bookings),
    ))).rowcount
    for model in (PlanLink, PlanDue, ClientPlanService, PlanBatch, ClassMark):
        await db.execute(delete(model).where(
            model.merchant_id == merchant_id, model.client_plan_id.in_(old_plans),
        ))
    await db.execute(delete(ClientPlan).where(
        ClientPlan.merchant_id == merchant_id, ClientPlan.id.in_(old_plans),
    ))
    used = [
        select(model.person_id).where(
            model.merchant_id == merchant_id, model.person_id.is_not(None),
        ) for model in (Booking, ClientPlan, NextVisit)
    ]
    await db.execute(delete(Person).where(
        Person.merchant_id == merchant_id, Person.created_at < old,
        *(Person.id.not_in(query) for query in used),
    ))
    await db.execute(update(Customer).where(Customer.merchant_id == merchant_id).values(
        messages_stopped_at=None, offers_opt_in_at=None, offers_opt_out_at=None,
        total_bookings_count=0,
    ))
    return removed


async def move_workshops(db, merchant, now):
    today = local_day(merchant, now)
    first, last = today + timedelta(days=FIRST_DAY), today + timedelta(days=LAST_DAY)
    rows = list(await db.scalars(select(BatchSchedule).where(
        BatchSchedule.merchant_id == merchant.id, BatchSchedule.one_off_date.is_not(None),
    ).order_by(BatchSchedule.one_off_date.desc(), BatchSchedule.id).with_for_update()))
    moved = 0
    latest = {}
    for row in rows:
        latest.setdefault(row.service_id, row)
    for row in latest.values():
        if row.is_active and first <= row.one_off_date <= last:
            continue
        # A new date is a new class, so earlier demo bookings keep the date they show.
        db.add(BatchSchedule(
            id=uuid4(), merchant_id=merchant.id, service_id=row.service_id,
            day_of_week=row.day_of_week,
            one_off_date=next_weekday(last - timedelta(days=6), row.day_of_week),
            start_time=row.start_time, end_time=row.end_time, max_capacity=row.max_capacity,
            staff_member_id=row.staff_member_id, is_active=True,
        ))
        moved += 1
    for row in rows:
        if not first <= row.one_off_date <= last:
            row.is_active = False
    await db.flush()
    await db.execute(delete(BatchSchedule).where(
        BatchSchedule.merchant_id == merchant.id, BatchSchedule.one_off_date.is_not(None),
        BatchSchedule.is_active.is_(False),
        BatchSchedule.id.not_in(select(Booking.batch_schedule_id).where(
            Booking.merchant_id == merchant.id, Booking.batch_schedule_id.is_not(None),
        )),
    ))
    return moved


async def refresh_demo_stores(session_maker, now):
    """One short transaction for each store. The row lock proves that it is a demo store."""
    async with session_maker() as db:
        ids = list(await db.scalars(
            select(Merchant.id).where(Merchant.is_demo_store.is_(True)).order_by(Merchant.id)
        ))
    result = {"stores": len(ids), "removed": 0, "moved": 0}
    problem = None
    for merchant_id in ids:
        try:
            async with session_maker() as db, db.begin():
                merchant = await db.scalar(select(Merchant).where(
                    Merchant.id == merchant_id, Merchant.is_demo_store.is_(True),
                ).with_for_update())
                if merchant is None:
                    continue
                removed = await remove_old_visits(db, merchant.id, now)
                moved = await move_workshops(db, merchant, now)
            result["removed"] += removed
            result["moved"] += moved
        except Exception as error:
            # The other stores stay fresh. The job reports the first problem at the end.
            problem = problem or error
    if problem:
        raise problem
    return result
