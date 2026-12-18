"""Session recording, cookie/header/variable state, snapshots, search, and export."""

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
    "SessionStateManager",
    "SessionStorage",
    "apply_carryover",
    "detect_carryover",
    "parse_set_cookie",
]
