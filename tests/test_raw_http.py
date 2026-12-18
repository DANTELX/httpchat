"""Unit tests for raw HTTP serialization, variable interpolation, and multipart builder."""

from pathlib import Path

from httpchat.http_engine.raw_http import (
    build_multipart_payload,
    interpolate_variables,
    resolve_url,
    serialize_raw_request,
    serialize_raw_response,
)
from httpchat.models import BodyMode, MultipartPart, RequestBody


def test_interpolate_and_resolve_url() -> None:
    assert interpolate_variables("/users/{{id}}", {"id": "42"}) == "/users/42"
    assert (
        resolve_url("/v1/items?a=1", "https://api.example.com")
        == "https://api.example.com/v1/items?a=1"
    )
    assert (
        resolve_url("https://other.test/ping", "https://api.example.com")
        == "https://other.test/ping"
    )


def test_serialize_raw_request_auto_host_and_content_length() -> None:
    raw = serialize_raw_request(
        method="post",
        url="/login",
        headers={"Accept": "application/json"},
        body=RequestBody(mode=BodyMode.JSON, content='{"user":"alice"}'),
        base_url="https://api.example.com",
    )
    assert raw.startswith("POST /login HTTP/1.1\r\n")
    assert "Host: api.example.com\r\n" in raw
    assert "Content-Type: application/json\r\n" in raw
    assert "Content-Length: 16\r\n" in raw
    assert raw.endswith('\r\n\r\n{"user":"alice"}')


def test_build_multipart_payload_detects_mime_and_masks_binary_preview(tmp_path: Path) -> None:
    sample = tmp_path / "avatar.png"
    sample.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x01\x02")
    wire, ctype, preview = build_multipart_payload(
        [
            MultipartPart(field_name="title", value="profile"),
            MultipartPart(field_name="file", file_path=str(sample)),
        ],
        boundary="testBoundary123",
    )
    assert ctype == "multipart/form-data; boundary=testBoundary123"
    assert b'name="title"\r\n\r\nprofile\r\n' in wire
    assert b'filename="avatar.png"' in wire
    assert b"Content-Type: image/png" in wire
    assert b"\x89PNG" in wire
    assert "<binary file: avatar.png, 11 B>" in preview
    assert "\x89PNG" not in preview


def test_serialize_raw_response() -> None:
    raw = serialize_raw_response(
        status_code=201,
        reason="Created",
        headers={"Content-Type": "application/json"},
        body_preview='{"id":1}',
    )
    assert raw == 'HTTP/1.1 201 Created\r\nContent-Type: application/json\r\n\r\n{"id":1}'
