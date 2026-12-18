"""Unit tests for Pydantic data models."""

from httpchat.models import (
    BodyMode,
    CookieEntry,
    FileInfo,
    PersistentHeader,
    RequestBody,
    RequestMessage,
    ResponseMessage,
    SessionState,
    SessionTranscript,
    Snapshot,
)


def test_session_transcript_roundtrip() -> None:
    req = RequestMessage(
        id="msg_01",
        method="POST",
        url="https://api.example.com/login",
        headers={"Content-Type": "application/json"},
        body=RequestBody(mode=BodyMode.JSON, content='{"user":"alice"}'),
        raw_http='POST /login HTTP/1.1\r\nHost: api.example.com\r\n\r\n{"user":"alice"}',
        size_bytes=16,
    )
    resp = ResponseMessage(
        id="msg_02",
        reply_to="msg_01",
        status_code=200,
        reason="OK",
        latency_ms=42,
        headers={"Content-Type": "application/json", "Set-Cookie": "sid=abc; HttpOnly"},
        body='{"token":"xyz"}',
        raw_http='HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"token":"xyz"}',
        size_bytes=15,
    )
    state = SessionState(
        cookies=[CookieEntry(domain="api.example.com", name="sid", value="abc", http_only=True)],
        persistent_headers={"Authorization": PersistentHeader(value="Bearer xyz")},
        variables={"user_id": "42"},
    )
    transcript = SessionTranscript(
        session_id="auth-debug",
        base_url="https://api.example.com",
        state=state,
        messages=[req, resp],
    )

    dumped = transcript.model_dump_json()
    restored = SessionTranscript.model_validate_json(dumped)

    assert restored.session_id == "auth-debug"
    assert len(restored.messages) == 2
    assert isinstance(restored.messages[0], RequestMessage)
    assert isinstance(restored.messages[1], ResponseMessage)
    assert restored.state.cookies[0].http_only is True
    assert restored.state.persistent_headers["Authorization"].enabled is True


def test_file_info_and_snapshot_models() -> None:
    fi = FileInfo(
        filename="report.pdf",
        content_type="application/pdf",
        size_bytes=1887436,
        status="saved",
        saved_path="/tmp/report.pdf",
    )
    resp = ResponseMessage(
        id="msg_03",
        reply_to="msg_01",
        status_code=200,
        reason="OK",
        file_info=fi,
    )
    snap = Snapshot(name="admin_session", state=SessionState(variables={"role": "admin"}))

    assert resp.file_info is not None
    assert resp.file_info.status == "saved"
    assert snap.name == "admin_session"
    assert snap.state.variables["role"] == "admin"
