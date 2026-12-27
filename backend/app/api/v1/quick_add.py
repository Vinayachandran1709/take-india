"""Tenant-only lookups used by the Quick add sheet."""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.plans import offer_details
from app.core.exceptions import AppError
from app.models import (
    BatchSchedule,
    Booking,
    ClientPlan,
    ClientPlanService,
    Customer,
    Person,
    Service,
    StaffMember,
)
from app.models.entities import ServiceCustomField
from app.schemas.api import BatchScheduleOut, CustomFieldOut
from app.schemas.appointments import AppointmentSelection
from app.services.appointments import resolve_appointment
from app.services.availability_service import appointment_availability, get_availability
from app.services.consents import message_consent
from app.services.payment_policy import effective_payment_mode
from app.services.quick_add import business_date
from app.services.schedule_exceptions import exceptions_for

router = APIRouter(prefix="/merchants/me", tags=["owner quick add"])


@router.get("/clients/suggest")
async def suggest_clients(
    merchant: CurrentMerchant, db: DatabaseSession, response: Response,
    q: Annotated[str, Query(max_length=160)],
):
    response.headers["Cache-Control"] = "no-store"
    query = q.strip()
    if len(query) < 3:
        return []
    people = select(Person.customer_id).where(
        Person.merchant_id == merchant.id, Person.is_active.is_(True),
        Person.name.icontains(query, autoescape=True),
    )
    rows = list(await db.scalars(select(Customer).where(
        Customer.merchant_id == merchant.id,
        or_(
            Customer.full_name.icontains(query, autoescape=True),
            Customer.phone_number.contains(query, autoescape=True),
            Customer.id.in_(people),
        ),
    ).order_by(Customer.full_name, Customer.id).limit(5)))
    if not rows:
        return []
    ids = [row.id for row in rows]
    household = list(await db.scalars(select(Person).where(
        Person.merchant_id == merchant.id, Person.is_active.is_(True), Person.customer_id.in_(ids),
    ).order_by(Person.name, Person.id)))
    visits = list(await db.scalars(select(Booking).where(
        Booking.merchant_id == merchant.id, Booking.customer_id.in_(ids),
        Booking.booking_status.in_(("CONFIRMED", "COMPLETED", "NO_SHOW")),
    ).distinct(Booking.customer_id).order_by(
        Booking.customer_id, Booking.booking_date.desc(), Booking.start_time.desc(),
    )))
    plans = list(await db.scalars(select(ClientPlan).where(
        ClientPlan.merchant_id == merchant.id, ClientPlan.customer_id.in_(ids),
        ClientPlan.status == "ACTIVE",
    ).order_by(ClientPlan.created_at.desc())))
    covered_rows = (await db.execute(select(
        ClientPlanService.client_plan_id, ClientPlanService.service_id,
    ).where(
        ClientPlanService.merchant_id == merchant.id,
        ClientPlanService.client_plan_id.in_([plan.id for plan in plans]),
    ))).all() if plans else []
    covered = {}
    for plan_id, service_id in covered_rows:
        covered.setdefault(plan_id, []).append(service_id)
    return [{
        "id": row.id, "name": row.full_name, "last_four": row.phone_number[-4:],
        "messages_ok": message_consent(row),
        "people": [{"id": person.id, "name": person.name}
                   for person in household if person.customer_id == row.id],
        "last_visit": visit.booking_date if (visit := next(
            (visit for visit in visits if visit.customer_id == row.id), None,
        )) else None,
        "last_service_id": visit.service_id if visit else None,
        "last_service": visit.service_title if visit else None,
        "plans": [{"id": plan.id, "person_id": plan.person_id, "name": plan.name,
                   "service_ids": covered.get(plan.id, [])}
                  for plan in plans if plan.customer_id == row.id],
    } for row in rows]


@router.get("/next-free")
async def next_free(
    merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock, response: Response,
    service_id: UUID, day: date | None = None, variant_id: UUID | None = None,
    additional_service_ids: Annotated[list[UUID] | None, Query(max_length=3)] = None,
    add_on_ids: Annotated[list[UUID] | None, Query(max_length=3)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    service = await db.scalar(select(Service).where(
        Service.id == service_id, Service.merchant_id == merchant.id, Service.is_active.is_(True),
    ))
    if service is None:
        raise AppError("NOT_FOUND", "Service not found", 404)
    now = clock()
    today = business_date(merchant, now)
    if day and day < today:
        raise AppError("INVALID_DATE", "Choose today or a later date", 400)
    quote = None
    if service.booking_mode == "APPOINTMENT" and (
        variant_id or additional_service_ids or add_on_ids
    ):
        quote = await resolve_appointment(db, merchant.id, service, AppointmentSelection(
            variant_id=variant_id, additional_service_ids=additional_service_ids or [],
            add_on_ids=add_on_ids or [],
        ))
    slots = []
    for offset in range(1 if day else 14):
        chosen = day or today + timedelta(days=offset)
        if quote:
            available = await appointment_availability(
                db, merchant, service, chosen, now, customer=False,
                duration_minutes=quote.total.duration_minutes,
                permitted_staff=quote.permitted_staff,
            )
        else:
            available, _ = await get_availability(
                db, merchant, service, chosen, clock, customer=False,
            )
        slots.extend({**slot, "day": chosen} for slot in available if slot["available"] or (
            day is not None and slot.get("remaining_capacity") == 0
        ))
        if day is None and len(slots) >= 6:
            break
    closed = day is not None and any(
        item.kind == "BLOCK_DAY" for item in await exceptions_for(db, merchant.id, day)
    )
    return {"slots": slots if day else slots[:6], "closed": closed,
            "appointment_total": quote.total if quote else None}


@router.get("/quick-services")
async def quick_services(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    used = select(Booking.service_id, func.count().label("usage_count")).where(
        Booking.merchant_id == merchant.id,
        Booking.booking_status.in_(("CONFIRMED", "COMPLETED", "NO_SHOW")),
    ).group_by(Booking.service_id).subquery()
    rows = await db.scalars(select(Service).outerjoin(used, Service.id == used.c.service_id).where(
        Service.merchant_id == merchant.id, Service.is_active.is_(True),
    ).order_by(func.coalesce(used.c.usage_count, 0).desc(), Service.created_at, Service.id))
    return [{
        "id": row.id, "title": row.title, "booking_mode": row.booking_mode,
        "price": row.price, "duration_minutes": row.duration_minutes, "is_active": True,
        "appointment_options": row.appointment_options, "payment_mode": effective_payment_mode(row),
        "demo_seats_per_session": row.demo_seats_per_session,
    } for row in rows]


@router.get("/quick-staff")
async def quick_staff(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    rows = (await db.execute(select(StaffMember.id, StaffMember.name).where(
        StaffMember.merchant_id == merchant.id, StaffMember.is_active.is_(True),
    ).order_by(StaffMember.name, StaffMember.id))).all()
    return [{"id": identifier, "name": name, "is_active": True} for identifier, name in rows]


async def require_quick_service(db, merchant, service_id):
    if await db.scalar(select(Service.id).where(
        Service.id == service_id, Service.merchant_id == merchant.id, Service.is_active.is_(True),
    )) is None:
        raise AppError("NOT_FOUND", "Service not found", 404)


@router.get("/quick-services/{service_id}/questions", response_model=list[CustomFieldOut])
async def quick_questions(
    service_id: UUID, merchant: CurrentMerchant, db: DatabaseSession, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    await require_quick_service(db, merchant, service_id)
    return list(await db.scalars(select(ServiceCustomField).where(
        ServiceCustomField.merchant_id == merchant.id, ServiceCustomField.service_id == service_id,
    ).order_by(ServiceCustomField.display_order, ServiceCustomField.id)))


@router.get("/quick-services/{service_id}/batches", response_model=list[BatchScheduleOut])
async def quick_batches(
    service_id: UUID, merchant: CurrentMerchant, db: DatabaseSession, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    await require_quick_service(db, merchant, service_id)
    return list(await db.scalars(select(BatchSchedule).where(
        BatchSchedule.merchant_id == merchant.id, BatchSchedule.service_id == service_id,
        BatchSchedule.is_active.is_(True),
    ).order_by(BatchSchedule.day_of_week, BatchSchedule.start_time, BatchSchedule.id)))


@router.get("/quick-plan-offers")
async def quick_plan_offers(merchant: CurrentMerchant, db: DatabaseSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    rows = await offer_details(db, merchant.id)
    return [{key: row[key] for key in ("id", "name", "kind", "price", "is_active", "services")}
            for row in rows if row["is_active"]]
