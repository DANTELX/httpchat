"""Export RequestMessage instances as POSIX-safe curl commands with optional secret masking."""

from __future__ import annotations

import shlex

from httpchat.models import BodyMode, RequestMessage

SENSITIVE_HEADERS: frozenset[str] = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "proxy-authorization",
        "x-api-key",
        "x-auth-token",
    }
)


def mask_header_value(name: str, value: str) -> str:
    """Mask sensitive header values while preserving non-secret scheme names."""
    lower = name.strip().lower()
    if lower not in SENSITIVE_HEADERS:
        return value

    if lower in {"authorization", "proxy-authorization"} and " " in value.strip():
        scheme, _rest = value.strip().split(" ", 1)
        return f"{scheme} ••••••••"

    if lower == "cookie":
        parts: list[str] = []
        for item in value.split(";"):
            item = item.strip()
            if "=" in item:
                cname, _cval = item.split("=", 1)
                parts.append(f"{cname.strip()}=••••••••")
            elif item:
                parts.append("••••••••")
        return "; ".join(parts) if parts else "••••••••"

    if lower == "set-cookie" and "=" in value:
        first, *attrs = [seg.strip() for seg in value.split(";")]
        cname, _cval = first.split("=", 1)
        masked_first = f"{cname}=••••••••"
        return "; ".join([masked_first, *attrs]) if attrs else masked_first

    return "••••••••"


def to_curl(req: RequestMessage, mask_secrets: bool = True) -> str:
    """Convert a RequestMessage into a copy-pasteable curl command."""
    parts: list[str] = ["curl"]
    method = req.method.upper()
    if method != "GET":
        parts.extend(["-X", method])

    for name, value in req.headers.items():
        if req.body.mode == BodyMode.MULTIPART and name.lower() == "content-type":
            # curl generates multipart Content-Type + boundary automatically with -F
            continue
        rendered_val = mask_header_value(name, value) if mask_secrets else value
        parts.extend(["-H", shlex.quote(f"{name}: {rendered_val}")])

    if req.body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW} and req.body.content:
        parts.extend(["-d", shlex.quote(req.body.content)])
    elif req.body.mode == BodyMode.BINARY and req.body.file_path:
        parts.extend(["--data-binary", shlex.quote(f"@{req.body.file_path}")])
    elif req.body.mode == BodyMode.MULTIPART:
        for part in req.body.parts:
            if part.file_path:
                spec = f"{part.field_name}=@{part.file_path}"
                if part.content_type:
                    spec += f";type={part.content_type}"
                parts.extend(["-F", shlex.quote(spec)])
            else:
                parts.extend(["-F", shlex.quote(f"{part.field_name}={part.value or ''}")])

    parts.append(shlex.quote(req.url))
    return " ".join(parts)
