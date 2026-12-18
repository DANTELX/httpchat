"""Tests for fuzzy search, masked exporters, CLI export, and transcript replay."""

from pathlib import Path

import httpx

from httpchat.cli import main as cli_main
from httpchat.http_engine.client import HttpClient
from httpchat.models import (
    BodyMode,
    CookieEntry,
    PersistentHeader,
    RequestBody,
    RequestMessage,
    ResponseMessage,
    SessionState,
    SessionTranscript,
)
from httpchat.session.exporter import (
    export_http_file,
    export_jsonl,
    export_markdown,
    replay_transcript,
)
from httpchat.session.search import search_all_sessions, search_transcript
from httpchat.session.storage import SessionStorage


def _sample_transcript(session_id: str = "s1") -> SessionTranscript:
    req = RequestMessage(
        id="msg_01",
        method="POST",
        url="https://api.example.com/login",
        headers={
            "Authorization": "Bearer super-secret-jwt",
            "Cookie": "sid=secret-cookie-val",
            "Content-Type": "application/json",
        },
        body=RequestBody(mode=BodyMode.JSON, content='{"user":"alice"}'),
        raw_http=(
            "POST /login HTTP/1.1\r\n"
            "Host: api.example.com\r\n"
            "Authorization: Bearer super-secret-jwt\r\n"
            "Cookie: sid=secret-cookie-val\r\n\r\n"
            '{"user":"alice"}'
        ),
    )
    resp = ResponseMessage(
        id="msg_02",
        reply_to="msg_01",
        status_code=200,
        reason="OK",
        latency_ms=45,
        headers={
            "Content-Type": "application/json",
            "Set-Cookie": "sid=secret-cookie-val; HttpOnly",
        },
        body='{"status":"authenticated","role":"admin"}',
        raw_http="HTTP/1.1 200 OK\r\nSet-Cookie: sid=secret-cookie-val; HttpOnly\r\n\r\nok",
    )
    return SessionTranscript(
        session_id=session_id,
        base_url="https://api.example.com",
        state=SessionState(
            cookies=[CookieEntry(domain="api.example.com", name="sid", value="secret-cookie-val")],
            persistent_headers={"Authorization": PersistentHeader(value="Bearer super-secret-jwt")},
        ),
        messages=[req, resp],
    )


def test_search_in_session_and_across_sessions(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    t1 = _sample_transcript("alpha")
    t2 = SessionTranscript(
        session_id="beta",
        messages=[
            RequestMessage(
                id="msg_01",
                method="GET",
                url="https://api.example.com/invoices",
            )
        ],
    )
    storage.start_session(t1)
    storage.start_session(t2)

    hits_local = search_transcript(t1, "authenticated")
    assert len(hits_local) == 1
    assert hits_local[0].message_id == "msg_02"

    hits_global = search_all_sessions(storage, "invoices")
    assert len(hits_global) == 1
    assert hits_global[0].session_id == "beta"


def test_exporters_mask_secrets_by_default(tmp_path: Path) -> None:
    transcript = _sample_transcript()

    md_masked = export_markdown(transcript)
    assert "super-secret-jwt" not in md_masked
    assert "secret-cookie-val" not in md_masked
    assert "Bearer ••••••••" in md_masked

    http_masked = export_http_file(transcript)
    assert "super-secret-jwt" not in http_masked
    assert "POST https://api.example.com/login" in http_masked

    jsonl_masked = export_jsonl(transcript)
    assert "super-secret-jwt" not in jsonl_masked
    assert "secret-cookie-val" not in jsonl_masked

    md_unmasked = export_markdown(transcript, mask_secrets=False)
    assert "super-secret-jwt" in md_unmasked

    # CLI --export smoke test
    storage = SessionStorage(config_dir=tmp_path)
    src_file = storage.start_session(transcript)
    out_file = tmp_path / "report.md"
    assert cli_main(["--export", str(src_file), "--format", "md", "--out", str(out_file)]) == 0
    assert "super-secret-jwt" not in out_file.read_text(encoding="utf-8")


async def test_replay_transcript_with_base_url_override() -> None:
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, json={"replayed": True})

    transcript = _sample_transcript()
    async with HttpClient(transport=httpx.MockTransport(handler)) as client:
        steps = await replay_transcript(
            transcript,
            client,
            base_url_override="https://staging.example.com",
        )

    assert len(steps) == 1
    assert seen_urls == ["https://staging.example.com/login"]
    assert steps[0][1].status_code == 200
