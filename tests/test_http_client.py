"""Async tests for HttpClient using httpx.MockTransport."""

import json

import httpx

from httpchat.http_engine.client import HttpClient
from httpchat.models import (
    BodyMode,
    CookieEntry,
    PersistentHeader,
    RequestBody,
    SessionState,
)


async def test_http_client_json_exchange_with_session_state() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["method"] = request.method
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content.decode("utf-8")
        return httpx.Response(
            200,
            headers={
                "Content-Type": "application/json",
                "Set-Cookie": "sid=xyz; HttpOnly",
            },
            json={"ok": True, "user": "alice"},
        )

    state = SessionState(
        cookies=[
            CookieEntry(domain="api.example.com", name="prefs", value="dark", enabled=True),
            CookieEntry(domain="api.example.com", name="disabled", value="no", enabled=False),
        ],
        persistent_headers={
            "Authorization": PersistentHeader(value="Bearer {{token}}", enabled=True),
            "X-Disabled": PersistentHeader(value="skip", enabled=False),
        },
        variables={"token": "jwt-123", "user": "alice"},
    )

    async with HttpClient(transport=httpx.MockTransport(handler)) as client:
        req_msg, resp_msg, pending = await client.send(
            method="POST",
            url="/login",
            body=RequestBody(mode=BodyMode.JSON, content='{"user":"{{user}}"}'),
            base_url="https://api.example.com",
            state=state,
        )

    assert pending is None
    assert captured["url"] == "https://api.example.com/login"
    assert captured["body"] == '{"user":"alice"}'
    sent_headers = captured["headers"]
    assert isinstance(sent_headers, dict)
    assert sent_headers["authorization"] == "Bearer jwt-123"
    assert sent_headers["cookie"] == "prefs=dark"
    assert "x-disabled" not in sent_headers

    assert req_msg.method == "POST"
    assert resp_msg.status_code == 200
    assert resp_msg.file_info is None
    assert json.loads(resp_msg.body) == {"ok": True, "user": "alice"}


async def test_http_client_detects_binary_file_response() -> None:
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "Content-Type": "application/pdf",
                "Content-Disposition": 'attachment; filename="quarterly-report.pdf"',
            },
            content=pdf_bytes,
        )

    async with HttpClient(transport=httpx.MockTransport(handler)) as client:
        _req, resp, pending = await client.send(
            method="GET",
            url="https://api.example.com/report",
        )

    assert pending == pdf_bytes
    assert resp.file_info is not None
    assert resp.file_info.filename == "quarterly-report.pdf"
    assert resp.file_info.content_type == "application/pdf"
    assert resp.file_info.size_bytes == len(pdf_bytes)
    assert resp.file_info.status == "pending"
    assert resp.body == ""
    assert "%PDF-1.4" not in resp.raw_http
