"""Pydantic v2 data models for httpchat requests, responses, sessions, and snapshots."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format with trailing Z."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class BodyMode(StrEnum):
    """Supported request body encoding modes."""

    NONE = "none"
    JSON = "json"
    FORM = "form"
    MULTIPART = "multipart"
    RAW = "raw"
    BINARY = "binary"


class CookieEntry(BaseModel):
    """Single cookie stored in the active session state."""

    domain: str
    name: str
    value: str
    path: str = "/"
    expires: str | None = None
    http_only: bool = False
    secure: bool = False
    enabled: bool = True


class PersistentHeader(BaseModel):
    """Header persisted across outgoing requests in a session."""

    value: str
    enabled: bool = True


class SessionState(BaseModel):
    """Mutable session jar of cookies, persistent headers, and template variables."""

    cookies: list[CookieEntry] = Field(default_factory=list)
    persistent_headers: dict[str, PersistentHeader] = Field(default_factory=dict)
    variables: dict[str, str] = Field(default_factory=dict)


class MultipartPart(BaseModel):
    """Single field or file part within a multipart/form-data request."""

    field_name: str
    value: str | None = None
    file_path: str | None = None
    filename: str | None = None
    content_type: str | None = None


class RequestBody(BaseModel):
    """Structured representation of an outgoing HTTP request body."""

    mode: BodyMode = BodyMode.NONE
    content: str = ""
    file_path: str | None = None
    parts: list[MultipartPart] = Field(default_factory=list)
    is_truncated: bool = False


class FileInfo(BaseModel):
    """Metadata for a binary or attachment HTTP response."""

    filename: str
    content_type: str
    size_bytes: int
    status: Literal["pending", "saved", "discarded"] = "pending"
    saved_path: str | None = None


class RequestMessage(BaseModel):
    """Recorded outgoing HTTP request chat message."""

    id: str
    direction: Literal["request"] = "request"
    timestamp: str = Field(default_factory=utc_now_iso)
    method: str
    url: str
    headers: dict[str, str] = Field(default_factory=dict)
    body: RequestBody = Field(default_factory=RequestBody)
    raw_http: str = ""
    size_bytes: int = 0


class ResponseMessage(BaseModel):
    """Recorded incoming HTTP response chat message."""

    id: str
    direction: Literal["response"] = "response"
    reply_to: str
    timestamp: str = Field(default_factory=utc_now_iso)
    status_code: int
    reason: str = ""
    latency_ms: int = 0
    headers: dict[str, str] = Field(default_factory=dict)
    body: str = ""
    is_truncated: bool = False
    file_info: FileInfo | None = None
    raw_http: str = ""
    size_bytes: int = 0


ChatMessage = Annotated[RequestMessage | ResponseMessage, Field(discriminator="direction")]


class SessionTranscript(BaseModel):
    """Full recorded conversation transcript and session state."""

    session_id: str
    base_url: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    state: SessionState = Field(default_factory=SessionState)
    messages: list[ChatMessage] = Field(default_factory=list)


class Snapshot(BaseModel):
    """Named point-in-time snapshot of a SessionState."""

    name: str
    created_at: str = Field(default_factory=utc_now_iso)
    state: SessionState = Field(default_factory=SessionState)
