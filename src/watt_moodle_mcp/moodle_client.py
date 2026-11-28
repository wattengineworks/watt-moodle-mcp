"""Moodle REST web-service client with a hard-coded function allowlist."""

from __future__ import annotations

from typing import Any, Mapping, Protocol
from urllib.parse import urlencode

import httpx

# Every Moodle function this server may call. Each episode adds to this set (and to the
# Moodle external service). Anything else is refused before any network call.
ALLOWED_FUNCTIONS = frozenset({
    "core_webservice_get_site_info",
    "core_course_get_categories",
    "core_course_create_categories",
    "core_course_get_courses_by_field",
    "core_course_create_courses",
})
WRITE_FUNCTIONS = frozenset({"core_course_create_categories", "core_course_create_courses"})

ERROR_HINTS = {
    "invalidtoken": "Moodle rejected the token. Check moodle_token in config.toml.",
    "accessexception": "The web-service user lacks a permission, or the function is not in the 'Watt MCP' service.",
    "webservicesnotenabled": "Web services are disabled on this Moodle site (Site administration > Advanced features).",
    "servicerequireslogin": "The token's user cannot use the 'Watt MCP' service. Check authorised users.",
    "nopermissions": "The web-service user is missing a Moodle capability for this action.",
}


class MoodleError(Exception):
    """A Moodle or network error. Message is safe to show (token redacted)."""

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


class NotAllowedError(MoodleError):
    """The function is not on this server's allowlist (a programming error)."""


class MoodleAPI(Protocol):
    def call(self, function: str, params: Mapping[str, Any] | None = None) -> Any: ...


def flatten_params(params: Mapping[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    """{'courses': [{'fullname': 'X'}]} -> [('courses[0][fullname]', 'X')] (Moodle REST format)."""
    out: list[tuple[str, str]] = []
    for key, value in params.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if value is None:
            continue
        if isinstance(value, Mapping):
            out.extend(flatten_params(value, name))
        elif isinstance(value, (list, tuple)):
            out.extend(flatten_params({str(i): v for i, v in enumerate(value)}, name))
        elif isinstance(value, bool):
            out.append((name, "1" if value else "0"))
        else:
            out.append((name, str(value)))
    return out


class MoodleClient:
    def __init__(self, url: str, token: str, *, timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None):
        self._endpoint = url.rstrip("/") + "/webservice/rest/server.php"
        self._token = token
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def _redact(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    def call(self, function: str, params: Mapping[str, Any] | None = None) -> Any:
        if function not in ALLOWED_FUNCTIONS:
            raise NotAllowedError(f"{function} is not on this server's allowlist", code="notallowed")
        data = [("wstoken", self._token), ("wsfunction", function), ("moodlewsrestformat", "json")]
        data += flatten_params(params or {})
        attempts = 1 if function in WRITE_FUNCTIONS else 3
        last: Exception | None = None
        for _ in range(attempts):
            try:
                resp = self._http.post(
                    self._endpoint,
                    content=urlencode(data),
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                break
            except httpx.TransportError as e:
                last = e
        else:
            raise MoodleError(f"Could not reach Moodle: {self._redact(str(last))}", code="network")

        if resp.status_code >= 400:
            raise MoodleError(f"Moodle returned HTTP {resp.status_code}", code=f"http{resp.status_code}")
        try:
            body = resp.json()
        except ValueError:
            raise MoodleError("Moodle returned something that is not JSON. Is moodle_url correct?", code="badjson") from None
        if isinstance(body, dict) and "exception" in body:
            code = str(body.get("errorcode", ""))
            message = self._redact(str(body.get("message", "")))
            hint = ERROR_HINTS.get(code)
            raise MoodleError(f"{hint} (Moodle: {message})" if hint else f"Moodle error {code}: {message}", code=code)
        return body
