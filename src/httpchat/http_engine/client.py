"""Async httpx client wrapper with session state injection and binary detection."""

from __future__ import annotations

import json
import mimetypes
import re
import time
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

from httpchat.http_engine.raw_http import (
    build_multipart_payload,
    format_bytes,
    interpolate_variables,
    resolve_url,
    serialize_raw_request,
    serialize_raw_response,
)
from httpchat.models import (
    BodyMode,
    CookieEntry,
    FileInfo,
    RequestBody,
    RequestMessage,
    ResponseMessage,
    SessionState,
)

_TEXT_MIME_PREFIXES = ("text/",)
_TEXT_MIME_EXACT = {
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "application/javascript",
    "application/x-javascript",
    "application/x-www-form-urlencoded",
    "application/sql",
    "application/graphql",
    "application/yaml",
    "application/x-yaml",
    "image/svg+xml",
}


def parse_content_disposition(header_value: str) -> tuple[bool, str | None]:
    """Return (is_attachment, filename) parsed from a Content-Disposition header."""
    if not header_value:
        return False, None
    lower = header_value.lower()
    is_attachment = "attachment" in lower

    # RFC 5987 filename*=UTF-8''name.ext
    ext_match = re.search(r"filename\*\s*=\s*(?:[^']*')?[^']*'?([^;\r\n]+)", header_value, re.I)
    if ext_match:
        return is_attachment, unquote(ext_match.group(1).strip().strip('"'))

    std_match = re.search(
        r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\r\n]+)', header_value, re.I
    )
    if std_match:
        fname = std_match.group(1) or std_match.group(2)
        return is_attachment, fname.strip().strip('"')

    return is_attachment, None


def is_binary_response(headers: Mapping[str, str]) -> bool:
    """Detect whether an HTTP response represents a binary/file download."""
    disp = headers.get("Content-Disposition") or headers.get("content-disposition") or ""
    is_attachment, _ = parse_content_disposition(disp)
    if is_attachment:
        return True

    ctype_raw = headers.get("Content-Type") or headers.get("content-type") or ""
    mime = ctype_raw.split(";")[0].strip().lower()
    if not mime:
        return False
    if mime.startswith(_TEXT_MIME_PREFIXES) or mime in _TEXT_MIME_EXACT:
        return False
    return not (mime.endswith("+json") or mime.endswith("+xml"))


def _cookie_matches(cookie: CookieEntry, target_url: str) -> bool:
    if not cookie.enabled:
        return False
    parsed = urlparse(target_url)
    host = (parsed.hostname or "").lower()
    domain = cookie.domain.lstrip(".").lower()
    if domain and host != domain and not host.endswith(f".{domain}"):
        return False
    if cookie.secure and parsed.scheme.lower() != "https":
        return False
    req_path = parsed.path or "/"
    return not (cookie.path and not req_path.startswith(cookie.path))


def _suggest_filename(headers: Mapping[str, str], url: str) -> str:
    disp = headers.get("Content-Disposition") or headers.get("content-disposition") or ""
    _, fname = parse_content_disposition(disp)
    if fname:
        return Path(fname).name
    url_path = Path(urlparse(url).path).name
    if url_path:
        return url_path
    ctype_raw = headers.get("Content-Type") or headers.get("content-type") or ""
    mime = ctype_raw.split(";")[0].strip().lower()
    ext = mimetypes.guess_extension(mime) or ".bin"
    return f"download{ext}"


def _pretty_body_if_json(body_text: str, headers: Mapping[str, str]) -> str:
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    if "json" not in ctype and not body_text.lstrip().startswith(("{", "[")):
        return body_text
    try:
        parsed = json.loads(body_text)
    except json.JSONDecodeError:
        return body_text
    return json.dumps(parsed, indent=2, ensure_ascii=False)


class HttpClient:
    """Non-blocking async HTTP client for httpchat."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._client = httpx.AsyncClient(
            transport=transport,
            follow_redirects=False,
            timeout=timeout,
        )

    async def __aenter__(self) -> HttpClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the underlying httpx AsyncClient."""
        await self._client.aclose()

    def prepare_headers(
        self,
        explicit_headers: Mapping[str, str],
        target_url: str,
        state: SessionState | None,
    ) -> dict[str, str]:
        """Merge enabled persistent headers and cookies with explicit request headers."""
        variables = state.variables if state else {}
        final_headers: dict[str, str] = {}
        lower_to_key: dict[str, str] = {}

        if state:
            for name, ph in state.persistent_headers.items():
                if ph.enabled:
                    val = interpolate_variables(ph.value, variables)
                    final_headers[name] = val
                    lower_to_key[name.lower()] = name

        for name, value in explicit_headers.items():
            val = interpolate_variables(value, variables)
            lower = name.lower()
            if lower in lower_to_key:
                del final_headers[lower_to_key[lower]]
            final_headers[name] = val
            lower_to_key[lower] = name

        if state and "cookie" not in lower_to_key:
            matching = [c for c in state.cookies if _cookie_matches(c, target_url)]
            if matching:
                cookie_header = "; ".join(
                    f"{c.name}={interpolate_variables(c.value, variables)}" for c in matching
                )
                final_headers["Cookie"] = cookie_header

        return final_headers

    async def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: RequestBody | None = None,
        base_url: str = "",
        state: SessionState | None = None,
        req_id: str = "msg_01",
        resp_id: str = "msg_02",
    ) -> tuple[RequestMessage, ResponseMessage, bytes | None]:
        """Execute an HTTP request and return (RequestMessage, ResponseMessage, pending_bytes)."""
        req_body = body or RequestBody()
        variables = state.variables if state else {}
        resolved_base = interpolate_variables(base_url, variables)
        resolved_target = resolve_url(interpolate_variables(url, variables), resolved_base)
        upper_method = method.strip().upper() or "GET"

        merged_headers = self.prepare_headers(headers or {}, resolved_target, state)
        lower_keys = {k.lower() for k in merged_headers}

        content_bytes: bytes | None = None
        if req_body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW}:
            interpolated_text = interpolate_variables(req_body.content, variables)
            if interpolated_text:
                content_bytes = interpolated_text.encode("utf-8")
                if "content-type" not in lower_keys:
                    if req_body.mode == BodyMode.JSON:
                        merged_headers["Content-Type"] = "application/json"
                    elif req_body.mode == BodyMode.FORM:
                        merged_headers["Content-Type"] = "application/x-www-form-urlencoded"
            stored_body = RequestBody(
                mode=req_body.mode,
                content=interpolated_text,
                is_truncated=req_body.is_truncated,
            )
        elif req_body.mode == BodyMode.BINARY and req_body.file_path:
            path = Path(req_body.file_path).expanduser()
            content_bytes = path.read_bytes()
            if "content-type" not in lower_keys:
                guessed, _ = mimetypes.guess_type(path.name)
                merged_headers["Content-Type"] = guessed or "application/octet-stream"
            stored_body = req_body.model_copy()
        elif req_body.mode == BodyMode.MULTIPART and req_body.parts:
            content_bytes, ct_header, _preview = build_multipart_payload(req_body.parts)
            # Replace any user-supplied boundaryless multipart Content-Type with actual boundary
            for k in list(merged_headers):
                if k.lower() == "content-type":
                    del merged_headers[k]
            merged_headers["Content-Type"] = ct_header
            stored_body = req_body.model_copy()
        else:
            stored_body = req_body.model_copy()

        raw_req = serialize_raw_request(
            method=upper_method,
            url=resolved_target,
            headers=merged_headers,
            body=stored_body,
            variables=variables,
        )
        req_msg = RequestMessage(
            id=req_id,
            method=upper_method,
            url=resolved_target,
            headers=merged_headers,
            body=stored_body,
            raw_http=raw_req,
            size_bytes=len(content_bytes) if content_bytes else 0,
        )

        start = time.perf_counter()
        async with self._client.stream(
            method=upper_method,
            url=resolved_target,
            headers=merged_headers,
            content=content_bytes,
        ) as response:
            raw_bytes = await response.aread()
            elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))

            resp_headers = self._collapse_response_headers(response.headers)
            binary = is_binary_response(resp_headers)
            pending_bytes: bytes | None = None
            file_info: FileInfo | None = None

            if binary:
                ctype_raw = resp_headers.get("Content-Type", "application/octet-stream")
                mime = ctype_raw.split(";")[0].strip() or "application/octet-stream"
                filename = _suggest_filename(resp_headers, resolved_target)
                file_info = FileInfo(
                    filename=filename,
                    content_type=mime,
                    size_bytes=len(raw_bytes),
                    status="pending",
                )
                pending_bytes = raw_bytes
                body_text = ""
                raw_preview = f"<binary payload: {filename}, {format_bytes(len(raw_bytes))}>"
            else:
                encoding = response.encoding or "utf-8"
                decoded = raw_bytes.decode(encoding, errors="replace")
                body_text = _pretty_body_if_json(decoded, resp_headers)
                raw_preview = decoded

            raw_resp = serialize_raw_response(
                status_code=response.status_code,
                reason=response.reason_phrase or "",
                headers=resp_headers,
                body_preview=raw_preview,
                http_version=response.http_version or "HTTP/1.1",
            )
            resp_msg = ResponseMessage(
                id=resp_id,
                reply_to=req_id,
                status_code=response.status_code,
                reason=response.reason_phrase or "",
                latency_ms=elapsed_ms,
                headers=resp_headers,
                body=body_text,
                file_info=file_info,
                raw_http=raw_resp,
                size_bytes=len(raw_bytes),
            )

        return req_msg, resp_msg, pending_bytes

    @staticmethod
    def _collapse_response_headers(headers: httpx.Headers) -> dict[str, str]:
        """Preserve multiple Set-Cookie headers cleanly while mapping headers to a dict."""
        result: dict[str, str] = {}
        set_cookies = headers.get_list("set-cookie")
        for key, value in headers.multi_items():
            if key.lower() == "set-cookie":
                continue
            # Title-case canonical header keys gently if lower-cased by HTTP/2
            canonical = "-".join(part.capitalize() for part in key.split("-"))
            if canonical in result:
                result[canonical] = f"{result[canonical]}, {value}"
            else:
                result[canonical] = value
        if set_cookies:
            result["Set-Cookie"] = "\n".join(set_cookies)
        return result
