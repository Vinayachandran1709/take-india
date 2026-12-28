import re
from pathlib import Path

from app.core.verticals import VERTICAL_TYPES, is_clinic


def test_dashboard_and_backend_offer_the_same_business_choices():
    root = Path(__file__).resolve().parents[2]
    path = root / "dashboard/src/lib/business-types.ts"
    keys = set(re.findall(r"^  ([A-Z_]+): \{ label:", path.read_text("utf-8"), re.MULTILINE))
    assert keys == set(VERTICAL_TYPES) and len(keys) == 11


def test_health_privacy_applies_to_only_the_two_clinic_types():
    from types import SimpleNamespace

    assert {key for key in VERTICAL_TYPES if is_clinic(SimpleNamespace(business_vertical=key))} == {
        "BEAUTY_CLINIC", "HEALTH_WELLNESS",
    }



def test_all_eleven_verticals_show_the_approved_working_words_and_start_mode():
    root = Path(__file__).resolve().parents[2]
    words = re.findall(
        r"^  ([A-Z_]+): \{ label: '([^']+)', bookings: '([^']+)', clients: '([^']+)', "
        r"start: '([^']+)' \},",
        (root / "dashboard/src/lib/business-types.ts").read_text("utf-8"), re.MULTILINE,
    )
    actual = {
        key: (label, bookings, clients, mode) for key, label, bookings, clients, mode in words
    }
    assert actual == {
        "SALON": ("Salon", "Bookings", "Clients", "APPOINTMENT"),
        "NAIL_STUDIO": ("Nail studio", "Bookings", "Clients", "APPOINTMENT"),
        "BRIDAL_STUDIO": ("Bridal studio", "Bookings", "Clients", "APPOINTMENT"),
        "BEAUTY_CLINIC": ("Beauty clinic", "Visits", "Clients", "APPOINTMENT"),
        "HEALTH_WELLNESS": ("Health and wellness clinic", "Visits", "Clients", "APPOINTMENT"),
        "YOGA_DANCE": ("Yoga or dance studio", "Classes", "Students", "BATCH"),
        "EDUCATION": ("Tuition or music classes", "Classes", "Students", "BATCH"),
        "GYM_FITNESS": ("Gym or fitness trainer", "Bookings", "Members", "BATCH"),
        "PET_GROOMING": ("Pet grooming", "Bookings", "Clients", "APPOINTMENT"),
        "REPAIRS": ("Repair service", "Bookings", "Clients", "APPOINTMENT"),
        "PROFESSIONAL": ("Consultant or professional", "Appointments", "Clients", "APPOINTMENT"),
    }
