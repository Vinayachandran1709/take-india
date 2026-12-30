import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, or_, select

from app.api.dependencies import CurrentClock, DatabaseSession
from app.core.exceptions import AppError
from app.models import (
    BatchSchedule,
    Merchant,
    MerchantFaq,
    MerchantSlugAlias,
    OperatingHour,
    Service,
    ServiceCustomField,
)
from app.schemas.api import (
    AvailabilityResponse,
    CustomFieldOut,
    OperatingHourIn,
    PhotoOut,
    PublicMerchantOut,
    PublicServiceOut,
    StorefrontResponse,
)
from app.schemas.appointments import AppointmentSelection
from app.schemas.faqs import PublicFaq
from app.services.appointments import resolve_appointment
from app.services.availability_service import (
    appointment_availability,
    batch_availability,
    custom_order_availability,
    day_availability,
    get_availability,
)
from app.services.billing_service import billing_summary
from app.services.booking_rules import booking_rules, booking_window_end
from app.services.custom_fields import generic_note
from app.services.media import service_photos
from app.services.payment_policy import effective_advance_rule, effective_payment_mode
from app.services.quick_add import business_date

router = APIRouter(prefix="/storefront", tags=["storefront"])


@router.get("")
async def public_page_index(
    db: DatabaseSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=500),
):
    # Public page identities only: never emails, owner IDs, tokens or customers.
    slugs = await db.scalars(
        select(Merchant.slug)
        .where(
            Merchant.is_active.is_(True),
            Merchant.onboarding_status == "complete",
            Merchant.is_demo_store.is_(False),
        )
        .order_by(Merchant.slug)
        .offset(offset)
        .limit(limit)
    )
    return {"slugs": list(slugs)}


async def public_merchant(slug: str, db: DatabaseSession) -> Merchant:
    merchant = await db.scalar(
        select(Merchant).where(
            or_(Merchant.slug == slug, Merchant.id == select(MerchantSlugAlias.merchant_id)
                .where(MerchantSlugAlias.slug == slug).scalar_subquery()),
            Merchant.is_active.is_(True),
            Merchant.onboarding_status == "complete",
        )
    )
    if merchant is None:
        raise AppError("NOT_FOUND", "Storefront not found", 404)
    return merchant


async def public_service(merchant: Merchant, service_id: uuid.UUID, db: DatabaseSession) -> Service:
    service = await db.scalar(
        select(Service).where(
            Service.id == service_id,
            Service.merchant_id == merchant.id,
            Service.is_active.is_(True),
        )
    )
    if service is None:
        raise AppError("NOT_FOUND", "Service not found", 404)
    return service


@router.get("/{slug}", response_model=StorefrontResponse)
async def get_storefront(slug: str, db: DatabaseSession, clock: CurrentClock) -> StorefrontResponse:
    merchant = await public_merchant(slug, db)
    past_class = select(BatchSchedule.id).where(
        BatchSchedule.merchant_id == merchant.id, BatchSchedule.service_id == Service.id,
        BatchSchedule.one_off_date.is_not(None),
    ).correlate(Service).exists()
    next_class = select(BatchSchedule.id).where(
        BatchSchedule.merchant_id == merchant.id, BatchSchedule.service_id == Service.id,
        BatchSchedule.is_active.is_(True),
        or_(BatchSchedule.one_off_date.is_(None),
            BatchSchedule.one_off_date >= business_date(merchant, clock())),
    ).correlate(Service).exists()
    services = list(
        await db.scalars(
            select(Service)
            .where(Service.merchant_id == merchant.id, Service.is_active.is_(True),
                   or_(~past_class, next_class))
            .order_by(Service.category, Service.title, Service.id)
        )
    )
    fields = (
        list(
            await db.scalars(
                select(ServiceCustomField)
                .where(
                    ServiceCustomField.merchant_id == merchant.id,
                    ServiceCustomField.service_id.in_([service.id for service in services]),
                )
                .order_by(ServiceCustomField.display_order, ServiceCustomField.id)
            )
        )
        if services
        else []
    )
    by_service = {service.id: [] for service in services}
    for field in fields:
        by_service[field.service_id].append(
            CustomFieldOut.model_validate(field).model_copy(
                update={"is_required": False} if generic_note(field) else {},
            )
        )
    photos = await service_photos(db, merchant.id, [service.id for service in services])
    workshop_rows = (await db.execute(select(
        BatchSchedule.service_id, func.min(BatchSchedule.one_off_date),
    ).where(BatchSchedule.merchant_id == merchant.id,
            BatchSchedule.service_id.in_([item.id for item in services]),
            BatchSchedule.is_active.is_(True),
            BatchSchedule.one_off_date >= business_date(merchant, clock()),
    ).group_by(BatchSchedule.service_id))).all() if services else []
    workshops = dict(workshop_rows)
    public_services = [
        PublicServiceOut(
            workshop_date=workshops.get(service.id),
            is_free_demo=getattr(service, "is_free_demo", False),
            photos=[PhotoOut.model_validate(photo) for photo in photos.get(service.id, [])],
            appointment_options=getattr(service, "appointment_options", None),
            demo_seats_per_session=getattr(service, "demo_seats_per_session", None),
            id=service.id,
            title=service.title,
            description=service.description,
            category=service.category,
            booking_mode=service.booking_mode,
            price=service.price,
            payment_mode=effective_payment_mode(service),
            advance_token_amount=service.advance_token_amount,
            duration_minutes=service.duration_minutes,
            max_capacity=service.max_capacity,
            prep_lead_time_hours=service.prep_lead_time_hours,
            reschedule_cutoff_hours=service.reschedule_cutoff_hours,
            allow_cancellations=service.allow_cancellations,
            cancel_cutoff_hours=service.cancel_cutoff_hours,
            custom_fields=by_service[service.id],
        )
        for service in services
    ]
    rule, refund_hours = effective_advance_rule(merchant)
    times = booking_rules(merchant)
    merchant_view = PublicMerchantOut.model_validate(merchant, from_attributes=True).model_copy(
        update={
            "accepting_bookings": not billing_summary(merchant, clock())["locked"],
            "today": business_date(merchant, clock()),
            "advance_rule": rule,
            "advance_refund_hours": refund_hours,
            "min_notice_minutes": times.min_notice_minutes,
            "booking_window_days": times.booking_window_days,
            "booking_window_end": booking_window_end(merchant, clock()),
        },
    )
    return StorefrontResponse(
        merchant=merchant_view,
        faqs=[PublicFaq.model_validate(item) for item in await db.scalars(
            select(MerchantFaq)
            .where(MerchantFaq.merchant_id == merchant.id, MerchantFaq.is_active.is_(True))
            .order_by(MerchantFaq.sort_order, MerchantFaq.id)
        )],
        categories=sorted({service.category for service in services}),
        services=public_services,
        hours=[
            OperatingHourIn.model_validate(item)
            for item in await db.scalars(
                select(OperatingHour)
                .where(OperatingHour.merchant_id == merchant.id)
                .order_by(OperatingHour.day_of_week)
            )
        ],
    )


@router.get("/{slug}/opening-times")
async def opening_times(
    slug: str, db: DatabaseSession, clock: CurrentClock, response: Response,
    date_for_classes: Annotated[date | None, Query(alias="date")] = None,
):
    response.headers["Cache-Control"] = "no-store"
    merchant = await public_merchant(slug, db)
    now = clock()
    if billing_summary(merchant, now)["locked"]:
        return {}
    today = business_date(merchant, now)
    last = min(today + timedelta(days=6), booking_window_end(merchant, now))
    possible = list(await db.scalars(select(Service).where(
        Service.merchant_id == merchant.id, Service.is_active.is_(True),
        *((Service.booking_mode == "BATCH",) if date_for_classes else ()),
    ).order_by(Service.id)))
    if not possible:
        return {}
    days = [date_for_classes] if date_for_classes else [
        today + timedelta(days=offset) for offset in range((last-today).days + 1)
    ]
    result = {}
    for day in days:
        if not today <= day <= last or not possible:
            continue
        prepared = await day_availability(db, merchant, day, now, [row.id for row in possible])
        if any(item.kind == "BLOCK_DAY" for item in prepared.exceptions):
            continue
        pending = []
        for service in possible:
            if service.booking_mode == "BATCH":
                slots = await batch_availability(db, merchant, service, day, now, prepared=prepared)
                if merchant.show_staff_to_customers is False:
                    for slot in slots:
                        slot["teacher_name"] = None
            elif service.booking_mode == "APPOINTMENT":
                slots = await appointment_availability(
                    db, merchant, service, day, now, customer=True, prepared=prepared,
                )
            else:
                slots, _ = await custom_order_availability(
                    db, merchant, service, day, now, prepared=prepared,
                )
            if date_for_classes:
                result[str(service.id)] = slots
                continue
            first = next((item for item in slots if item["available"] and (
                not service.is_free_demo or not service.demo_seats_per_session
                or item.get("demo_seats_remaining", 0) > 0
            )), None)
            if first is not None:
                result[str(service.id)] = {"date": day, "time": first["start_time"]}
            else:
                pending.append(service)
        possible = pending
    return result


@router.get("/{slug}/available-slots", response_model=AvailabilityResponse)
async def available_slots(
    slug: str,
    service_id: uuid.UUID,
    db: DatabaseSession,
    clock: CurrentClock,
    booking_date: Annotated[date, Query(alias="date")],
    variant_id: uuid.UUID | None = None,
    add_on_ids: Annotated[list[uuid.UUID] | None, Query(max_length=3)] = None,
    additional_service_ids: Annotated[list[uuid.UUID] | None, Query(max_length=3)] = None,
) -> AvailabilityResponse:
    merchant = await public_merchant(slug, db)
    service = await public_service(merchant, service_id, db)
    response = await service_availability(
        merchant,
        service,
        db,
        clock,
        booking_date,
        variant_id,
        add_on_ids,
        additional_service_ids, customer=True,
    )
    if getattr(merchant, "show_staff_to_customers", True) is False:
        for slot in response.available_slots:
            slot["available_staff"] = []
            slot["teacher_name"] = None
    return response


async def service_availability(
    merchant,
    service,
    db,
    clock,
    booking_date,
    variant_id=None,
    add_on_ids=None,
    additional_service_ids=None,
    *, customer: bool,
) -> AvailabilityResponse:
    """Unredacted calculation; callers enforce public redaction or authenticated ownership."""
    appointment_total = None
    if variant_id or add_on_ids or additional_service_ids:
        for ids in (add_on_ids or [], additional_service_ids or []):
            if len(set(ids)) != len(ids):
                raise AppError("INVALID_OPTIONS", "Select each option or service only once.", 400)
        selection = AppointmentSelection(
            variant_id=variant_id,
            add_on_ids=add_on_ids or [],
            additional_service_ids=additional_service_ids or [],
        )
        appointment = await resolve_appointment(db, merchant.id, service, selection)
        slots = await appointment_availability(
            db,
            merchant,
            service,
            booking_date,
            clock(),
            customer=customer,
            duration_minutes=appointment.total.duration_minutes,
            permitted_staff=appointment.permitted_staff,
        )
        appointment_total, earliest = appointment.total, None
    else:
        slots, earliest = await get_availability(
            db, merchant, service, booking_date, clock, customer=customer,
        )
    return AvailabilityResponse(
        service_id=service.id,
        booking_mode=service.booking_mode,
        date=booking_date,
        available_slots=slots,
        earliest_allowed_at=earliest,
        appointment_total=appointment_total,
    )
