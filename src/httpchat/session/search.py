"""Fuzzy in-session and cross-session transcript search."""

from __future__ import annotations

from pydantic import BaseModel

from httpchat.models import RequestMessage, ResponseMessage, SessionTranscript
from httpchat.session.storage import SessionStorage


class SearchHit(BaseModel):
    """Single search match inside a recorded session transcript."""

    session_id: str
    message_id: str
    direction: str
    summary: str
    snippet: str
    score: int


def _score_text(query: str, text: str) -> tuple[int, int]:
    """Return (score, match_index) or (0, -1) if not matched."""
    q = query.strip().lower()
    if not q:
        return 1, 0
    lower = text.lower()
    idx = lower.find(q)
    if idx >= 0:
        return 500 - min(idx, 300), idx

    # Ordered subsequence match across tokens
    qi = 0
    first_idx = -1
    for ti, ch in enumerate(lower):
        if ch == q[qi]:
            if first_idx < 0:
                first_idx = ti
            qi += 1
            if qi == len(q):
                return 100, first_idx
    return 0, -1


def _extract_snippet(text: str, idx: int, query_len: int, radius: int = 36) -> str:
    single_line = " ".join(text.split())
    if not single_line:
        return ""
    if idx < 0 or idx >= len(single_line):
        return single_line[: radius * 2]
    start = max(0, idx - radius)
    end = min(len(single_line), idx + max(query_len, 1) + radius)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(single_line) else ""
    return f"{prefix}{single_line[start:end]}{suffix}"


def search_transcript(
    transcript: SessionTranscript,
    query: str,
    limit: int = 25,
) -> list[SearchHit]:
    """Search URLs, methods, status codes, headers, and bodies within one transcript."""
    cleaned = query.strip()
    hits: list[SearchHit] = []

    for msg in transcript.messages:
        if isinstance(msg, RequestMessage):
            summary = f"{msg.method} {msg.url}"
            fields = [
                summary,
                " ".join(f"{k}: {v}" for k, v in msg.headers.items()),
                msg.body.content,
            ]
        elif isinstance(msg, ResponseMessage):
            summary = f"{msg.status_code} {msg.reason} ({msg.latency_ms}ms)"
            fields = [
                summary,
                " ".join(f"{k}: {v}" for k, v in msg.headers.items()),
                msg.body,
                msg.file_info.filename if msg.file_info else "",
            ]
        else:
            continue

        best_score = 0
        best_snippet = ""
        for field in fields:
            if not field:
                continue
            score, idx = _score_text(cleaned, field)
            if score > best_score:
                best_score = score
                best_snippet = _extract_snippet(field, idx, len(cleaned))

        if best_score > 0:
            hits.append(
                SearchHit(
                    session_id=transcript.session_id,
                    message_id=msg.id,
                    direction=msg.direction,
                    summary=summary,
                    snippet=best_snippet or summary,
                    score=best_score,
                )
            )

    hits.sort(key=lambda h: -h.score)
    return hits[:limit]


def search_all_sessions(
    storage: SessionStorage,
    query: str,
    limit: int = 50,
) -> list[SearchHit]:
    """Search across all recorded session transcripts in storage."""
    all_hits: list[SearchHit] = []
    for session_id in storage.list_sessions():
        try:
            transcript = storage.load_session(session_id)
        except (OSError, ValueError):
            continue
        all_hits.extend(search_transcript(transcript, query, limit=limit))

    all_hits.sort(key=lambda h: -h.score)
    return all_hits[:limit]
