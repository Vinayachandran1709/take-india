"""Test-runner-only allowlists: no SQL, exception messages, URLs or payloads."""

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
