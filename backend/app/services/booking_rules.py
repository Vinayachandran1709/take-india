"""Shared time limits and overlap rules for listings and booking writes."""

from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from app.core.exceptions import AppError


@dataclass(frozen=True)
class BookingRules:
    slot_interval_minutes: int
    min_notice_minutes: int
    buffer_minutes: int
    booking_window_days: int


def booking_rules(merchant):
    interval = getattr(merchant, "slot_interval_minutes", None)
    notice = getattr(merchant, "min_notice_minutes", None)
    buffer = getattr(merchant, "buffer_minutes", None)
    window = getattr(merchant, "booking_window_days", None)
    return BookingRules(
        interval if interval in {15, 30, 60} else 30,
        notice if notice is not None and 0 <= notice <= 10080 else 60,
        buffer if buffer is not None and 0 <= buffer <= 120 else 0,
        window if window is not None and 1 <= window <= 365 else 90,
    )


def booking_window_end(merchant, now):
    today = now.astimezone(ZoneInfo(merchant.timezone)).date()
    return today + timedelta(days=booking_rules(merchant).booking_window_days)


def require_booking_window(merchant, day, now):
    limit = booking_window_end(merchant, now)
    if day > limit:
        raise AppError(
            "TOO_FAR", f"Bookings are open only up to {limit:%d %b %Y}. "
            "Please choose an earlier date.", 409,
        )


def require_appointment_notice(merchant, start, now):
    if start < now + timedelta(minutes=booking_rules(merchant).min_notice_minutes):
        raise AppError("TOO_SOON", "That time is too soon. Please choose a later time.", 409)


def minutes_since_midnight(value):
    return value.hour * 60 + value.minute + (value.second + value.microsecond / 1e6) / 60


def appointments_overlap(existing, start, end, gap):
    existing_gap = getattr(existing, "buffer_minutes", 0) or 0
    return (
        minutes_since_midnight(existing.start_time) < minutes_since_midnight(end) + gap
        and minutes_since_midnight(existing.end_time) + existing_gap > minutes_since_midnight(start)
    )
