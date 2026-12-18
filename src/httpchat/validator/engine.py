"""Real-time URL, header, JSON, file, and protocol pre-flight validator."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel, Field

from httpchat.models import BodyMode, RequestBody

# RFC 7230 Section 3.2.6 token characters
_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_VAR_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")


class ValidationIssue(BaseModel):
    """Single validation error or warning detected before sending a request."""

    severity: Literal["error", "warning"]
    field: str
    message: str
    line: int | None = None
    column: int | None = None


class ValidationResult(BaseModel):
    """Aggregated result of validating an outgoing HTTP request."""

    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """Return True when no blocking errors were found."""
        return not any(issue.severity == "error" for issue in self.issues)

    @property
    def errors(self) -> list[ValidationIssue]:
        """Return only blocking validation errors."""
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        """Return only non-blocking protocol/style warnings."""
        return [issue for issue in self.issues if issue.severity == "warning"]


def _interpolate_vars(text: str, variables: Mapping[str, str]) -> str:
    if not variables or "{{" not in text:
        return text

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return variables.get(key, match.group(0))

    return _VAR_PLACEHOLDER_RE.sub(_replace, text)


def _find_unresolved_vars(text: str) -> list[str]:
    return [m.group(1) for m in _VAR_PLACEHOLDER_RE.finditer(text)]


def _normalize_headers(
    headers: Mapping[str, str] | Sequence[tuple[str, str]],
) -> list[tuple[str, str]]:
    if isinstance(headers, Mapping):
        return list(headers.items())
    return list(headers)


def _validate_url(
    raw_url: str,
    base_url: str,
    variables: Mapping[str, str],
    issues: list[ValidationIssue],
) -> None:
    resolved_base = _interpolate_vars(base_url.strip(), variables)
    resolved_url = _interpolate_vars(raw_url.strip(), variables)

    for var_name in _find_unresolved_vars(resolved_url):
        issues.append(
            ValidationIssue(
                severity="warning",
                field="url",
                message=f"Unresolved template variable '{{{{{var_name}}}}}' in URL.",
            )
        )

    if not resolved_url and not resolved_base:
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message="Request URL cannot be empty.",
            )
        )
        return

    if any(ch.isspace() for ch in resolved_url):
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message="URL must not contain whitespace.",
            )
        )
        return

    target = resolved_url
    if resolved_base and not re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://", resolved_url):
        base_for_join = resolved_base if resolved_base.endswith("/") else f"{resolved_base}/"
        if resolved_url.startswith("/"):
            parsed_base = urlparse(resolved_base)
            if parsed_base.scheme and parsed_base.netloc:
                target = f"{parsed_base.scheme}://{parsed_base.netloc}{resolved_url}"
            else:
                target = urljoin(base_for_join, resolved_url)
        else:
            target = urljoin(base_for_join, resolved_url)

    parsed = urlparse(target)
    if not parsed.scheme:
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message="URL is missing scheme (expected http:// or https://).",
            )
        )
        return

    if parsed.scheme.lower() not in {"http", "https"}:
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message=f"Unsupported URL scheme '{parsed.scheme}'; expected http or https.",
            )
        )
        return

    if not parsed.netloc or not parsed.hostname:
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message="URL is missing a host name.",
            )
        )
        return

    try:
        port = parsed.port
    except ValueError:
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message="URL contains an invalid port number.",
            )
        )
        return

    if port is not None and not (1 <= port <= 65535):
        issues.append(
            ValidationIssue(
                severity="error",
                field="url",
                message=f"Port {port} is out of valid range (1-65535).",
            )
        )


def _validate_headers(
    header_items: list[tuple[str, str]],
    variables: Mapping[str, str],
    issues: list[ValidationIssue],
) -> dict[str, str]:
    seen_lower: dict[str, str] = {}
    for name, value in header_items:
        if not name:
            issues.append(
                ValidationIssue(
                    severity="error",
                    field="headers",
                    message="Header name cannot be empty.",
                )
            )
            continue

        if "\r" in name or "\n" in name or "\x00" in name:
            issues.append(
                ValidationIssue(
                    severity="error",
                    field="headers",
                    message=f"Header name {name!r} contains illegal CR/LF or NUL characters.",
                )
            )
            continue

        if not _HEADER_NAME_RE.match(name):
            issues.append(
                ValidationIssue(
                    severity="error",
                    field="headers",
                    message=f"Header name '{name}' is not a valid RFC 7230 token.",
                )
            )

        if "\r" in value or "\n" in value or "\x00" in value:
            issues.append(
                ValidationIssue(
                    severity="error",
                    field="headers",
                    message=f"Header '{name}' value contains illegal CR/LF or NUL characters.",
                )
            )

        resolved_val = _interpolate_vars(value, variables)
        for var_name in _find_unresolved_vars(resolved_val):
            issues.append(
                ValidationIssue(
                    severity="warning",
                    field="headers",
                    message=f"Unresolved variable '{{{{{var_name}}}}}' in header '{name}'.",
                )
            )

        lower = name.lower()
        if lower in seen_lower:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    field="headers",
                    message=f"Duplicate header '{name}' (case-insensitive).",
                )
            )
        seen_lower[lower] = resolved_val

    return seen_lower


def _check_readable_file(path_str: str | None, field: str, issues: list[ValidationIssue]) -> None:
    if not path_str or not path_str.strip():
        issues.append(
            ValidationIssue(
                severity="error",
                field=field,
                message="File path is required for this body mode.",
            )
        )
        return
    path = Path(path_str).expanduser()
    if not path.exists():
        issues.append(
            ValidationIssue(
                severity="error",
                field=field,
                message=f"File not found: '{path_str}'.",
            )
        )
        return
    if not path.is_file():
        issues.append(
            ValidationIssue(
                severity="error",
                field=field,
                message=f"Path is not a regular file: '{path_str}'.",
            )
        )
        return
    if not os.access(path, os.R_OK):
        issues.append(
            ValidationIssue(
                severity="error",
                field=field,
                message=f"File is not readable: '{path_str}'.",
            )
        )


def _validate_body_and_protocol(
    method: str,
    body: RequestBody,
    headers_lower: dict[str, str],
    variables: Mapping[str, str],
    issues: list[ValidationIssue],
) -> None:
    upper_method = method.strip().upper()
    content_type = headers_lower.get("content-type", "").lower().split(";")[0].strip()

    has_text_body = body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW} and bool(body.content)
    has_file_body = (body.mode == BodyMode.BINARY and bool(body.file_path)) or (
        body.mode == BodyMode.MULTIPART and bool(body.parts)
    )
    has_body = has_text_body or has_file_body

    # Protocol warning: body on GET / HEAD
    if upper_method in {"GET", "HEAD"} and has_body:
        issues.append(
            ValidationIssue(
                severity="warning",
                field="body",
                message=f"Sending a request body with HTTP {upper_method} is discouraged by HTTP.",
            )
        )

    if upper_method in {"GET", "HEAD"} and "content-length" in headers_lower:
        try:
            cl_val = int(headers_lower["content-length"].strip())
            if cl_val > 0 and not has_body:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        field="headers",
                        message=(
                            f"{upper_method} request specifies Content-Length: {cl_val} "
                            "with empty body."
                        ),
                    )
                )
        except ValueError:
            issues.append(
                ValidationIssue(
                    severity="error",
                    field="headers",
                    message="Content-Length header must be a non-negative integer.",
                )
            )

    # Mode-specific checks
    if body.mode == BodyMode.JSON:
        if body.content.strip():
            resolved = _interpolate_vars(body.content, variables)
            try:
                json.loads(resolved)
            except json.JSONDecodeError as exc:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        field="body",
                        message=f"Invalid JSON syntax: {exc.msg}",
                        line=exc.lineno,
                        column=exc.colno,
                    )
                )
        if (
            content_type
            and content_type != "application/json"
            and not content_type.endswith("+json")
        ):
            issues.append(
                ValidationIssue(
                    severity="warning",
                    field="headers",
                    message=(
                        f"Body mode is JSON, but Content-Type is '{content_type}' "
                        "(expected application/json)."
                    ),
                )
            )

    elif body.mode == BodyMode.FORM:
        if content_type and content_type != "application/x-www-form-urlencoded":
            issues.append(
                ValidationIssue(
                    severity="warning",
                    field="headers",
                    message=(
                        f"Body mode is Form URL-Encoded, but Content-Type is '{content_type}'."
                    ),
                )
            )

    elif body.mode == BodyMode.RAW:
        if (
            content_type == "application/json" or content_type.endswith("+json")
        ) and body.content.strip():
            resolved = _interpolate_vars(body.content, variables)
            try:
                json.loads(resolved)
            except json.JSONDecodeError as exc:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        field="body",
                        message=f"Content-Type is JSON, but body has invalid JSON: {exc.msg}",
                        line=exc.lineno,
                        column=exc.colno,
                    )
                )

    elif body.mode == BodyMode.BINARY:
        _check_readable_file(body.file_path, "body", issues)

    elif body.mode == BodyMode.MULTIPART:
        if not body.parts:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    field="body",
                    message="Multipart body has no fields or files attached.",
                )
            )
        for idx, part in enumerate(body.parts, start=1):
            if not part.field_name.strip():
                issues.append(
                    ValidationIssue(
                        severity="error",
                        field="body",
                        message=f"Multipart part #{idx} is missing a field name.",
                    )
                )
            if part.file_path is not None:
                _check_readable_file(part.file_path, "body", issues)

    # Check manual Content-Length against text body size
    if "content-length" in headers_lower and has_text_body:
        try:
            declared = int(headers_lower["content-length"].strip())
            actual = len(_interpolate_vars(body.content, variables).encode("utf-8"))
            if declared < 0:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        field="headers",
                        message="Content-Length cannot be negative.",
                    )
                )
            elif declared != actual:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        field="headers",
                        message=(
                            f"Content-Length ({declared}) does not match body byte size ({actual})."
                        ),
                    )
                )
        except ValueError:
            issues.append(
                ValidationIssue(
                    severity="error",
                    field="headers",
                    message="Content-Length header must be an integer.",
                )
            )


def validate_request(
    method: str,
    url: str,
    headers: Mapping[str, str] | Sequence[tuple[str, str]],
    body: RequestBody,
    base_url: str = "",
    variables: Mapping[str, str] | None = None,
) -> ValidationResult:
    """Validate URL, headers, body syntax, files, and HTTP protocol rules before sending."""
    vars_map = variables or {}
    issues: list[ValidationIssue] = []

    if not method.strip():
        issues.append(
            ValidationIssue(
                severity="error",
                field="method",
                message="HTTP method is required.",
            )
        )

    _validate_url(url, base_url, vars_map, issues)
    header_items = _normalize_headers(headers)
    headers_lower = _validate_headers(header_items, vars_map, issues)
    _validate_body_and_protocol(method, body, headers_lower, vars_map, issues)

    return ValidationResult(issues=issues)
