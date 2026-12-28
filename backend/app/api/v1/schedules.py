import uuid

from fastapi import APIRouter, Response, status
from sqlalchemy import and_, func, or_, select

from app.api.dependencies import CurrentClock, CurrentMerchant, DatabaseSession
from app.api.v1.services import (
    commit_or_conflict,
    lock_merchant_policy,
    scoped_service,
    validate_staff_ids,
)
from app.core.exceptions import AppError
from app.models import (
    BatchSchedule,
    Booking,
    ClientPlan,
    OperatingHour,
    PlanBatch,
    ScheduleException,
    ServiceCustomField,
)
from app.models.enums import BookingMode
from app.schemas.api import (
    BatchScheduleCreate,
    BatchScheduleOut,
    BatchScheduleUpdate,
    CustomFieldCreate,
    CustomFieldOut,
    CustomFieldUpdate,
    OperatingHourOut,
    OperatingHoursPut,
)
from app.services.quick_add import business_date

router = APIRouter(tags=["configuration"])


async def scoped_custom_field(
    service_id: uuid.UUID,
    field_id: uuid.UUID,
    merchant_id: uuid.UUID,
    db: DatabaseSession,
) -> ServiceCustomField:
    field = await db.scalar(
        select(ServiceCustomField).where(
            ServiceCustomField.id == field_id,
            ServiceCustomField.service_id == service_id,
            ServiceCustomField.merchant_id == merchant_id,
        )
    )
    if field is None:
        raise AppError("NOT_FOUND", "Custom field not found", 404)
    return field


@router.get("/services/{service_id}/custom-fields", response_model=list[CustomFieldOut])
async def list_custom_fields(
    service_id: uuid.UUID, merchant: CurrentMerchant, db: DatabaseSession
) -> list[ServiceCustomField]:
    await scoped_service(service_id, merchant.id, db)
    return list(
        await db.scalars(
            select(ServiceCustomField)
            .where(
                ServiceCustomField.service_id == service_id,
                ServiceCustomField.merchant_id == merchant.id,
            )
            .order_by(ServiceCustomField.display_order, ServiceCustomField.id)
        )
    )


@router.post(
    "/services/{service_id}/custom-fields",
    response_model=CustomFieldOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_custom_field(
    service_id: uuid.UUID,
    payload: CustomFieldCreate,
    merchant: CurrentMerchant,
    db: DatabaseSession,
) -> ServiceCustomField:
    await scoped_service(service_id, merchant.id, db)
    field = ServiceCustomField(
        merchant_id=merchant.id,
        service_id=service_id,
        **payload.model_dump(),
    )
    db.add(field)
    await commit_or_conflict(db, "A custom field with this label already exists")
    await db.refresh(field)
    return field


@router.patch(
    "/services/{service_id}/custom-fields/{field_id}", response_model=CustomFieldOut
)
async def update_custom_field(
    service_id: uuid.UUID,
    field_id: uuid.UUID,
    payload: CustomFieldUpdate,
    merchant: CurrentMerchant,
    db: DatabaseSession,
) -> ServiceCustomField:
    field = await scoped_custom_field(service_id, field_id, merchant.id, db)
    merged = CustomFieldCreate(
        field_label=payload.field_label or field.field_label,
        field_type=payload.field_type or field.field_type,
        options=payload.options if "options" in payload.model_fields_set else field.options,
        is_required=(
            payload.is_required
            if payload.is_required is not None
            else field.is_required
        ),
        display_order=(
            payload.display_order
            if payload.display_order is not None
            else field.display_order
        ),
    )
    for key, value in merged.model_dump().items():
        setattr(field, key, value)
    await commit_or_conflict(db, "A custom field with this label already exists")
    await db.refresh(field)
    return field


@router.delete(
    "/services/{service_id}/custom-fields/{field_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_custom_field(
    service_id: uuid.UUID,
    field_id: uuid.UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
) -> Response:
    field = await scoped_custom_field(service_id, field_id, merchant.id, db)
    await db.delete(field)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/operating-hours", response_model=list[OperatingHourOut])
async def list_operating_hours(
    merchant: CurrentMerchant, db: DatabaseSession
) -> list[OperatingHour]:
    return list(
        await db.scalars(
            select(OperatingHour)
            .where(OperatingHour.merchant_id == merchant.id)
            .order_by(OperatingHour.day_of_week)
        )
    )


@router.put("/operating-hours", response_model=list[OperatingHourOut])
async def put_operating_hours(
    payload: OperatingHoursPut, merchant: CurrentMerchant, db: DatabaseSession
) -> list[OperatingHour]:
    await lock_merchant_policy(merchant, db)
    existing = {
        hour.day_of_week: hour
        for hour in await db.scalars(
            select(OperatingHour).where(OperatingHour.merchant_id == merchant.id)
        )
    }
    for value in payload.days:
        hour = existing.get(value.day_of_week)
        if hour is None:
            hour = OperatingHour(merchant_id=merchant.id, day_of_week=value.day_of_week)
            db.add(hour)
            existing[value.day_of_week] = hour
        hour.open_time = value.open_time
        hour.close_time = value.close_time
        hour.is_closed = value.is_closed
        if "additional_windows" in value.model_fields_set:
            hour.additional_windows = value.model_dump(mode="json")["additional_windows"]
    await db.commit()
    return list(
        await db.scalars(
            select(OperatingHour)
            .where(OperatingHour.merchant_id == merchant.id)
            .order_by(OperatingHour.day_of_week)
        )
    )


async def scoped_batch_schedule(
    service_id: uuid.UUID,
    schedule_id: uuid.UUID,
    merchant_id: uuid.UUID,
    db: DatabaseSession,
) -> BatchSchedule:
    schedule = await db.scalar(
        select(BatchSchedule).where(
            BatchSchedule.id == schedule_id,
            BatchSchedule.service_id == service_id,
            BatchSchedule.merchant_id == merchant_id,
        )
    )
    if schedule is None:
        raise AppError("NOT_FOUND", "Batch schedule not found", 404)
    return schedule


@router.get(
    "/services/{service_id}/batch-schedules", response_model=list[BatchScheduleOut]
)
async def list_batch_schedules(
    service_id: uuid.UUID, merchant: CurrentMerchant, db: DatabaseSession, clock: CurrentClock,
) -> list[BatchScheduleOut]:
    await scoped_service(service_id, merchant.id, db)
    rows = list(await db.scalars(select(BatchSchedule).where(
        BatchSchedule.service_id == service_id, BatchSchedule.merchant_id == merchant.id,
    ).order_by(BatchSchedule.day_of_week, BatchSchedule.start_time)))
    counts = await scheduled_students(db, merchant.id, [row.id for row in rows],
                                      business_date(merchant, clock()))
    return [BatchScheduleOut.model_validate(row).model_copy(update={
        "students": counts.get(row.id, 0),
    }) for row in rows]


@router.post(
    "/services/{service_id}/batch-schedules",
    response_model=BatchScheduleOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_batch_schedule(
    service_id: uuid.UUID,
    payload: BatchScheduleCreate,
    merchant: CurrentMerchant,
    db: DatabaseSession,
) -> BatchSchedule:
    await lock_merchant_policy(merchant, db)
    await validate_staff_ids([payload.staff_member_id] if payload.staff_member_id else [],
                             merchant.id, db)
    service = await scoped_service(service_id, merchant.id, db)
    if service.booking_mode != BookingMode.BATCH:
        raise AppError("VALIDATION_ERROR", "Batch schedules require a BATCH service", 400)
    schedule = BatchSchedule(
        merchant_id=merchant.id,
        service_id=service.id,
        **payload.model_dump(),
    )
    db.add(schedule)
    await commit_or_conflict(db, "An identical batch schedule already exists")
    await db.refresh(schedule)
    return schedule


@router.patch(
    "/services/{service_id}/batch-schedules/{schedule_id}",
    response_model=BatchScheduleOut,
)
async def update_batch_schedule(
    service_id: uuid.UUID,
    schedule_id: uuid.UUID,
    payload: BatchScheduleUpdate,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
) -> BatchSchedule:
    await lock_merchant_policy(merchant, db)
    schedule = await scoped_batch_schedule(service_id, schedule_id, merchant.id, db)
    rows = [schedule]
    if payload.group_ids is not None:
        rows = list(await db.scalars(select(BatchSchedule).where(
            BatchSchedule.merchant_id == merchant.id, BatchSchedule.service_id == service_id,
            BatchSchedule.start_time == schedule.start_time,
            BatchSchedule.end_time == schedule.end_time,
            BatchSchedule.staff_member_id == schedule.staff_member_id,
            BatchSchedule.is_active == schedule.is_active, BatchSchedule.one_off_date.is_(None),
        ).order_by(BatchSchedule.id).with_for_update()))
        if (schedule.id not in payload.group_ids or payload.day_of_week is not None
                or len(rows) != len(payload.group_ids)
                or {row.id for row in rows} != set(payload.group_ids)):
            raise AppError(
                "GROUP_CHANGED",
                "These class days changed. Refresh and choose the group again.", 409,
            )
    now = clock()
    teacher_id = (payload.staff_member_id if "staff_member_id" in payload.model_fields_set
                  else schedule.staff_member_id)
    await validate_staff_ids([teacher_id] if teacher_id else [], merchant.id, db)
    counts = await scheduled_students(db, merchant.id, [row.id for row in rows],
                                     business_date(merchant, now))
    for row in rows:
        await require_editable_template(db, row, merchant, now)
        merged = BatchScheduleCreate(
            staff_member_id=teacher_id,
            day_of_week=(
                payload.day_of_week if payload.day_of_week is not None else row.day_of_week
            ),
            start_time=payload.start_time or row.start_time,
            end_time=payload.end_time or row.end_time,
            max_capacity=payload.max_capacity or row.max_capacity,
            is_active=payload.is_active if payload.is_active is not None else row.is_active,
        )
        count = counts.get(row.id, 0)
        if count and (not merged.is_active or merged.max_capacity < count):
            raise AppError("STUDENTS_ENROLLED",
                           f"{count} students are in this batch. Move them to another batch first.",
                           409)
        moved = any(getattr(merged, field) != getattr(row, field)
                    for field in ("day_of_week", "start_time", "end_time", "staff_member_id"))
        if count and moved and not payload.confirmed_student_move:
            raise AppError("CONFIRM_MOVE",
                           f"{count} students are in this batch. They will move with it.", 409)
        for key, value in merged.model_dump().items():
            setattr(row, key, value)
    await commit_or_conflict(db, "An identical batch schedule already exists")
    await db.refresh(schedule)
    return schedule


@router.delete(
    "/services/{service_id}/batch-schedules/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_batch_schedule(
    service_id: uuid.UUID,
    schedule_id: uuid.UUID,
    merchant: CurrentMerchant,
    db: DatabaseSession,
    clock: CurrentClock,
) -> Response:
    await lock_merchant_policy(merchant, db)
    schedule = await scoped_batch_schedule(service_id, schedule_id, merchant.id, db)
    await require_editable_template(db, schedule, merchant, clock())
    count = (await scheduled_students(db, merchant.id, [schedule.id],
                                      business_date(merchant, clock()))).get(schedule.id, 0)
    if count:
        raise AppError("STUDENTS_ENROLLED",
                       f"{count} students are in this batch. Move them to another batch first.",
                       409)
    schedule.is_active = False
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def require_editable_template(db, schedule, merchant, now):
    from zoneinfo import ZoneInfo

    from app.services.availability_service import occupying_booking

    if schedule.one_off_date is not None:
        raise AppError("USE_EXCEPTION", "Edit dated sessions through their exception preview", 409)
    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    exception = await db.scalar(select(ScheduleException.id).where(
        ScheduleException.merchant_id == merchant.id,
        ScheduleException.batch_schedule_id == schedule.id,
        ScheduleException.booking_date >= today, ScheduleException.is_active.is_(True),
    ).limit(1))
    if exception is not None:
        raise AppError("USE_EXCEPTION", "Edit or remove the upcoming exception first", 409)
    existing = await db.scalar(select(Booking.id).where(
        Booking.merchant_id == merchant.id, Booking.batch_schedule_id == schedule.id,
        Booking.booking_date >= today, occupying_booking(now),
    ).limit(1))
    if existing is not None:
        raise AppError(
            "USE_EXCEPTION",
            "Upcoming bookings exist. Use a one-off change and review cancellations.",
            409,
        )


async def scheduled_students(db, merchant_id, schedule_ids, today):
    if not schedule_ids:
        return {}
    rows = await db.execute(select(
        PlanBatch.batch_schedule_id, func.count(func.distinct(PlanBatch.client_plan_id)),
    ).join(ClientPlan, and_(
        ClientPlan.id == PlanBatch.client_plan_id, ClientPlan.merchant_id == PlanBatch.merchant_id,
    )).where(
        PlanBatch.merchant_id == merchant_id, PlanBatch.batch_schedule_id.in_(schedule_ids),
        or_(PlanBatch.to_date.is_(None), PlanBatch.to_date >= today),
        ClientPlan.status.in_(("ACTIVE", "ENDED")),
    ).group_by(PlanBatch.batch_schedule_id))
    return dict(rows.all())
