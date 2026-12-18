"""JSONL transcript recording and 0600-secured snapshot persistence."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from pydantic import TypeAdapter

from httpchat.models import (
    ChatMessage,
    FileInfo,
    RequestMessage,
    ResponseMessage,
    SessionState,
    SessionTranscript,
    Snapshot,
)

_CHAT_MESSAGE_ADAPTER: TypeAdapter[ChatMessage] = TypeAdapter(ChatMessage)


def _safe_slug(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._\-]", "_", name.strip())
    return cleaned or "default"


def _chmod_0700(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o700)


def _chmod_0600(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)


class SessionStorage:
    """Persists session JSONL transcripts and named state snapshots securely."""

    def __init__(self, config_dir: Path | None = None) -> None:
        if config_dir is not None:
            base = Path(config_dir)
        elif env_dir := os.environ.get("HTTPCHAT_CONFIG_DIR"):
            base = Path(env_dir)
        else:
            base = Path.home() / ".config" / "httpchat"

        self.config_dir = base.expanduser()
        self.sessions_dir = self.config_dir / "sessions"
        self.snapshots_dir = self.config_dir / "snapshots"
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        for d in (self.config_dir, self.sessions_dir, self.snapshots_dir):
            d.mkdir(parents=True, exist_ok=True)
            _chmod_0700(d)

    def session_path(self, session_id: str) -> Path:
        """Return the JSONL file path for a session ID."""
        return self.sessions_dir / f"{_safe_slug(session_id)}.jsonl"

    def snapshot_path(self, name: str) -> Path:
        """Return the JSON file path for a named snapshot."""
        return self.snapshots_dir / f"{_safe_slug(name)}.json"

    def _append_jsonl_record(self, path: Path, record: dict[str, object]) -> None:
        self._ensure_dirs()
        line = json.dumps(record, ensure_ascii=False) + "\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
        _chmod_0600(path)

    def start_session(self, transcript: SessionTranscript) -> Path:
        """Initialize or overwrite a session JSONL file with header metadata."""
        self._ensure_dirs()
        path = self.session_path(transcript.session_id)
        records: list[dict[str, object]] = [
            {
                "type": "session",
                "session_id": transcript.session_id,
                "base_url": transcript.base_url,
                "created_at": transcript.created_at,
                "state": transcript.state.model_dump(mode="json"),
            }
        ]
        for msg in transcript.messages:
            records.append({"type": "message", "message": msg.model_dump(mode="json")})

        payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, payload.encode("utf-8"))
        finally:
            os.close(fd)
        _chmod_0600(path)
        return path

    def append_message(
        self,
        session_id: str,
        message: RequestMessage | ResponseMessage,
    ) -> None:
        """Append a single request or response message to the session JSONL file."""
        path = self.session_path(session_id)
        if not path.exists():
            self.start_session(SessionTranscript(session_id=session_id))
        self._append_jsonl_record(
            path,
            {"type": "message", "message": message.model_dump(mode="json")},
        )

    def append_state(self, session_id: str, state: SessionState) -> None:
        """Record an updated SessionState snapshot inside the session transcript."""
        path = self.session_path(session_id)
        if not path.exists():
            self.start_session(SessionTranscript(session_id=session_id, state=state))
            return
        self._append_jsonl_record(
            path,
            {"type": "state", "state": state.model_dump(mode="json")},
        )

    def update_file_info(
        self,
        session_id: str,
        message_id: str,
        file_info: FileInfo,
    ) -> None:
        """Record a binary attachment save/discard status change in the transcript."""
        path = self.session_path(session_id)
        if not path.exists():
            return
        self._append_jsonl_record(
            path,
            {
                "type": "file_update",
                "message_id": message_id,
                "file_info": file_info.model_dump(mode="json"),
            },
        )

    def load_session(self, session_id: str) -> SessionTranscript:
        """Reconstruct a SessionTranscript from its JSONL file."""
        path = self.session_path(session_id)
        return self.load_session_file(path)

    @staticmethod
    def load_session_file(path: Path) -> SessionTranscript:
        """Reconstruct a SessionTranscript from any JSONL transcript path."""
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            raise ValueError(f"Empty transcript file: {path}")

        transcript = SessionTranscript(session_id=path.stem)
        msg_index: dict[str, int] = {}

        for raw_line in lines:
            rec = json.loads(raw_line)
            rtype = rec.get("type")
            if rtype == "session":
                transcript.session_id = rec.get("session_id", transcript.session_id)
                transcript.base_url = rec.get("base_url", "")
                if "created_at" in rec:
                    transcript.created_at = rec["created_at"]
                if "state" in rec:
                    transcript.state = SessionState.model_validate(rec["state"])
            elif rtype == "message":
                msg = _CHAT_MESSAGE_ADAPTER.validate_python(rec["message"])
                msg_index[msg.id] = len(transcript.messages)
                transcript.messages.append(msg)
            elif rtype == "state":
                transcript.state = SessionState.model_validate(rec["state"])
            elif rtype == "file_update":
                mid = rec.get("message_id")
                idx = msg_index.get(mid) if isinstance(mid, str) else None
                if idx is not None:
                    target = transcript.messages[idx]
                    if isinstance(target, ResponseMessage):
                        target.file_info = FileInfo.model_validate(rec["file_info"])

        return transcript

    def list_sessions(self) -> list[str]:
        """Return recorded session IDs sorted most-recent first."""
        self._ensure_dirs()
        files = sorted(
            self.sessions_dir.glob("*.jsonl"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return [p.stem for p in files]

    def save_snapshot(self, name: str, state: SessionState) -> Path:
        """Persist a named SessionState snapshot with 0600 permissions."""
        self._ensure_dirs()
        snap = Snapshot(name=name.strip() or "snapshot", state=state)
        path = self.snapshot_path(snap.name)
        payload = snap.model_dump_json(indent=2) + "\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, payload.encode("utf-8"))
        finally:
            os.close(fd)
        _chmod_0600(path)
        return path

    def load_snapshot(self, name: str) -> Snapshot:
        """Load a named snapshot from disk."""
        path = self.snapshot_path(name)
        return Snapshot.model_validate_json(path.read_text(encoding="utf-8"))

    def list_snapshots(self) -> list[str]:
        """Return available snapshot names sorted alphabetically."""
        self._ensure_dirs()
        return sorted(p.stem for p in self.snapshots_dir.glob("*.json"))

    def delete_snapshot(self, name: str) -> None:
        """Delete a named snapshot if it exists."""
        path = self.snapshot_path(name)
        if path.exists():
            path.unlink()
