"""Tests for JSONL transcript recording and 0600-secured snapshot persistence."""

import stat
from pathlib import Path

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
)
from httpchat.session.storage import SessionStorage


def test_session_jsonl_recording_and_0600_permissions(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    assert stat.S_IMODE(storage.sessions_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(storage.snapshots_dir.stat().st_mode) == 0o700

    transcript = SessionTranscript(
        session_id="auth-debug",
        base_url="https://api.example.com",
    )
    session_file = storage.start_session(transcript)
    assert stat.S_IMODE(session_file.stat().st_mode) == 0o600

    req = RequestMessage(
        id="msg_01",
        method="POST",
        url="https://api.example.com/login",
        body=RequestBody(mode=BodyMode.JSON, content='{"user":"alice"}'),
    )
    resp = ResponseMessage(
        id="msg_02",
        reply_to="msg_01",
        status_code=200,
        reason="OK",
        file_info=FileInfo(
            filename="report.pdf",
            content_type="application/pdf",
            size_bytes=512,
            status="pending",
        ),
    )
    storage.append_message("auth-debug", req)
    storage.append_message("auth-debug", resp)

    updated_state = SessionState(
        cookies=[CookieEntry(domain="api.example.com", name="sid", value="secret-sid")],
        persistent_headers={"Authorization": PersistentHeader(value="Bearer secret-jwt")},
        variables={"user": "alice"},
    )
    storage.append_state("auth-debug", updated_state)
    storage.update_file_info(
        "auth-debug",
        "msg_02",
        FileInfo(
            filename="report.pdf",
            content_type="application/pdf",
            size_bytes=512,
            status="saved",
            saved_path="/tmp/report.pdf",
        ),
    )

    loaded = storage.load_session("auth-debug")
    assert loaded.session_id == "auth-debug"
    assert len(loaded.messages) == 2
    assert loaded.state.cookies[0].value == "secret-sid"
    assert isinstance(loaded.messages[1], ResponseMessage)
    assert loaded.messages[1].file_info is not None
    assert loaded.messages[1].file_info.status == "saved"
    assert "auth-debug" in storage.list_sessions()


def test_snapshot_save_restore_delete_and_permissions(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    state = SessionState(
        cookies=[CookieEntry(domain="api.example.com", name="sid", value="admin-cookie")],
        variables={"role": "admin"},
    )
    snap_path = storage.save_snapshot("admin_session", state)
    assert stat.S_IMODE(snap_path.stat().st_mode) == 0o600
    assert storage.list_snapshots() == ["admin_session"]

    loaded = storage.load_snapshot("admin_session")
    assert loaded.state.cookies[0].value == "admin-cookie"
    assert loaded.state.variables["role"] == "admin"

    storage.delete_snapshot("admin_session")
    assert storage.list_snapshots() == []
