"""Session recording, cookie/header/variable state, snapshots, search, and export."""

from httpchat.session.exporter import (
    export_http_file,
    export_jsonl,
    export_markdown,
    mask_headers,
    mask_raw_http,
    replay_transcript,
)
from httpchat.session.search import SearchHit, search_all_sessions, search_transcript
from httpchat.session.state import (
    CarryOverSuggestions,
    SessionStateManager,
    apply_carryover,
    detect_carryover,
    parse_set_cookie,
)
from httpchat.session.storage import SessionStorage

__all__ = [
    "CarryOverSuggestions",
    "SearchHit",
    "SessionStateManager",
    "SessionStorage",
    "apply_carryover",
    "detect_carryover",
    "export_http_file",
    "export_jsonl",
    "export_markdown",
    "mask_headers",
    "mask_raw_http",
    "parse_set_cookie",
    "replay_transcript",
    "search_all_sessions",
    "search_transcript",
]
