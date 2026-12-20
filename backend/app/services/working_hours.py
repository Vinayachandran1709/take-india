"""Resolve recurring working windows while preserving inherited schedules."""

from datetime import date, time


def sunday_weekday(day: date) -> int:
    return (day.weekday() + 1) % 7


def parse_windows(windows):
    return [
        (time.fromisoformat(window["start"]), time.fromisoformat(window["end"]))
        for window in windows or ()
    ]


def business_windows(hours) -> list[tuple[time, time]]:
    if hours is None or hours.is_closed or hours.open_time is None or hours.close_time is None:
        return []
    return [
        (hours.open_time, hours.close_time),
        *parse_windows(getattr(hours, "additional_windows", None)),
    ]


def staff_works(staff, day: date, start: time, end: time) -> bool:
    weekly_hours = getattr(staff, "weekly_hours", None) or {}
    windows = weekly_hours.get(str(sunday_weekday(day)))
    return windows is None or any(
        left <= start < end <= right for left, right in parse_windows(windows)
    )


def fitting_window(hours, start: time, end: time) -> tuple[time, time] | None:
    return next(
        ((left, right) for left, right in business_windows(hours) if left <= start < end <= right),
        None,
    )


def on_slot_grid(opening: time, start: time, duration: int) -> bool:
    if start.second or start.microsecond:
        return False
    elapsed = (start.hour - opening.hour) * 60 + start.minute - opening.minute
    return elapsed >= 0 and elapsed % duration == 0
