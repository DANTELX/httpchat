"""Top status bar showing active session, target host, recording status, and state counts."""

from __future__ import annotations

from urllib.parse import urlparse

from rich.markup import escape
from textual.widgets import Static


class StatusBar(Static):
    """Compact top status bar for httpchat."""

    def __init__(
        self,
        session_id: str,
        base_url: str = "",
        recording: bool = True,
        cookie_count: int = 0,
        header_count: int = 0,
        var_count: int = 0,
    ) -> None:
        super().__init__(id="status-bar")
        self._session_id = session_id
        self._base_url = base_url
        self._recording = recording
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
        recording: bool | None = None,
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
        if recording is not None:
            self._recording = recording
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
        target = self._base_url or "(any URL)"
        scheme = urlparse(self._base_url).scheme.lower() if self._base_url else ""
        tls_badge = "[green]TLS[/]" if scheme == "https" else ("[yellow]HTTP[/]" if scheme else "")
        rec_badge = "[bold red]● REC[/]" if self._recording else "[dim]○ PAUSED[/]"
        flight = "  [bold cyan]⏳ Sending...[/]" if self._in_flight else ""
        state_summary = (
            f"Cookies:{self._cookie_count}  Hdrs:{self._header_count}  Vars:{self._var_count}"
        )
        parts = [
            f"[bold][Session: {escape(self._session_id)}][/]",
            f"Target: [cyan]{escape(target)}[/]",
        ]
        if tls_badge:
            parts.append(tls_badge)
        parts.extend([state_summary, rec_badge])
        self.update("  |  ".join(parts) + flight)
