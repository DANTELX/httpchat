"""Minimalist top status bar and quiet bottom keybinding bar."""

from __future__ import annotations

from urllib.parse import urlparse

from rich.markup import escape
from textual.widgets import Static


class StatusBar(Static):
    """Minimalist top status bar for httpchat."""

    def __init__(
        self,
        session_id: str,
        base_url: str = "",
        autosave: bool = True,
        pretty_output: bool = True,
        cookie_count: int = 0,
        header_count: int = 0,
        var_count: int = 0,
    ) -> None:
        super().__init__(id="status-bar")
        self._session_id = session_id
        self._base_url = base_url
        self._autosave = autosave
        self._pretty_output = pretty_output
        self._cookie_count = cookie_count
        self._header_count = header_count
        self._var_count = var_count
        self._in_flight = False

    def on_mount(self) -> None:
        self._refresh_text()

    def update_status(
        self,
        *,
        session_id: str | None = None,
        base_url: str | None = None,
        autosave: bool | None = None,
        pretty_output: bool | None = None,
        cookie_count: int | None = None,
        header_count: int | None = None,
        var_count: int | None = None,
        in_flight: bool | None = None,
    ) -> None:
        """Update displayed status fields and re-render."""
        if session_id is not None:
            self._session_id = session_id
        if base_url is not None:
            self._base_url = base_url
        if autosave is not None:
            self._autosave = autosave
        if pretty_output is not None:
            self._pretty_output = pretty_output
        if cookie_count is not None:
            self._cookie_count = cookie_count
        if header_count is not None:
            self._header_count = header_count
        if var_count is not None:
            self._var_count = var_count
        if in_flight is not None:
            self._in_flight = in_flight
        self._refresh_text()

    def _refresh_text(self) -> None:
        target = self._base_url or "any url"
        scheme = urlparse(self._base_url).scheme.lower() if self._base_url else ""
        tls_tag = "tls" if scheme == "https" else ("http" if scheme else "")
        fmt_badge = "[#9ca3af]pretty[/]" if self._pretty_output else "[#fbbf24]raw[/]"
        save_badge = "[#4ade80]auto-save[/]" if self._autosave else "[#fbbf24]auto-save paused[/]"
        flight = "   [bold #58d1eb]sending…[/]" if self._in_flight else ""

        meta = [
            f"[bold #58d1eb]httpchat[/]  [bold #e6edf3]{escape(self._session_id)}[/]",
            f"[#7dd3fc]{escape(target)}[/]" + (f" [#9ca3af]({tls_tag})[/]" if tls_tag else ""),
            (
                f"[#9ca3af]cookies:{self._cookie_count}  "
                f"hdrs:{self._header_count}  vars:{self._var_count}[/]"
            ),
            fmt_badge,
            save_badge,
        ]
        self.update("  ·  ".join(meta) + flight)


class KeyBar(Static):
    """Quiet 1-line terminal keybinding bar docked at the bottom."""

    def __init__(self) -> None:
        super().__init__(
            "[bold #e6edf3]^⏎[/] send   "
            "[bold #e6edf3]help[/] commands   "
            "[bold #e6edf3]keys[/] shortcuts   "
            "[bold #e6edf3]^q[/] quit",
            id="key-bar",
        )
