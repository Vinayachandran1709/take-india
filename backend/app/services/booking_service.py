import secrets
import uuid
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock, require_aware_utc, utc_now
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.verticals import is_clinic
from app.models import (
    BatchSchedule,
    Booking,
    BookingGuest,
    ClientPlan,
    Customer,
    Merchant,
    Person,
    Service,
    ServiceCustomField,
    ServiceStaff,
    StaffMember,
)
from app.models.enums import BookingMode, BookingStatus, PaymentStatus
from app.schemas.api import BookingInitiateRequest
from app.services.appointments import ResolvedAppointment, resolve_appointment
from app.services.availability_service import (
    class_seat_counts,
    occupied_demo_seats,
    occupying_booking,
    operating_hour_for,
    station_bookings,
    station_peak,
)
from app.services.booking_rules import (
    booking_rules,
    minutes_since_midnight,
    require_appointment_notice,
    require_booking_window,
)
from app.services.consents import allow_offers_from_form
from app.services.custom_fields import validate_custom_field_responses
from app.services.demo_stores import demo_person, is_demo, visitor_details
from app.services.money_entries import record_booking_money, visit_snapshot
from app.services.next_visits import next_visit_booked
from app.services.payment_policy import amount_due_now, effective_advance_rule
from app.services.people import require_household_room
from app.services.plans import require_plan_covers
from app.services.schedule_exceptions import (
    appointment_hours_blocked,
    blocked,
    daily_sessions,
    exceptions_for,
    require_open_day,
    resolve_session,
    teacher_is_free,
    teacher_reserved,
)
from app.services.working_hours import fitting_window, on_slot_grid, staff_works

CONSENT_TEXT_VERSION = "release-4-a"
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ReferenceFactory = Callable[[date], str]
_COUNTED_BOOKING_STATUSES = (
    BookingStatus.PAYMENT_UNDER_REVIEW,
    BookingStatus.CONFIRMED,
    BookingStatus.CANCELLED,
    BookingStatus.COMPLETED,
    BookingStatus.NO_SHOW,
)


def generate_booking_reference(booking_date: date) -> str:
    suffix = "".join(secrets.choice(CROCKFORD_ALPHABET) for _ in range(10))
    return f"TI-{booking_date:%Y%m%d}-{suffix}"


def local_datetime(day: date, value: time, timezone: str) -> datetime:
    return datetime.combine(day, value, tzinfo=ZoneInfo(timezone))


async def load_public_service(db: AsyncSession, service_id: uuid.UUID) -> tuple[Merchant, Service]:
    row = (
        await db.execute(
            select(Merchant, Service)
            .join(Service, Service.merchant_id == Merchant.id)
            .where(
                Service.id == service_id,
                Service.is_active.is_(True),
                Merchant.is_active.is_(True),
                Merchant.onboarding_status == "complete",
            )
            .with_for_update(of=Merchant)
        )
    ).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "Service not found", 404)
    return row[0], row[1]


async def validate_responses(
    db: AsyncSession, service: Service, responses: dict[str, Any], *, require_all: bool = True
) -> dict[str, Any]:
    fields = list(
        await db.scalars(
            select(ServiceCustomField)
            .where(
                ServiceCustomField.service_id == service.id,
                ServiceCustomField.merchant_id == service.merchant_id,
            )
            .order_by(ServiceCustomField.display_order, ServiceCustomField.id)
        )
    )
    return validate_custom_field_responses(fields, responses, require_all=require_all)


async def upsert_customer(
    db: AsyncSession, merchant_id: uuid.UUID, name: str, phone: str
) -> Customer:
    statement = (
        insert(Customer)
        .values(
            id=uuid.uuid4(),
            merchant_id=merchant_id,
            full_name=name,
            phone_number=phone,
            total_bookings_count=0,
        )
        .on_conflict_do_update(
            constraint="uq_customer_merchant_phone",
            set_={"updated_at": func.now()},
        )
        .returning(Customer)
    )
    return (await db.scalars(statement)).one()


async def has_overlap(
    db: AsyncSession,
    *,
    merchant_id: uuid.UUID,
    booking_date: date,
    start_time: time,
    end_time: time,
    now_utc: datetime,
    staff_member_id: uuid.UUID | None,
    exclude_booking_id: uuid.UUID | None = None,
    buffer_minutes: int = 0,
) -> bool:
    query = select(Booking.id).where(
        Booking.merchant_id == merchant_id,
        Booking.booking_date == booking_date,
        func.extract("epoch", Booking.start_time) / 60 < minutes_since_midnight(end_time)
        + buffer_minutes,
        func.extract("epoch", Booking.end_time) / 60 + Booking.buffer_minutes
        > minutes_since_midnight(start_time),
        Booking.batch_schedule_id.is_(None),
        occupying_booking(now_utc),
    )
    if exclude_booking_id is not None:
        query = query.where(Booking.id != exclude_booking_id)
    if staff_member_id is not None:
        query = query.where(Booking.staff_member_id == staff_member_id)
    else:
        query = query.join(
            Service,
            and_(
                Service.id == Booking.service_id,
                Service.merchant_id == Booking.merchant_id,
            ),
        ).where(
            Booking.staff_member_id.is_(None),
            Service.booking_mode == BookingMode.APPOINTMENT,
        )
    return (await db.scalar(query.limit(1))) is not None


async def appointment_resource(
    db: AsyncSession,
    *,
    merchant: Merchant,
    service: Service,
    requested_staff_id: uuid.UUID | None,
    booking_date: date,
    start_time: time,
    end_time: time,
    now_utc: datetime,
    exclude_booking_id: uuid.UUID | None = None,
    permitted_staff: set[uuid.UUID] | None = None,
    buffer_minutes: int = 0,
    outside_hours: bool = False,
) -> uuid.UUID | None:
    exceptions = await exceptions_for(db, merchant.id, booking_date)
    classes = await daily_sessions(db, merchant.id, booking_date, exceptions)
    if appointment_hours_blocked(exceptions, start_time, end_time):
        raise AppError("SLOT_UNAVAILABLE", "The business is closed at that time", 409)
    limit = getattr(merchant, "station_limit", None)
    if limit:
        await db.execute(select(Merchant.id).where(Merchant.id == merchant.id).with_for_update())
        active = await station_bookings(
            db, merchant.id, booking_date, now_utc, exclude_booking_id=exclude_booking_id,
        )
        if station_peak(active, start_time, end_time, buffer_minutes) >= limit:
            raise AppError("ROOM_FULL", f"All {limit} places are taken at this time.", 409)
    assigned_ids = list(
        await db.scalars(
            select(ServiceStaff.staff_member_id)
            .where(
                ServiceStaff.service_id == service.id,
                ServiceStaff.merchant_id == merchant.id,
            )
            .order_by(ServiceStaff.staff_member_id)
        )
    )

    def unavailable(staff_id):
        if outside_hours:
            staff_exceptions = [item for item in exceptions if item.kind == "STAFF_OFF"]
            return blocked(staff_exceptions, start_time, end_time, staff_id=staff_id)
        return blocked(exceptions, start_time, end_time, staff_id=staff_id)

    if permitted_staff is not None:
        assigned_ids = [staff_id for staff_id in assigned_ids if staff_id in permitted_staff]
        if not assigned_ids or (
            requested_staff_id is not None and requested_staff_id not in assigned_ids
        ):
            raise AppError(
                "SLOT_UNAVAILABLE", "No professional can take all selected services.", 409
            )

    if requested_staff_id is not None:
        staff = await db.scalar(
            select(StaffMember)
            .join(
                ServiceStaff,
                and_(
                    ServiceStaff.staff_member_id == StaffMember.id,
                    ServiceStaff.merchant_id == StaffMember.merchant_id,
                ),
            )
            .where(
                StaffMember.id == requested_staff_id,
                StaffMember.merchant_id == merchant.id,
                StaffMember.is_active.is_(True),
                ServiceStaff.service_id == service.id,
            )
            .with_for_update(of=(StaffMember, ServiceStaff))
        )
        if staff is None:
            raise AppError("NOT_FOUND", "Staff member not found", 404)
        if (
            (not outside_hours and not staff_works(staff, booking_date, start_time, end_time))
            or unavailable(staff.id)
            or teacher_reserved(classes, staff.id, start_time, end_time)
        ):
            raise AppError("SLOT_UNAVAILABLE", "That staff member is unavailable", 409)
        if await has_overlap(
            db,
            merchant_id=merchant.id,
            booking_date=booking_date,
            start_time=start_time,
            end_time=end_time,
            now_utc=now_utc,
            staff_member_id=staff.id,
            exclude_booking_id=exclude_booking_id,
            buffer_minutes=buffer_minutes,
        ):
            raise AppError("SLOT_UNAVAILABLE", "The requested slot is unavailable", 409)
        return staff.id

    if not assigned_ids:
        if unavailable(None):
            raise AppError("SLOT_UNAVAILABLE", "The business is closed at that time", 409)
        locked_merchant = await db.scalar(
            select(Merchant)
            .where(Merchant.id == merchant.id, Merchant.is_active.is_(True))
            .with_for_update()
        )
        if locked_merchant is None:
            raise AppError("NOT_FOUND", "Service not found", 404)
        if not limit and await has_overlap(
            db,
            merchant_id=merchant.id,
            booking_date=booking_date,
            start_time=start_time,
            end_time=end_time,
            now_utc=now_utc,
            staff_member_id=None,
            exclude_booking_id=exclude_booking_id,
            buffer_minutes=buffer_minutes,
        ):
            raise AppError("SLOT_UNAVAILABLE", "The requested slot is unavailable", 409)
        return None

    for candidate_id in assigned_ids:
        staff = await db.scalar(
            select(StaffMember)
            .join(
                ServiceStaff,
                and_(
                    ServiceStaff.staff_member_id == StaffMember.id,
                    ServiceStaff.merchant_id == StaffMember.merchant_id,
                ),
            )
            .where(
                StaffMember.id == candidate_id,
                StaffMember.merchant_id == merchant.id,
                StaffMember.is_active.is_(True),
                ServiceStaff.service_id == service.id,
            )
            .with_for_update(of=(StaffMember, ServiceStaff), skip_locked=True)
        )
        if staff is None:
            continue
        if (
            (not outside_hours and not staff_works(staff, booking_date, start_time, end_time))
            or unavailable(staff.id)
            or teacher_reserved(classes, staff.id, start_time, end_time)
        ):
            continue
        if not await has_overlap(
            db,
            merchant_id=merchant.id,
            booking_date=booking_date,
            start_time=start_time,
            end_time=end_time,
            now_utc=now_utc,
            staff_member_id=staff.id,
            exclude_booking_id=exclude_booking_id,
            buffer_minutes=buffer_minutes,
        ):
            return staff.id
    raise AppError("SLOT_UNAVAILABLE", "The requested slot is unavailable", 409)


async def appointment_values(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    payload: BookingInitiateRequest,
    now_utc: datetime,
    appointment: ResolvedAppointment | None = None,
    *,
    customer: bool,
) -> tuple[time, time, uuid.UUID | None, None]:
    if payload.start_time is None or payload.end_time is not None or payload.batch_schedule_id:
        raise AppError(
            "VALIDATION_ERROR",
            "Appointments require start_time and do not accept end_time or batch_schedule_id",
            400,
        )
    minutes = appointment.total.duration_minutes if appointment else service.duration_minutes
    if not minutes or minutes < 0:
        raise AppError("SERVICE_CONFIGURATION_ERROR", "Appointment duration is missing", 409)
    hours = await operating_hour_for(db, merchant.id, payload.booking_date)
    start = local_datetime(payload.booking_date, payload.start_time, merchant.timezone)
    end = start + timedelta(minutes=minutes)
    rules = booking_rules(merchant)
    if customer:
        require_appointment_notice(merchant, start, now_utc)
    window = fitting_window(hours, payload.start_time, end.time())
    outside_hours = not customer and getattr(payload, "any_time", False)
    today = now_utc.astimezone(ZoneInfo(merchant.timezone)).date()
    if (
        end.date() != start.date()
        or payload.booking_date < today
        or (not outside_hours and (
            start <= now_utc or window is None
            or not on_slot_grid(window[0], payload.start_time, rules.slot_interval_minutes)
        ))
    ):
        raise AppError("SLOT_UNAVAILABLE", "The requested slot is unavailable", 409)

    staff_id = await appointment_resource(
        db,
        merchant=merchant,
        service=service,
        requested_staff_id=payload.staff_member_id,
        booking_date=payload.booking_date,
        start_time=start.time(),
        end_time=end.time(),
        now_utc=now_utc,
        permitted_staff=appointment.permitted_staff if appointment else None,
        buffer_minutes=rules.buffer_minutes,
        outside_hours=outside_hours,
    )
    return start.time(), end.time(), staff_id, None


async def batch_values(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    payload: BookingInitiateRequest,
    now_utc: datetime,
    *,
    owner: bool = False,
) -> tuple[time, time, uuid.UUID | None, uuid.UUID]:
    if (
        payload.batch_schedule_id is None
        or payload.start_time is not None
        or payload.end_time is not None
        or getattr(payload, "staff_member_id", None) is not None
    ):
        raise AppError(
            "VALIDATION_ERROR",
            "Batch bookings require only a batch_schedule_id and date",
            400,
        )
    schedule = await db.scalar(
        select(BatchSchedule)
        .where(
            BatchSchedule.id == payload.batch_schedule_id,
            BatchSchedule.service_id == service.id,
            BatchSchedule.merchant_id == merchant.id,
            BatchSchedule.is_active.is_(True),
        )
        .with_for_update()
    )
    if schedule is None:
        raise AppError("NOT_FOUND", "Batch schedule not found", 404)
    session = resolve_session(
        schedule, payload.booking_date, await exceptions_for(db, merchant.id, payload.booking_date)
    )
    if session is None:
        raise AppError("BATCH_UNAVAILABLE", "This class is unavailable on that date", 409)
    session_start = local_datetime(payload.booking_date, session.start_time, merchant.timezone)
    now_local = require_aware_utc(now_utc).astimezone(ZoneInfo(merchant.timezone))
    if session_start <= now_local and not (owner and payload.booking_date == now_local.date()):
        raise AppError("BATCH_UNAVAILABLE", "This batch is unavailable on the selected date", 409)
    if session.staff_member_id is not None:
        teacher = await db.scalar(
            select(StaffMember)
            .where(
                StaffMember.id == session.staff_member_id,
                StaffMember.merchant_id == merchant.id,
                StaffMember.is_active.is_(True),
            )
            .with_for_update()
        )
        if (
            teacher is None
            or not staff_works(teacher, payload.booking_date, session.start_time, session.end_time)
            or not await teacher_is_free(
                db,
                merchant.id,
                payload.booking_date,
                session,
                now_utc,
            )
        ):
            raise AppError("BATCH_UNAVAILABLE", "The teacher is unavailable at this time", 409)
    counts = await class_seat_counts(db, merchant.id, [schedule.id], payload.booking_date, now_utc)
    seats = getattr(payload, "seats" if owner else "seat_count", 1)
    if (counts[schedule.id][0] + seats > session.max_capacity
            and not (owner and getattr(payload, "over_capacity", False))):
        occupied = counts[schedule.id][0]
        message = (f"This class is full ({occupied} of {session.max_capacity}). Add anyway?"
                   if owner else "This batch has reached capacity")
        raise AppError("BATCH_FULL", message, 409,
                       details={"taken": occupied, "capacity": session.max_capacity})
    if getattr(payload, "use_demo_seat", False):
        limit = getattr(service, "demo_seats_per_session", None)
        taken = await occupied_demo_seats(
            db, merchant.id, schedule.id, payload.booking_date, now_utc
        )
        if not limit or taken >= limit:
            raise AppError("DEMO_FULL", "This class has no free trial seats left.", 409)
    return session.start_time, session.end_time, session.staff_member_id, schedule.id


async def custom_order_values(
    db: AsyncSession,
    merchant: Merchant,
    service: Service,
    payload: BookingInitiateRequest,
    now_utc: datetime,
) -> tuple[time, time, None, None]:
    if (
        payload.start_time is None
        or payload.end_time is None
        or getattr(payload, "staff_member_id", None) is not None
        or payload.batch_schedule_id is not None
    ):
        raise AppError(
            "VALIDATION_ERROR",
            "Custom orders require a start_time and end_time",
            400,
        )
    if payload.start_time >= payload.end_time:
        raise AppError("VALIDATION_ERROR", "start_time must be before end_time", 400)
    hours = await operating_hour_for(db, merchant.id, payload.booking_date)
    start = local_datetime(payload.booking_date, payload.start_time, merchant.timezone)
    end = local_datetime(payload.booking_date, payload.end_time, merchant.timezone)
    earliest = require_aware_utc(now_utc).astimezone(ZoneInfo(merchant.timezone)) + timedelta(
        hours=service.prep_lead_time_hours or 0
    )
    if fitting_window(hours, payload.start_time, payload.end_time) is None:
        raise AppError("WINDOW_UNAVAILABLE", "The requested window is outside operating hours", 409)
    if start <= now_utc or start < earliest:
        raise AppError("LEAD_TIME_REQUIRED", "The requested window is too soon", 409)
    return start.time(), end.time(), None, None


async def insert_booking_with_retry(
    db: AsyncSession,
    values: dict[str, Any],
    booking_date: date,
    reference_factory: ReferenceFactory,
) -> Booking:
    for _ in range(5):
        statement = (
            insert(Booking)
            .values(id=uuid.uuid4(), booking_reference=reference_factory(booking_date), **values)
            .on_conflict_do_nothing(index_elements=[Booking.booking_reference])
            .returning(Booking)
        )
        booking = (await db.scalars(statement)).one_or_none()
        if booking is not None:
            return booking
    raise AppError("REFERENCE_GENERATION_FAILED", "Could not allocate a booking reference", 503)


async def initiate_booking(
    db: AsyncSession,
    payload: BookingInitiateRequest,
    *,
    clock: Clock = utc_now,
    reference_factory: ReferenceFactory = generate_booking_reference,
    v1_offline: bool = False,
    manual: bool = False,
    plan_public: bool = False,
) -> Booking:
    now_utc = require_aware_utc(clock())
    merchant, service = await load_public_service(db, payload.service_id)
    payload = visitor_details(merchant, payload)
    if (
        not manual
        and getattr(merchant, "show_staff_to_customers", True) is False
        and payload.staff_member_id is not None
    ):
        raise AppError("INVALID_STAFF", "This business assigns the professional for you", 400)
    if not manual or plan_public:
        require_booking_window(merchant, payload.booking_date, now_utc)
    allow_hours = manual and getattr(payload, "any_time", False)
    if allow_hours and service.booking_mode != BookingMode.APPOINTMENT:
        raise AppError("INVALID_TIME", "Other time is only available for appointments", 400)
    if not allow_hours:
        await require_open_day(db, merchant.id, payload.booking_date)
    appointment = None
    price = service.price
    advance_amount = amount_due_now(service, price) if v1_offline else service.advance_token_amount
    use_demo_seat = getattr(payload, "use_demo_seat", False)
    if use_demo_seat:
        if (
            not v1_offline
            or service.booking_mode != BookingMode.BATCH
            or not getattr(service, "demo_seats_per_session", None)
        ):
            raise AppError("INVALID_DEMO", "This class does not offer a shared demo seat.", 400)
        price = advance_amount = Decimal("0.00")
    if getattr(payload, "appointment", None) is not None:
        if not v1_offline:
            raise AppError(
                "INVALID_OPTIONS",
                "Appointment options use the offline advance workflow.",
                400,
            )
        appointment = await resolve_appointment(db, merchant.id, service, payload.appointment)
        if appointment.total != payload.expected_appointment:
            raise AppError(
                "PRICE_CHANGED",
                "Refresh to review the current price and duration.",
                409,
            )
        price = appointment.total.total_price
        advance_amount = appointment.total.advance
    seats = getattr(payload, "seats" if manual else "seat_count", 1)
    if seats != 1 and (use_demo_seat or service.booking_mode != BookingMode.BATCH):
        raise AppError("INVALID_SEATS", "Multiple seats are only for paid classes", 400)
    price *= seats
    advance_amount *= seats
    requested_plan = getattr(payload, "client_plan_id", None) if manual else None
    if requested_plan and (seats != 1 or use_demo_seat):
        raise AppError("INVALID_PLAN", "A plan booking uses one paid-plan place", 400)
    if requested_plan:
        price = advance_amount = Decimal("0.00")
    payment = getattr(payload, "payment", None) if manual else None
    if payment and payment.mode != "LINK":
        advance_amount = Decimal("0.00")
    if payment and payment.mode == "LINK" and advance_amount <= 0:
        raise AppError("ADVANCE_REQUIRED", "This service has no advance payment", 409)
    if payment and payment.mode == "RECEIVED" and payment.amount > price:
        raise AppError("INVALID_AMOUNT", "The amount cannot exceed the booking total", 409)
    advance = v1_offline and advance_amount > 0
    rule, refund_hours = effective_advance_rule(merchant)
    requires_agreement = rule == "KEEP" or refund_hours > 0
    if (
        advance
        and not manual
        and requires_agreement
        and not payload.retention_acknowledged
    ):
        raise AppError("POLICY_REQUIRED", "Review the cancellation policy before paying.", 400)
    if advance and not is_demo(merchant) and (not merchant.upi_id or not merchant.upi_payee_name):
        raise AppError(
            "UPI_UNAVAILABLE",
            "Contact the business to arrange this advance booking",
            409,
        )
    responses = await validate_responses(
        db, service, payload.custom_field_responses, require_all=not manual or plan_public,
    )

    if service.booking_mode == BookingMode.APPOINTMENT:
        start_time, end_time, staff_id, schedule_id = await appointment_values(
            db, merchant, service, payload, now_utc, appointment,
            customer=not manual or plan_public,
        )
    elif service.booking_mode == BookingMode.BATCH:
        start_time, end_time, staff_id, schedule_id = await batch_values(
            db, merchant, service, payload, now_utc, owner=manual and not plan_public,
        )
    else:
        start_time, end_time, staff_id, schedule_id = await custom_order_values(
            db, merchant, service, payload, now_utc
        )

    plan = None
    if requested_plan:
        plan = await db.scalar(select(ClientPlan).where(
            ClientPlan.id == requested_plan, ClientPlan.merchant_id == merchant.id,
        ).with_for_update().execution_options(populate_existing=True))
        if plan is None:
            raise AppError("PLAN_UNAVAILABLE", "Choose an active plan for this person", 409)

    customer = await upsert_customer(db, merchant.id, payload.customer_name, payload.customer_phone)
    if payload.whatsapp_consent:
        customer.messages_ok_at = now_utc
        customer.messages_ok_version = CONSENT_TEXT_VERSION
    if not manual and getattr(payload, "offers_consent", False):
        allow_offers_from_form(customer, now_utc, CONSENT_TEXT_VERSION)
    person = None
    guest_names = getattr(payload, "guest_names" if manual else "attendee_names", ())
    if v1_offline:
        person_id = getattr(payload, "person_id", None) if manual else None
        name = (getattr(payload, "person_name" if manual else "for_other_name", None)
                or (guest_names[0] if guest_names else payload.customer_name))
        if (getattr(merchant, "business_vertical", None) == "PET_GROOMING"
                and not manual and not payload.for_other_name):
            raise AppError("PET_NAME_REQUIRED", "Enter the pet's name", 400)
        person = (
            await demo_person(db, customer, person_id) if is_demo(merchant)
            else await resolve_person(db, merchant.id, customer, person_id=person_id, name=name)
        )
    if plan is not None:
        if plan.customer_id != customer.id or person is None or plan.person_id != person.id:
            raise AppError("PLAN_UNAVAILABLE", "Choose an active plan for this person", 409)
        await require_plan_covers(db, plan, merchant, payload, now_utc)
    free_trial = getattr(service, "is_free_demo", False) or use_demo_seat
    if free_trial and seats != 1:
        raise AppError("INVALID_SEATS", "A free trial uses one seat", 400)
    if free_trial and not is_demo(merchant):
        await require_demo_eligibility(db, merchant.id, customer.id, person.id if person else None)
    payable = advance_amount if advance_amount > Decimal("0.00") else price
    appointment_snapshot = (
        appointment.total.model_dump(mode="json")["items"] if appointment else None
    )
    appointment_minutes = (
        appointment.total.duration_minutes if appointment else service.duration_minutes
    )
    hold_expires_at = now_utc + timedelta(
        minutes=(30 if manual else 15) if v1_offline else get_settings().booking_hold_minutes
    )
    booking = await insert_booking_with_retry(
        db,
        {
            "merchant_id": merchant.id,
            "is_demo": free_trial,
            "customer_display_name": payload.customer_name,
            "customer_note": (
                None if is_clinic(merchant) else getattr(payload, "customer_note", None)
            ),
            "staff_requested": getattr(payload, "staff_member_id", None) is not None,
            "service_title": service.title,
            "service_category": service.category,
            "appointment_items": appointment_snapshot,
            "duration_minutes": appointment_minutes
            or int(
                (
                    datetime.combine(payload.booking_date, end_time)
                    - datetime.combine(payload.booking_date, start_time)
                ).total_seconds()
                // 60
            ),
            "buffer_minutes": (
                booking_rules(merchant).buffer_minutes
                if service.booking_mode == "APPOINTMENT" else 0
            ),
            "advance_rule": rule if advance else None,
            "advance_refund_hours": refund_hours if advance else None,
            "retention_disclosed": bool(
                advance
                and not manual
                and requires_agreement
                and payload.retention_acknowledged
            ),
            "service_id": service.id,
            "customer_id": customer.id,
            "source": "PLAN" if requested_plan else ("OWNER" if manual else "STORE"),
            "client_plan_id": requested_plan,
            "request_id": (
                getattr(payload, "request_id", None) if manual and not plan_public else None
            ),
            "person_id": person.id if person is not None else None,
            "seats": seats,
            "whatsapp_consent_at": now_utc if payload.whatsapp_consent else None,
            "consent_text_version": CONSENT_TEXT_VERSION if payload.whatsapp_consent else None,
            "staff_member_id": staff_id,
            "batch_schedule_id": schedule_id,
            "booking_date": payload.booking_date,
            "start_time": start_time,
            "end_time": end_time,
            "custom_field_responses": responses,
            "total_amount": Decimal("0.00") if free_trial else price,
            "amount_to_pay": Decimal("0.00") if free_trial else payable,
            "payment_status": PaymentStatus.PENDING,
            "booking_status": BookingStatus.PENDING_PAYMENT,
            "hold_expires_at": hold_expires_at,
            "advance_status": "AWAITING" if advance else "PAY_AT_VENUE",
            "payment_upi_id": merchant.upi_id if advance else None,
            "payment_payee_name": merchant.upi_payee_name if advance else None,
            "created_at": now_utc,
        },
        payload.booking_date,
        reference_factory,
    )
    if seats > 1:
        db.add_all(BookingGuest(
            merchant_id=merchant.id, booking_id=booking.id, name=name.strip(), sort_order=index,
            person_id=person.id if person is not None and index == 0 else None,
        ) for index, name in enumerate(guest_names))
    if payment and payment.mode == "RECEIVED":
        await record_booking_money(
            db, booking, merchant, now_utc, amount=payment.amount, method=payment.method,
            kind="VISIT", before=visit_snapshot(booking),
        )
        booking.advance_status = "RECEIVED"
        booking.payment_received_at = now_utc
    return booking


async def resolve_person(db, merchant_id, customer, *, person_id=None, name):
    query = select(Person).where(
        Person.merchant_id == merchant_id, Person.customer_id == customer.id,
        Person.is_active.is_(True),
    )
    if person_id:
        item = await db.scalar(query.where(Person.id == person_id))
        if item is None:
            raise AppError("NOT_FOUND", "Person not found", 404)
        return item
    name = name.strip()
    existing = await db.scalar(query.where(func.lower(Person.name) == name.lower()))
    if existing:
        return existing
    require_household_room(await db.scalar(select(func.count()).select_from(query.subquery())))
    item = Person(merchant_id=merchant_id, customer_id=customer.id, name=name)
    db.add(item)
    await db.flush()
    return item


async def require_demo_eligibility(db, merchant_id, customer_id, person_id=None):
    # The existing upsert locks this normalized phone/customer until commit.
    trials = select(Booking).where(
        Booking.merchant_id == merchant_id, Booking.customer_id == customer_id,
        Booking.is_demo.is_(True), Booking.booking_status != BookingStatus.CANCELLED,
    )
    existing = await db.scalar(trials.with_only_columns(Booking.id).where(
        Booking.person_id == person_id,
    ).limit(1))
    if existing is not None:
        raise AppError(
            "DEMO_ALREADY_BOOKED",
            "A free trial has already been booked for this person",
            409,
        )
    total = await db.scalar(select(func.count()).select_from(trials.subquery()))
    if int(total or 0) >= 4:
        raise AppError("DEMO_PHONE_LIMIT", "This number has already booked four free trials", 409)


async def confirm_booking_without_payment(
    db: AsyncSession,
    payload: BookingInitiateRequest,
    *,
    clock: Clock = utc_now,
    reference_factory: ReferenceFactory = generate_booking_reference,
    owner_override: bool = False,
    public_limit: int = 5,
    plan_public: bool = False,
    demo_store: bool = False,
) -> Booking:
    """Reserve and confirm in one transaction; the caller commits both together."""
    booking = await initiate_booking(
        db,
        payload,
        clock=clock,
        reference_factory=reference_factory,
        v1_offline=True,
        manual=owner_override or plan_public,
        plan_public=plan_public,
    )
    if not owner_override and not demo_store:
        # initiate_booking upserts the merchant/phone customer first. Its
        # conflict update holds that row lock until commit, serializing
        # concurrent public submissions from the same number.
        now_utc = require_aware_utc(clock())
        recent = await db.scalar(
            select(func.count(Booking.id)).where(
                Booking.merchant_id == booking.merchant_id,
                Booking.customer_id == booking.customer_id,
                Booking.created_at > now_utc - timedelta(hours=24),
                or_(Booking.source == "STORE", and_(
                    Booking.source == "PLAN", Booking.request_id.is_(None),
                )),
                Booking.booking_status.in_(_COUNTED_BOOKING_STATUSES),
                or_(
                    Booking.advance_status.not_in(("AWAITING", "NOT_RECEIVED")),
                    Booking.payment_claimed_at.is_not(None),
                ),
            )
        )
        if int(recent or 0) >= public_limit:
            raise AppError(
                "BOOKING_PHONE_LIMIT",
                "This number has reached the booking limit for this business. Contact the owner.",
                429,
            )
    if getattr(booking, "advance_status", "PAY_AT_VENUE") == "AWAITING":
        if demo_store:
            return booking
        reviews = await db.scalar(
            select(func.count(Booking.id)).where(
                Booking.merchant_id == booking.merchant_id,
                Booking.customer_id == booking.customer_id,
                Booking.booking_status == BookingStatus.PAYMENT_UNDER_REVIEW,
            )
        )
        if int(reviews or 0) >= 2:
            raise AppError(
                "CLAIM_LIMIT", "Two advances are already under review. Contact the business.", 409
            )
        active_holds = await db.scalar(
            select(func.count(Booking.id)).where(
                Booking.merchant_id == booking.merchant_id,
                Booking.customer_id == booking.customer_id,
                Booking.id != booking.id,
                Booking.booking_status == BookingStatus.PENDING_PAYMENT,
                Booking.advance_status == "AWAITING",
                Booking.hold_expires_at > require_aware_utc(clock()),
            )
        )
        if int(active_holds or 0) >= 1:
            raise AppError(
                "ACTIVE_HOLD_LIMIT",
                "An unpaid hold already exists for this business",
                429,
                {"retry_after": 1800 if owner_override else 900},
            )
        return booking
    booking.booking_status = BookingStatus.CONFIRMED
    booking.hold_expires_at = None
    booking.amount_to_pay = Decimal("0.00")
    # PENDING records unpaid offline pricing in the legacy payment-status column.
    # This V1 path never creates a provider order or treats the booking as paid.
    customer = await db.get(Customer, booking.customer_id)
    customer.total_bookings_count += 1
    if getattr(booking, 'person_id', None):
        await next_visit_booked(db, booking)
    return booking
