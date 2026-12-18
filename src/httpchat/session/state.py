"""Session state manager and smart cookie/token carry-over detector."""

from __future__ import annotations

import json
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from httpchat.models import CookieEntry, PersistentHeader, ResponseMessage, SessionState

_BEARER_TOKEN_KEYS = ("access_token", "token", "id_token", "jwt")
_EXTRA_VAR_KEYS = ("csrf_token", "api_key")


class CarryOverSuggestions(BaseModel):
    """Auth cookies and tokens detected in an HTTP response ready to pin."""

    cookies: list[CookieEntry] = Field(default_factory=list)
    bearer_token: str | None = None
    variables: dict[str, str] = Field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        """Return True when no carry-over items were detected."""
        return not (self.cookies or self.bearer_token or self.variables)

    def summary(self) -> str:
        """Return a short human-readable summary of detected carry-over items."""
        parts: list[str] = []
        if self.cookies:
            names = ", ".join(c.name for c in self.cookies)
            parts.append(f"Cookie: {names}")
        if self.bearer_token:
            parts.append("Authorization: Bearer …")
        for key in self.variables:
            parts.append(f"Var: {key}")
        return " | ".join(parts)


class SessionStateManager:
    """High-level operations on a SessionState jar."""

    def __init__(self, state: SessionState | None = None) -> None:
        self.state = state or SessionState()

    def add_or_update_cookie(self, cookie: CookieEntry) -> None:
        """Insert or update a cookie matching (domain, name, path)."""
        target_domain = cookie.domain.lstrip(".").lower()
        for idx, existing in enumerate(self.state.cookies):
            if (
                existing.domain.lstrip(".").lower() == target_domain
                and existing.name == cookie.name
                and existing.path == cookie.path
            ):
                self.state.cookies[idx] = cookie
                return
        self.state.cookies.append(cookie)

    def toggle_cookie(self, index: int) -> bool:
        """Toggle a cookie's enabled state and return the new flag."""
        cookie = self.state.cookies[index]
        cookie.enabled = not cookie.enabled
        return cookie.enabled

    def delete_cookie(self, index: int) -> None:
        """Remove a cookie by index."""
        del self.state.cookies[index]

    def clear_cookies(self) -> None:
        """Remove all cookies from session state."""
        self.state.cookies.clear()

    def set_header(self, name: str, value: str, enabled: bool = True) -> None:
        """Create or update a persistent header (case-insensitive key match)."""
        cleaned = name.strip()
        for existing_key in list(self.state.persistent_headers):
            if existing_key.lower() == cleaned.lower() and existing_key != cleaned:
                del self.state.persistent_headers[existing_key]
        self.state.persistent_headers[cleaned] = PersistentHeader(value=value, enabled=enabled)

    def toggle_header(self, name: str) -> bool:
        """Toggle a persistent header's enabled flag."""
        header = self.state.persistent_headers[name]
        header.enabled = not header.enabled
        return header.enabled

    def delete_header(self, name: str) -> None:
        """Remove a persistent header."""
        self.state.persistent_headers.pop(name, None)

    def set_variable(self, name: str, value: str) -> None:
        """Set a session template variable."""
        self.state.variables[name.strip()] = value

    def delete_variable(self, name: str) -> None:
        """Delete a session template variable."""
        self.state.variables.pop(name, None)

    def replace_state(self, new_state: SessionState) -> None:
        """Replace current cookies, headers, and variables from a snapshot."""
        self.state.cookies = [c.model_copy() for c in new_state.cookies]
        self.state.persistent_headers = {
            k: v.model_copy() for k, v in new_state.persistent_headers.items()
        }
        self.state.variables = dict(new_state.variables)


def parse_set_cookie(line: str, request_url: str) -> CookieEntry | None:
    """Parse a single Set-Cookie header line into a CookieEntry."""
    segments = [seg.strip() for seg in line.split(";") if seg.strip()]
    if not segments or "=" not in segments[0]:
        return None

    name, value = segments[0].split("=", 1)
    name = name.strip()
    if not name:
        return None

    parsed_url = urlparse(request_url)
    domain = parsed_url.hostname or "localhost"
    path = "/"
    expires: str | None = None
    http_only = False
    secure = False

    for attr in segments[1:]:
        lower = attr.lower()
        if lower == "httponly":
            http_only = True
        elif lower == "secure":
            secure = True
        elif "=" in attr:
            akey, aval = attr.split("=", 1)
            akey_l = akey.strip().lower()
            aval_s = aval.strip()
            if akey_l == "domain" and aval_s:
                domain = aval_s.lstrip(".")
            elif akey_l == "path" and aval_s:
                path = aval_s
            elif akey_l == "expires" and aval_s:
                expires = aval_s

    return CookieEntry(
        domain=domain,
        name=name,
        value=value.strip(),
        path=path,
        expires=expires,
        http_only=http_only,
        secure=secure,
        enabled=True,
    )


def _extract_json_tokens(
    payload: object,
    depth: int = 0,
) -> tuple[str | None, dict[str, str]]:
    bearer: str | None = None
    found_vars: dict[str, str] = {}
    if not isinstance(payload, dict) or depth > 2:
        return bearer, found_vars

    lowered = {str(k).lower(): v for k, v in payload.items()}
    for key in _BEARER_TOKEN_KEYS:
        val = lowered.get(key)
        if isinstance(val, str) and val.strip():
            bearer = val.strip()
            break

    for key in _EXTRA_VAR_KEYS:
        val = lowered.get(key)
        if isinstance(val, str) and val.strip():
            found_vars[key] = val.strip()

    for nested_key in ("data", "auth", "result"):
        nested = lowered.get(nested_key)
        if isinstance(nested, dict):
            sub_bearer, sub_vars = _extract_json_tokens(nested, depth + 1)
            if bearer is None and sub_bearer is not None:
                bearer = sub_bearer
            for k, v in sub_vars.items():
                found_vars.setdefault(k, v)

    return bearer, found_vars


def detect_carryover(response: ResponseMessage, request_url: str) -> CarryOverSuggestions:
    """Inspect a ResponseMessage for Set-Cookie headers and JSON auth tokens."""
    cookies: list[CookieEntry] = []
    for k, v in response.headers.items():
        if k.lower() == "set-cookie":
            for line in v.splitlines():
                cookie = parse_set_cookie(line, request_url)
                if cookie is not None:
                    cookies.append(cookie)

    bearer_token: str | None = None
    found_vars: dict[str, str] = {}
    if response.body.strip().startswith("{"):
        try:
            parsed = json.loads(response.body)
            bearer_token, found_vars = _extract_json_tokens(parsed)
        except json.JSONDecodeError:
            pass

    return CarryOverSuggestions(
        cookies=cookies,
        bearer_token=bearer_token,
        variables=found_vars,
    )


def apply_carryover(
    manager: SessionStateManager,
    suggestions: CarryOverSuggestions,
) -> list[str]:
    """Pin detected cookies, Bearer token, and variables into SessionStateManager."""
    applied: list[str] = []
    for cookie in suggestions.cookies:
        manager.add_or_update_cookie(cookie)
        applied.append(f"cookie {cookie.name}")

    if suggestions.bearer_token:
        manager.set_header("Authorization", f"Bearer {suggestions.bearer_token}", enabled=True)
        applied.append("Authorization: Bearer")

    for var_name, var_val in suggestions.variables.items():
        manager.set_variable(var_name, var_val)
        applied.append(f"var {var_name}")

    return applied
