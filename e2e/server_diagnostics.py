"""Test-runner-only allowlists: no SQL, exception messages, URLs or payloads."""

import re
from pathlib import PurePosixPath

ROUTES = {"/api/v1/onboarding/identity": "onboarding.identity",
          "/api/v1/onboarding/first-service": "onboarding.first-service",
          "/api/v1/onboarding/finish": "onboarding.finish",
          "/api/v1/merchants/me/schedule-exceptions/confirm": "exceptions.confirm"}
CATEGORIES = {"IntegrityError", "DBAPIError", "StatementError", "ProgrammingError",
              "MissingGreenlet", "ValidationError", "TypeError", "ValueError",
              "AttributeError", "RuntimeError", "ArgumentError", "NotNullViolationError",
              "ForeignKeyViolationError", "UniqueViolationError", "CheckViolationError",
              "NameError", "KeyError", "DetachedInstanceError", "InvalidRequestError",
              "OperationalError", "InterfaceError", "DeadlockDetectedError", "AssertionError",
              "ResponseValidationError", "ExceptionGroup"}
STATES = {"23502", "23503", "23505", "23514", "22003", "22P02", "42703", "42P01", "40P01"}
FILES = {"onboarding.py", "services.py", "entities.py", "session_service.py",
         "operations.py", "schedule_exceptions.py", "whatsapp_service.py"}


def safe_exception(exc, route):
    category = type(exc).__name__
    result = {"route": route if route in ROUTES.values() else "other",
              "category": category if category in CATEGORIES else "failure",
              "sqlstate": None, "source": None}
    for candidate in (exc, getattr(exc, "orig", None), getattr(exc, "__cause__", None)):
        state = getattr(candidate, "sqlstate", None)
        if isinstance(state, str) and state in STATES:
            result["sqlstate"] = state
    current = getattr(exc, "__traceback__", None)
    while current is not None:
        name = PurePosixPath(current.tb_frame.f_code.co_filename.replace("\\", "/")).name
        if name in FILES and 0 < current.tb_lineno < 1000000:
            result["source"] = {"file": name, "line": current.tb_lineno}
        current = current.tb_next
    return result


SCHEDULE_CONSTRAINTS = {"uq_batch_schedule_identity"}
SLUG_CONSTRAINTS = {"uq_merchants_slug"}
SCHEDULE_CONFLICT_ROUTES = {
    ("POST", "/api/v1/services/{service_id}/batch-schedules"),
    ("PATCH", "/api/v1/services/{service_id}/batch-schedules/{schedule_id}"),
}


def database_diagnostic(exc, route):
    """Keep only sanitized metadata while waiting for this request's final status."""
    constraint = None
    pending, seen = [exc], set()
    for _ in range(8):
        if not pending:
            break
        candidate = pending.pop()
        if candidate is None or id(candidate) in seen:
            continue
        seen.add(id(candidate))
        value = getattr(candidate, "constraint_name", None)
        if value in SCHEDULE_CONSTRAINTS | SLUG_CONSTRAINTS:
            constraint = value
        pending.extend((getattr(candidate, "orig", None),
                        getattr(candidate, "__cause__", None)))
    return {"diagnostic": safe_exception(exc, route), "constraint": constraint}


def handled_schedule_conflict(value, route_template, method, status):
    """Only a known identity violation actually handled as a schedule HTTP409."""
    return (status == 409 and (method, route_template) in SCHEDULE_CONFLICT_ROUTES
            and value.get("constraint") in SCHEDULE_CONSTRAINTS
            and value.get("diagnostic", {}).get("sqlstate") == "23505")


def conflict_observation(value, route_template, method, status):
    """Static booleans only; never expose a URL, constraint text or exception."""
    return {
        "schedule_conflicts_seen": 1,
        "schedule_known_constraints": int(value.get("constraint") in SCHEDULE_CONSTRAINTS),
        "schedule_conflict_routes": int((method, route_template) in SCHEDULE_CONFLICT_ROUTES),
        "schedule_http409": int(status == 409),
    }


_UUID_PATH = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def schedule_route_template(path, method):
    """Normalize only exact schedule-write paths; never retain dynamic identifiers."""
    if not isinstance(path, str):
        return None
    base = r"/api/v1/services/" + _UUID_PATH + r"/batch-schedules"
    if method == "POST" and re.fullmatch(base, path, re.IGNORECASE):
        return "/api/v1/services/{service_id}/batch-schedules"
    if method == "PATCH" and re.fullmatch(base + "/" + _UUID_PATH, path, re.IGNORECASE):
        return "/api/v1/services/{service_id}/batch-schedules/{schedule_id}"
    return None


def handled_slug_conflict(value, path, method, status):
    """The known public-link uniqueness race is handled only by identity HTTP409."""
    return (path == "/api/v1/onboarding/identity" and method == "POST" and status == 409
            and value.get("constraint") in SLUG_CONSTRAINTS
            and value.get("diagnostic", {}).get("sqlstate") == "23505")
