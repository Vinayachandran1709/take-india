"""Private, token-free iCalendar downloads; all event times are explicit UTC."""

from datetime import UTC

from app.services.availability_service import local_datetime


def escape_text(value):
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(";", r"\;")
        .replace(",", r"\,")
    )


def fold_line(value):
    # RFC5545: fold at no more than 75 octets without splitting a UTF-8 character.
    result, current = [], ""
    for character in value:
        if len((current + character).encode("utf-8")) > 75:
            result.append(current)
            current = " "
        current += character
    return "\r\n".join([*result, current])


def booking_calendar(booking, service, merchant, now):
    def instant(day, at):
        return local_datetime(day, at, merchant.timezone).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//typein//Booking//EN",
        "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:{booking.id}@typein.co",
        f"DTSTAMP:{now.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{instant(booking.booking_date, booking.start_time)}",
        f"DTEND:{instant(booking.booking_date, booking.end_time)}",
        f"SUMMARY:{escape_text(getattr(booking, 'service_title', None) or service.title)} at "
        f"{escape_text(merchant.business_name)}",
        "STATUS:CONFIRMED",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(fold_line(line) for line in lines) + "\r\n"
