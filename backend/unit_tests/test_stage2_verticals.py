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
