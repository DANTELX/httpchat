"""Masked transcript exporters (Markdown, .http, JSONL) and sequential replay."""

from __future__ import annotations

import inspect
import json
from collections.abc import Awaitable, Callable, Mapping
from urllib.parse import urlparse, urlunparse

from httpchat.http_engine.client import HttpClient
from httpchat.http_engine.curl_export import SENSITIVE_HEADERS, mask_header_value, to_curl
from httpchat.models import (
    BodyMode,
    RequestMessage,
    ResponseMessage,
    SessionState,
    SessionTranscript,
)


def mask_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Return a copy of headers with sensitive credentials masked."""
    return {k: mask_header_value(k, v) for k, v in headers.items()}


def mask_raw_http(raw_http: str) -> str:
    """Mask sensitive header lines inside raw HTTP wire text."""
    if not raw_http:
        return ""
    sep = "\r\n\r\n" if "\r\n\r\n" in raw_http else "\n\n"
    line_sep = "\r\n" if "\r\n" in raw_http else "\n"
    if sep in raw_http:
        head, body = raw_http.split(sep, 1)
    else:
        head, body = raw_http, ""

    lines = head.split(line_sep)
    if not lines:
        return raw_http

    masked_lines = [lines[0]]
    for line in lines[1:]:
        if ":" in line:
            name, val = line.split(":", 1)
            masked_lines.append(f"{name}: {mask_header_value(name, val.strip())}")
        else:
            masked_lines.append(line)

    rebuilt = line_sep.join(masked_lines)
    return f"{rebuilt}{sep}{body}" if sep in raw_http else rebuilt


def _mask_state(state: SessionState) -> SessionState:
    masked_cookies = [c.model_copy(update={"value": "••••••••"}) for c in state.cookies]
    masked_headers = {
        k: (
            v.model_copy(update={"value": mask_header_value(k, v.value)})
            if k.lower() in SENSITIVE_HEADERS
            else v.model_copy()
        )
        for k, v in state.persistent_headers.items()
    }
    return SessionState(
        cookies=masked_cookies,
        persistent_headers=masked_headers,
        variables=dict(state.variables),
    )


def export_markdown(transcript: SessionTranscript, mask_secrets: bool = True) -> str:
    """Export a recorded session transcript to a clean Markdown report."""
    lines: list[str] = [
        f"# httpchat Session: `{transcript.session_id}`",
        "",
        f"- **Base URL:** `{transcript.base_url or '(none)'}`",
        f"- **Created:** `{transcript.created_at}`",
        f"- **Messages:** {len(transcript.messages)}",
        "",
    ]

    for msg in transcript.messages:
        if isinstance(msg, RequestMessage):
            hdrs = mask_headers(msg.headers) if mask_secrets else msg.headers
            raw = mask_raw_http(msg.raw_http) if mask_secrets else msg.raw_http
            lines.append(f"## [{msg.id}] Request — `{msg.method} {msg.url}`")
            lines.append(f"*Timestamp:* `{msg.timestamp}`")
            lines.append("")
            lines.append("**curl**")
            lines.append("```bash")
            lines.append(to_curl(msg, mask_secrets=mask_secrets))
            lines.append("```")
            lines.append("")
            if hdrs:
                lines.append("**Headers**")
                for k, v in hdrs.items():
                    lines.append(f"- `{k}`: `{v}`")
                lines.append("")
            if raw:
                lines.append("**Raw HTTP**")
                lines.append("```http")
                lines.append(raw.strip())
                lines.append("```")
                lines.append("")
        elif isinstance(msg, ResponseMessage):
            hdrs = mask_headers(msg.headers) if mask_secrets else msg.headers
            lines.append(
                f"### [{msg.id}] Response (reply to `{msg.reply_to}`) — "
                f"`{msg.status_code} {msg.reason}` ({msg.latency_ms}ms)"
            )
            lines.append("")
            if hdrs:
                lines.append("**Headers**")
                for k, v in hdrs.items():
                    lines.append(f"- `{k}`: `{v}`")
                lines.append("")
            if msg.file_info is not None:
                fi = msg.file_info
                lines.append(
                    f"**File Payload:** `{fi.filename}` (`{fi.content_type}`, "
                    f"{fi.size_bytes} bytes, status=`{fi.status}`)"
                )
                lines.append("")
            elif msg.body:
                lines.append("**Body**")
                lines.append("```")
                lines.append(msg.body)
                lines.append("```")
                lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export_http_file(transcript: SessionTranscript, mask_secrets: bool = True) -> str:
    """Export requests in standard .http format (JetBrains / VS Code REST Client / Hurl)."""
    blocks: list[str] = []
    for msg in transcript.messages:
        if not isinstance(msg, RequestMessage):
            continue
        hdrs = mask_headers(msg.headers) if mask_secrets else msg.headers
        block_lines = [f"### {msg.id}: {msg.method} {msg.url}", f"{msg.method} {msg.url}"]
        for k, v in hdrs.items():
            block_lines.append(f"{k}: {v}")
        if msg.body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW} and msg.body.content:
            block_lines.append("")
            block_lines.append(msg.body.content)
        elif msg.body.mode == BodyMode.BINARY and msg.body.file_path:
            block_lines.append("")
            block_lines.append(f"< {msg.body.file_path}")
        blocks.append("\n".join(block_lines))

    return "\n\n".join(blocks) + ("\n" if blocks else "")


def export_jsonl(transcript: SessionTranscript, mask_secrets: bool = True) -> str:
    """Export a session transcript as replayable JSONL with optional secret masking."""
    state = _mask_state(transcript.state) if mask_secrets else transcript.state
    records: list[dict[str, object]] = [
        {
            "type": "session",
            "session_id": transcript.session_id,
            "base_url": transcript.base_url,
            "created_at": transcript.created_at,
            "state": state.model_dump(mode="json"),
        }
    ]
    for msg in transcript.messages:
        if mask_secrets:
            if isinstance(msg, RequestMessage):
                cleaned = msg.model_copy(
                    update={
                        "headers": mask_headers(msg.headers),
                        "raw_http": mask_raw_http(msg.raw_http),
                    }
                )
            else:
                cleaned = msg.model_copy(
                    update={
                        "headers": mask_headers(msg.headers),
                        "raw_http": mask_raw_http(msg.raw_http),
                    }
                )
        else:
            cleaned = msg
        records.append({"type": "message", "message": cleaned.model_dump(mode="json")})

    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)


def _rewrite_url_for_base(original_url: str, base_url_override: str | None) -> str:
    if not base_url_override:
        return original_url
    parsed_orig = urlparse(original_url)
    parsed_new = urlparse(base_url_override.strip())
    if not parsed_new.scheme or not parsed_new.netloc:
        return original_url
    return urlunparse(
        (
            parsed_new.scheme,
            parsed_new.netloc,
            parsed_orig.path,
            parsed_orig.params,
            parsed_orig.query,
            parsed_orig.fragment,
        )
    )


async def replay_transcript(
    transcript: SessionTranscript,
    client: HttpClient,
    base_url_override: str | None = None,
    on_step: Callable[[RequestMessage, ResponseMessage], Awaitable[None] | None] | None = None,
) -> list[tuple[RequestMessage, ResponseMessage]]:
    """Sequentially replay all recorded requests against the original or override host."""
    results: list[tuple[RequestMessage, ResponseMessage]] = []
    state = transcript.state.model_copy(deep=True)
    seq = 0

    for msg in transcript.messages:
        if not isinstance(msg, RequestMessage):
            continue
        seq += 1
        req_id = f"replay_{seq:02d}_req"
        resp_id = f"replay_{seq:02d}_resp"
        target_url = _rewrite_url_for_base(msg.url, base_url_override)

        req_msg, resp_msg, _pending = await client.send(
            method=msg.method,
            url=target_url,
            headers=msg.headers,
            body=msg.body,
            state=state,
            req_id=req_id,
            resp_id=resp_id,
        )
        results.append((req_msg, resp_msg))
        if on_step is not None:
            maybe_coro = on_step(req_msg, resp_msg)
            if inspect.isawaitable(maybe_coro):
                await maybe_coro

    return results
