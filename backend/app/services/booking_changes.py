"""Shared transactional reschedule validation for customer and owner actions."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select

from app.core.exceptions import AppError
from app.models import BatchSchedule, ClientPlan, StaffMember
from app.models.enums import BookingMode
from app.services.appointments import saved_appointment_staff
from app.services.availability_service import (
    class_seat_counts,
    local_datetime,
    occupied_demo_seats,
    operating_hour_for,
)
from app.services.booking_rules import (
    booking_rules,
    require_appointment_notice,
    require_booking_window,
)
from app.services.booking_service import appointment_resource
from app.services.plans import require_plan_covers
from app.services.schedule_exceptions import (
    class_schedules,
    exceptions_for,
    require_open_day,
    resolve_session,
    teacher_is_free,
)
from app.services.working_hours import fitting_window, on_slot_grid, staff_works


async def move_booking(db, booking, service, merchant, payload, now_utc, *, customer: bool):
    if not service.is_active:
        raise HTTPException(status_code=409, detail="This service is not accepting new times")
    new_start = local_datetime(payload.new_booking_date, payload.new_start_time, merchant.timezone)
    if new_start <= now_utc:
        raise HTTPException(status_code=400, detail="Choose a future booking time")
    if customer:
        require_booking_window(merchant, payload.new_booking_date, now_utc)
        if service.booking_mode == BookingMode.APPOINTMENT:
            require_appointment_notice(merchant, new_start, now_utc)
    await require_open_day(db, merchant.id, payload.new_booking_date)

    batch_id, staff_id = booking.batch_schedule_id, booking.staff_member_id
    if service.booking_mode == BookingMode.BATCH:
        exceptions = await exceptions_for(db, merchant.id, payload.new_booking_date)
        options = [
            session
            for item in await class_schedules(
                db,
                merchant.id,
                service.id,
                payload.new_booking_date,
            )
            if (session := resolve_session(item, payload.new_booking_date, exceptions)) is not None
            and session.start_time == payload.new_start_time
            and (payload.new_batch_schedule_id is None or item.id == payload.new_batch_schedule_id)
        ]
        if len(options) != 1:
            raise HTTPException(status_code=400, detail="Choose an available class session")
        chosen = options[0]
        schedule = await db.scalar(
            select(BatchSchedule)
            .where(
                BatchSchedule.service_id == service.id,
                BatchSchedule.merchant_id == merchant.id,
                BatchSchedule.id == chosen.id,
                BatchSchedule.is_active.is_(True),
            )
            .with_for_update()
        )
        if schedule is None:
            raise HTTPException(status_code=400, detail="Choose an available class time")
        if chosen.staff_member_id is not None:
            teacher = await db.scalar(
                select(StaffMember)
                .where(
                    StaffMember.id == chosen.staff_member_id,
                    StaffMember.merchant_id == merchant.id,
                    StaffMember.is_active.is_(True),
                )
                .with_for_update()
            )
            if teacher is None or not staff_works(
                teacher, payload.new_booking_date, chosen.start_time, chosen.end_time
            ) or not await teacher_is_free(
                db,
                merchant.id,
                payload.new_booking_date,
                chosen,
                now_utc,
                exclude_booking_id=booking.id,
            ):
                raise HTTPException(status_code=409, detail="The teacher is unavailable")
        counts = await class_seat_counts(
            db, merchant.id, [schedule.id], payload.new_booking_date, now_utc,
            exclude_booking_id=booking.id,
        )
        if counts[schedule.id][0] + getattr(booking, "seats", 1) > chosen.max_capacity:
            raise HTTPException(status_code=409, detail="This class is full")
        if getattr(booking, "is_demo", False) and not getattr(service, "is_free_demo", False):
            limit = getattr(service, "demo_seats_per_session", None)
            taken = await occupied_demo_seats(
                db, merchant.id, schedule.id, payload.new_booking_date, now_utc,
                exclude_id=booking.id,
            )
            if not limit or taken >= limit:
                raise HTTPException(
                    status_code=409, detail="This class has no free trial seats left"
                )
        batch_id, end_time, staff_id = schedule.id, chosen.end_time, chosen.staff_member_id
    else:
        minutes = getattr(booking, "duration_minutes", None) or service.duration_minutes
        duration = (
            timedelta(minutes=minutes)
            if service.booking_mode == BookingMode.APPOINTMENT and minutes
            else datetime.combine(booking.booking_date, booking.end_time)
            - datetime.combine(booking.booking_date, booking.start_time)
        )
        new_end = new_start + duration
        if duration <= timedelta(0) or new_end.date() != payload.new_booking_date:
            raise HTTPException(status_code=400, detail="Choose a time that fits on one day")
        hours = await operating_hour_for(db, merchant.id, payload.new_booking_date)
        window = fitting_window(hours, payload.new_start_time, new_end.time())
        if window is None:
            raise HTTPException(status_code=409, detail="Choose a time within business hours")
        if service.booking_mode == BookingMode.APPOINTMENT:
            if minutes is None or minutes <= 0:
                raise HTTPException(
                    status_code=409, detail="This service has no valid appointment duration"
                )
            if not on_slot_grid(
                window[0], payload.new_start_time, booking_rules(merchant).slot_interval_minutes,
            ):
                raise HTTPException(status_code=409, detail="Choose an available appointment time")
            staff_id = await appointment_resource(
                db,
                merchant=merchant,
                service=service,
                requested_staff_id=None
                if getattr(booking, "staff_requested", None) is False
                else booking.staff_member_id,
                booking_date=payload.new_booking_date,
                start_time=payload.new_start_time,
                end_time=new_end.time(),
                now_utc=now_utc,
                exclude_booking_id=booking.id,
                permitted_staff=await saved_appointment_staff(db, booking),
                buffer_minutes=getattr(booking, "buffer_minutes", 0) or 0,
            )
        elif new_start < now_utc.astimezone(ZoneInfo(merchant.timezone)) + timedelta(
            hours=service.prep_lead_time_hours or 0
        ):
            raise HTTPException(status_code=409, detail="This order needs more preparation time")
        end_time = new_end.time().replace(tzinfo=None)

    if booking.client_plan_id:
        plan = await db.scalar(select(ClientPlan).where(
            ClientPlan.id == booking.client_plan_id, ClientPlan.merchant_id == merchant.id,
            ClientPlan.customer_id == booking.customer_id,
        ).with_for_update())
        if plan is None:
            raise AppError("PLAN_UNAVAILABLE", "This plan cannot be used for this service", 409)
        proposed = SimpleNamespace(
            service_id=service.id, batch_schedule_id=batch_id,
            booking_date=payload.new_booking_date,
        )
        await require_plan_covers(
            db, plan, merchant, proposed, now_utc, exclude_booking_id=booking.id,
        )
    booking.batch_schedule_id = batch_id
    booking.end_time = end_time
    booking.staff_member_id = staff_id
    booking.booking_date = payload.new_booking_date
    booking.start_time = payload.new_start_time
    return new_start
