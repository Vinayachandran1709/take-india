from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models import Service, ServiceCustomField, ServiceStaff
from app.models.enums import BookingMode
from app.schemas.appointments import AppointmentItem, AppointmentOptions, AppointmentTotal
from app.services.payment_policy import amount_due_now


@dataclass(frozen=True)
class ResolvedAppointment:
    total: AppointmentTotal
    permitted_staff: set[UUID] | None


def choose(options, ids):
    by_id = {option.id: option for option in options}
    if any(value not in by_id for value in ids):
        raise AppError(
            "OPTIONS_CHANGED", "An appointment option changed. Choose your options again.", 409
        )
    return [by_id[value] for value in ids]


async def common_staff(db, merchant_id, service_ids):
    assignments = {service_id: set() for service_id in service_ids}
    for service_id, staff_id in (
        await db.execute(
            select(ServiceStaff.service_id, ServiceStaff.staff_member_id).where(
                ServiceStaff.merchant_id == merchant_id,
                ServiceStaff.service_id.in_(service_ids),
            )
        )
    ).all():
        assignments[service_id].add(staff_id)
    groups = list(assignments.values())
    if not any(groups):
        return None
    return set.intersection(*groups)


async def resolve_appointment(db, merchant_id, service, selection) -> ResolvedAppointment:
    if service.booking_mode != BookingMode.APPOINTMENT or getattr(service, "is_free_demo", False):
        raise AppError("INVALID_OPTIONS", "Choose a regular appointment for these options.", 400)
    options = AppointmentOptions.model_validate(getattr(service, "appointment_options", None) or {})
    variants = choose(options.variants, [selection.variant_id] if selection.variant_id else [])
    add_ons = choose(options.add_ons, selection.add_on_ids)
    groups = [item.exclusive_group.casefold() for item in add_ons if item.exclusive_group]
    if len(groups) != len(set(groups)):
        raise AppError("INVALID_OPTIONS", "Choose only one add-on from each option group.", 400)
    variant = variants[0] if variants else None
    items = [
        AppointmentItem(
            service_id=service.id,
            label=f"{service.title} · {variant.label}" if variant else service.title,
            price=variant.price if variant else service.price,
            minutes=(variant.minutes if variant else None) or service.duration_minutes,
            kind="service",
            option_id=variant.id if variant else None,
        )
    ]
    items.extend(
        AppointmentItem(
            service_id=service.id,
            label=item.label,
            price=item.price,
            minutes=item.minutes,
            kind="add_on",
            option_id=item.id,
        )
        for item in add_ons
    )
    advance = amount_due_now(service, sum((item.price for item in items), Decimal("0")))
    permitted_staff = None
    additional_ids = selection.additional_service_ids
    if additional_ids:
        if not options.allow_combination or service.id in additional_ids:
            raise AppError("INVALID_OPTIONS", "These services cannot be combined.", 400)
        extras = {
            item.id: item
            for item in await db.scalars(
                select(Service).where(
                    Service.merchant_id == merchant_id,
                    Service.id.in_(additional_ids),
                    Service.is_active.is_(True),
                    Service.booking_mode == BookingMode.APPOINTMENT,
                    Service.is_free_demo.is_(False),
                )
            )
        }
        has_intake = await db.scalar(
            select(ServiceCustomField.id)
            .where(
                ServiceCustomField.merchant_id == merchant_id,
                ServiceCustomField.service_id.in_(additional_ids),
            )
            .limit(1)
        )
        if has_intake or len(extras) != len(additional_ids):
            raise AppError(
                "INVALID_OPTIONS", "Book services with their own intake separately.", 400
            )
        for service_id in additional_ids:
            extra = extras[service_id]
            extra_options = AppointmentOptions.model_validate(extra.appointment_options or {})
            if (
                not extra_options.allow_combination
                or extra_options.variants
                or extra_options.add_ons
            ):
                raise AppError(
                    "INVALID_OPTIONS", "Choose options for this service in its own booking.", 400
                )
            items.append(
                AppointmentItem(
                    service_id=extra.id,
                    label=extra.title,
                    price=extra.price,
                    minutes=extra.duration_minutes,
                    kind="service",
                )
            )
            advance += amount_due_now(extra, extra.price)
        permitted_staff = await common_staff(db, merchant_id, [service.id, *additional_ids])
    price = sum((item.price for item in items), Decimal("0"))
    if price > Decimal("9999999999.99"):
        raise AppError("INVALID_OPTIONS", "This total is too large for one booking.", 400)
    return ResolvedAppointment(
        AppointmentTotal(
            items=items,
            total_price=price,
            advance=min(advance, price),
            duration_minutes=sum(item.minutes for item in items),
        ),
        permitted_staff,
    )


async def saved_appointment_staff(db, booking):
    service_ids = {
        UUID(item["service_id"]) for item in getattr(booking, "appointment_items", None) or []
    }
    return (
        await common_staff(db, booking.merchant_id, service_ids) if len(service_ids) > 1 else None
    )
