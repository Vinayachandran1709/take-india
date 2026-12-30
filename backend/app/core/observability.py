"""Minimal error metadata only: no bodies, URLs, users, locals or provider payloads."""

import logging
import re
from pathlib import PurePosixPath

from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)
_capture = None


def scrub_event(event, _hint):
    # An allowlist avoids relying on an ever-growing sensitive-key denylist.
    clean = {key: event[key] for key in ("event_id", "timestamp", "level", "platform")
             if key in event}
    values = []
    for item in event.get("exception", {}).get("values", []):
        kind = item.get("type", "ApplicationError")
        if not isinstance(kind, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", kind):
            kind = "ApplicationError"
        frames = []
        for frame in item.get("stacktrace", {}).get("frames", []):
            frames.append({"filename": PurePosixPath(str(frame.get("filename", "")).replace(
                "\\", "/")).name, "lineno": frame.get("lineno")})
        values.append({"type": kind, "value": "Application error; private details omitted",
                       "stacktrace": {"frames": frames}})
    clean["exception"] = {"values": values}
    return clean


def initialize_error_reporting(settings):
    global _capture
    _capture = None
    if settings.environment not in {"staging", "production"} or not settings.sentry_dsn:
        return
    import sentry_sdk

    try:
        sentry_sdk.init(dsn=settings.sentry_dsn.get_secret_value(),
            environment=settings.environment, release=settings.app_revision or "unversioned",
            server_name="", default_integrations=False, auto_enabling_integrations=False,
            data_collection={"user_info": False, "http_bodies": [],
                "http_headers": {"request": {"mode": "off"}}, "cookies": {"mode": "off"},
                "url_query_params": {"mode": "off"}, "stack_frame_variables": False,
                "frame_context_lines": 0}, max_request_body_size="never",
            max_breadcrumbs=0, traces_sample_rate=0, profiles_sample_rate=0,
            auto_session_tracking=False, before_send=scrub_event)
    except Exception:
        raise RuntimeError("Sentry configuration is invalid") from None
    _capture = sentry_sdk.capture_exception


def report_job_error(error):
    """Send one job problem and wait for it, because the process ends right after."""
    if _capture is None:
        return
    try:
        import sentry_sdk

        _capture(error)
        sentry_sdk.flush(timeout=5)
    except Exception:
        logger.warning("Error reporting unavailable")


class PrivateErrorBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started, complete = False, False

        async def observed(message):
            nonlocal started, complete
            if message["type"] == "http.response.start":
                started = True
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                complete = True
            await send(message)

        try:
            await self.app(scope, receive, observed)
        except Exception as exc:
            # No exception message, request URL, query, body or headers in terminal logs.
            logger.error("Application request failed: %s", type(exc).__name__)
            if _capture is not None:
                try:
                    _capture(exc)
                except Exception:
                    logger.warning("Error reporting unavailable")
            if not started:
                await JSONResponse({"error": {"code": "INTERNAL_ERROR",
                    "message": "Please try again shortly.", "details": {}}}, status_code=500,
                    headers={"Cache-Control": "no-store"})(scope, receive, send)
            elif not complete:
                await send({"type": "http.response.body", "body": b""})
