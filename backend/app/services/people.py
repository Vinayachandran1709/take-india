"""The active-person limit is shared by all paths that edit a household."""

from app.core.exceptions import AppError

MAX_ACTIVE_PEOPLE = 10


def household_has_room(active_count):
    return active_count < MAX_ACTIVE_PEOPLE


def require_household_room(active_count):
    if not household_has_room(active_count):
        raise AppError("PEOPLE_LIMIT", "This client already has ten active people", 409)
