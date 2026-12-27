"""The owner-facing business types and their stored classifications."""

from app.models.enums import BusinessType

VERTICAL_TYPES = {
    "SALON": BusinessType.SALON,
    "BRIDAL_STUDIO": BusinessType.SALON,
    "NAIL_STUDIO": BusinessType.SALON,
    "YOGA_DANCE": BusinessType.FITNESS,
    "BEAUTY_CLINIC": BusinessType.CLINIC,
    "HEALTH_WELLNESS": BusinessType.CLINIC,
    "EDUCATION": BusinessType.ACADEMY,
    "GYM_FITNESS": BusinessType.FITNESS,
    "PET_GROOMING": BusinessType.SALON,
    "REPAIRS": BusinessType.SALON,
    "PROFESSIONAL": BusinessType.SALON,
}


def is_clinic(merchant):
    return getattr(merchant, "business_vertical", None) in {"BEAUTY_CLINIC", "HEALTH_WELLNESS"}
