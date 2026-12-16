"""Six owner-facing MVP choices, retaining the existing database business types."""

from app.models.enums import BusinessType

VERTICAL_TYPES = {
    "SALON": BusinessType.SALON,
    "BRIDAL_STUDIO": BusinessType.SALON,
    "NAIL_STUDIO": BusinessType.SALON,
    "YOGA_DANCE": BusinessType.FITNESS,
    "BEAUTY_CLINIC": BusinessType.CLINIC,
    "HEALTH_WELLNESS": BusinessType.CLINIC,
}
