"""Shared transactional reschedule validation for customer and owner actions."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import BatchSchedule, Booking
from app.models.enums import BookingMode
from app.services.availability_service import (
    local_datetime,
    occupying_booking,
    operating_hour_for,
    sunday_weekday,
)
from app.services.booking_service import appointment_resource


async def move_booking(db, booking, service, merchant, payload, now_utc):
    if not service.is_active:
        raise HTTPException(status_code=409, detail="This service is not accepting new times")
    new_start = local_datetime(payload.new_booking_date, payload.new_start_time, merchant.timezone)
    if new_start <= now_utc:
        raise HTTPException(status_code=400, detail="Choose a future booking time")

    if service.booking_mode == BookingMode.BATCH:
        schedule = await db.scalar(
            select(BatchSchedule)
            .where(
                BatchSchedule.service_id == service.id,
                BatchSchedule.merchant_id == merchant.id,
                BatchSchedule.day_of_week == sunday_weekday(payload.new_booking_date),
                BatchSchedule.start_time == payload.new_start_time,
                BatchSchedule.is_active.is_(True),
            )
            .with_for_update()
        )
        if schedule is None:
            raise HTTPException(status_code=400, detail="Choose an available class time")
        count = await db.scalar(
            select(func.count(Booking.id)).where(
                Booking.batch_schedule_id == schedule.id,
                Booking.booking_date == payload.new_booking_date,
                Booking.id != booking.id,
                occupying_booking(now_utc),
            )
        )
        if int(count or 0) >= schedule.max_capacity:
            raise HTTPException(status_code=409, detail="This class is full")
        booking.batch_schedule_id = schedule.id
        booking.end_time = schedule.end_time
    else:
        duration = (
            timedelta(minutes=service.duration_minutes)
            if service.booking_mode == BookingMode.APPOINTMENT and service.duration_minutes
            else datetime.combine(booking.booking_date, booking.end_time)
            - datetime.combine(booking.booking_date, booking.start_time)
        )
        new_end = new_start + duration
        if duration <= timedelta(0) or new_end.date() != payload.new_booking_date:
            raise HTTPException(status_code=400, detail="Choose a time that fits on one day")
        hours = await operating_hour_for(db, merchant.id, payload.new_booking_date)
        if hours is None or hours.is_closed or hours.open_time is None or hours.close_time is None:
            raise HTTPException(status_code=409, detail="The business is closed at that time")
        if payload.new_start_time < hours.open_time or new_end.time() > hours.close_time:
            raise HTTPException(status_code=409, detail="Choose a time within business hours")
        if service.booking_mode == BookingMode.APPOINTMENT:
            if service.duration_minutes is None or service.duration_minutes <= 0:
                raise HTTPException(
                    status_code=409, detail="This service has no valid appointment duration"
                )
            opening = local_datetime(payload.new_booking_date, hours.open_time, merchant.timezone)
            elapsed = int((new_start - opening).total_seconds() // 60)
            if elapsed < 0 or elapsed % service.duration_minutes != 0:
                raise HTTPException(status_code=409, detail="Choose an available appointment time")
            booking.staff_member_id = await appointment_resource(
                db,
                merchant=merchant,
                service=service,
                requested_staff_id=booking.staff_member_id,
                booking_date=payload.new_booking_date,
                start_time=payload.new_start_time,
                end_time=new_end.time(),
                now_utc=now_utc,
                exclude_booking_id=booking.id,
            )
        elif new_start < now_utc.astimezone(ZoneInfo(merchant.timezone)) + timedelta(
            hours=service.prep_lead_time_hours or 0
        ):
            raise HTTPException(status_code=409, detail="This order needs more preparation time")
        booking.end_time = new_end.time().replace(tzinfo=None)

    booking.booking_date = payload.new_booking_date
    booking.start_time = payload.new_start_time
    return new_start
