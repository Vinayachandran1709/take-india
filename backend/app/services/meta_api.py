"""One call to Meta for the Release 4 features, and what its answer means for a retry."""

import logging
from dataclasses import dataclass, field

import httpx

VERSION = "v27.0"
FACEBOOK = f"https://graph.facebook.com/{VERSION}"
INSTAGRAM = f"https://graph.instagram.com/{VERSION}"
# Meta did not do the work, and says that it can be tried again.
TEMPORARY = {1, 2, 4, 17, 32, 341, 613, 80002, 80007, 80008, 130429, 131000, 131016, 131056}
TOKEN_ENDED = 190
# Addresses can hold a code or a token, which must not reach a log.
logging.getLogger("httpx").setLevel(logging.WARNING)


@dataclass(frozen=True)
class Answer:
    """outcome: ok, retry (certainly not done), rejected, or unknown (it may be done)."""

    outcome: str
    data: dict = field(default_factory=dict)
    code: int | None = None
    subcode: int | None = None

    @property
    def ok(self):
        return self.outcome == "ok"

    @property
    def token_ended(self):
        return self.code == TOKEN_ENDED

    @property
    def error(self):
        """Short and without any words from Meta, which can hold personal details."""
        if self.code is None:
            return self.outcome
        return f"{self.code}/{self.subcode}" if self.subcode else str(self.code)


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def call(method, url, *, token=None, **request) -> Answer:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.request(method, url, headers=headers, **request)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        return Answer("retry")
    except httpx.HTTPError:
        return Answer("unknown")
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return Answer("unknown" if response.is_success or response.status_code >= 500
                      else "rejected")
    error = data.get("error")
    if response.is_success and not error:
        return Answer("ok", data)
    if not isinstance(error, dict):
        # The Instagram login answers with error_type, code and error_message.
        if response.status_code >= 500:
            return Answer("unknown")
        return Answer("rejected", code=number(data.get("code")))
    code, subcode = number(error.get("code")), number(error.get("error_subcode"))
    temporary = code in TEMPORARY or response.status_code == 429
    return Answer("retry" if temporary else "rejected", code=code, subcode=subcode)
