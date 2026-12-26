"""Plain-text formats shared by booking alerts and drafts."""

from decimal import Decimal
from urllib.parse import quote

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def when_text(day, start):
    return (f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}, "
            f"{start.hour % 12 or 12}:{start.minute:02d} {'AM' if start.hour < 12 else 'PM'}")


def rupee_text(amount):
    value = Decimal(str(amount))
    whole, paise = f"{abs(value):.2f}".split(".")
    groups = [whole[-3:]]
    rest = whole[:-3]
    while rest:
        groups.append(rest[-2:])
        rest = rest[:-2]
    return ("-" if value < 0 else "") + "₹" + ",".join(reversed(groups)) + (
        f".{paise}" if paise != "00" else ""
    )


def first_name(name):
    return next(iter(str(name).split()), "")[:40]


def one_line(value, limit=200):
    return " ".join(str(value).split())[:limit]


def wa_link(phone, text):
    digits = "".join(char for char in phone if char in "0123456789")
    return f"https://wa.me/{digits}?text={quote(text, safe='')}"


def service_words(merchant, title):
    return ("visit" if getattr(merchant, "business_vertical", None)
            in {"BEAUTY_CLINIC", "HEALTH_WELLNESS"} else title)
