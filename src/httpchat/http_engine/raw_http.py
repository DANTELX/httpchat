"""Raw HTTP/1.1 serialization, URL resolution, variable interpolation, and multipart builder."""

from __future__ import annotations

import mimetypes
import re
import uuid
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urljoin, urlparse

from httpchat.models import BodyMode, MultipartPart, RequestBody

_VAR_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")


def format_bytes(size: int) -> str:
    """Format byte size into a human-readable string."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def interpolate_variables(text: str, variables: Mapping[str, str] | None = None) -> str:
    """Substitute {{var}} placeholders with values from the active session variables."""
    if not variables or "{{" not in text:
        return text

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return variables.get(key, match.group(0))

    return _VAR_RE.sub(_replace, text)


def resolve_url(url: str, base_url: str = "") -> str:
    """Resolve a potentially relative path against a base URL."""
    cleaned_url = url.strip()
    cleaned_base = base_url.strip()
    if not cleaned_base:
        return cleaned_url
    if re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://", cleaned_url):
        return cleaned_url
    if not cleaned_url:
        return cleaned_base
    if cleaned_url.startswith("/"):
        parsed = urlparse(cleaned_base)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}{cleaned_url}"
    base_for_join = cleaned_base if cleaned_base.endswith("/") else f"{cleaned_base}/"
    return urljoin(base_for_join, cleaned_url)


def build_multipart_payload(
    parts: list[MultipartPart],
    boundary: str | None = None,
) -> tuple[bytes, str, str]:
    """Construct multipart/form-data wire bytes, Content-Type header, and safe preview text."""
    actual_boundary = boundary or f"----httpchatBoundary{uuid.uuid4().hex[:16]}"
    wire_chunks: list[bytes] = []
    preview_chunks: list[str] = []

    for part in parts:
        boundary_line = f"--{actual_boundary}\r\n"
        wire_chunks.append(boundary_line.encode("utf-8"))
        preview_chunks.append(boundary_line)

        if part.file_path is not None:
            path = Path(part.file_path).expanduser()
            filename = part.filename or path.name
            guessed_mime, _ = mimetypes.guess_type(filename)
            mime = part.content_type or guessed_mime or "application/octet-stream"
            disp = (
                f'Content-Disposition: form-data; name="{part.field_name}"; '
                f'filename="{filename}"\r\n'
            )
            ctype = f"Content-Type: {mime}\r\n\r\n"
            wire_chunks.append(disp.encode("utf-8"))
            wire_chunks.append(ctype.encode("utf-8"))
            preview_chunks.append(disp)
            preview_chunks.append(ctype)

            file_bytes = path.read_bytes() if path.is_file() else b""
            wire_chunks.append(file_bytes)
            wire_chunks.append(b"\r\n")
            preview_chunks.append(f"<binary file: {filename}, {format_bytes(len(file_bytes))}>\r\n")
        else:
            value = part.value or ""
            disp = f'Content-Disposition: form-data; name="{part.field_name}"\r\n\r\n'
            wire_chunks.append(disp.encode("utf-8"))
            wire_chunks.append(value.encode("utf-8"))
            wire_chunks.append(b"\r\n")
            preview_chunks.append(disp + value + "\r\n")

    closing = f"--{actual_boundary}--\r\n"
    wire_chunks.append(closing.encode("utf-8"))
    preview_chunks.append(closing)

    content_type = f"multipart/form-data; boundary={actual_boundary}"
    return b"".join(wire_chunks), content_type, "".join(preview_chunks)


def _compute_body_preview_and_size(
    body: RequestBody,
    variables: Mapping[str, str] | None = None,
) -> tuple[str, int, str | None]:
    """Return (preview_text, byte_size, inferred_content_type)."""
    if body.mode == BodyMode.NONE:
        return "", 0, None

    if body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW}:
        text = interpolate_variables(body.content, variables)
        size = len(text.encode("utf-8"))
        inferred_ct: str | None = None
        if body.mode == BodyMode.JSON and text:
            inferred_ct = "application/json"
        elif body.mode == BodyMode.FORM and text:
            inferred_ct = "application/x-www-form-urlencoded"
        return text, size, inferred_ct

    if body.mode == BodyMode.BINARY:
        if not body.file_path:
            return "<no file selected>", 0, "application/octet-stream"
        path = Path(body.file_path).expanduser()
        guessed, _ = mimetypes.guess_type(path.name)
        mime = guessed or "application/octet-stream"
        size = path.stat().st_size if path.is_file() else 0
        return f"<binary file: {path.name}, {format_bytes(size)}>", size, mime

    if body.mode == BodyMode.MULTIPART:
        wire_bytes, content_type, preview = build_multipart_payload(
            body.parts,
            boundary="httpchatBoundaryPreview",
        )
        return preview, len(wire_bytes), content_type

    return "", 0, None


def serialize_raw_request(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: RequestBody,
    base_url: str = "",
    variables: Mapping[str, str] | None = None,
) -> str:
    """Serialize an HTTP request into readable HTTP/1.1 wire format."""
    resolved = resolve_url(interpolate_variables(url, variables), base_url)
    parsed = urlparse(resolved)
    target_path = parsed.path or "/"
    if parsed.query:
        target_path = f"{target_path}?{parsed.query}"

    upper_method = method.strip().upper() or "GET"
    lines: list[str] = [f"{upper_method} {target_path} HTTP/1.1"]

    merged_headers: dict[str, str] = {}
    for k, v in headers.items():
        merged_headers[k] = interpolate_variables(v, variables)

    lower_keys = {k.lower() for k in merged_headers}
    if "host" not in lower_keys and parsed.netloc:
        lines.append(f"Host: {parsed.netloc}")

    body_preview, body_size, inferred_ct = _compute_body_preview_and_size(body, variables)
    if inferred_ct and "content-type" not in lower_keys:
        lines.append(f"Content-Type: {inferred_ct}")
    if body.mode != BodyMode.NONE and body_size > 0 and "content-length" not in lower_keys:
        lines.append(f"Content-Length: {body_size}")

    for k, v in merged_headers.items():
        lines.append(f"{k}: {v}")

    header_block = "\r\n".join(lines)
    if body_preview:
        return f"{header_block}\r\n\r\n{body_preview}"
    return f"{header_block}\r\n\r\n"


def serialize_raw_response(
    status_code: int,
    reason: str,
    headers: Mapping[str, str],
    body_preview: str,
    http_version: str = "HTTP/1.1",
) -> str:
    """Serialize an HTTP response into readable HTTP/1.1 wire format."""
    status_line = f"{http_version} {status_code} {reason}".strip()
    lines = [status_line]
    for k, v in headers.items():
        lines.append(f"{k}: {v}")
    header_block = "\r\n".join(lines)
    if body_preview:
        return f"{header_block}\r\n\r\n{body_preview}"
    return f"{header_block}\r\n\r\n"
