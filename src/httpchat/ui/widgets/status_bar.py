"""Minimalist top status bar and quiet bottom keybinding bar."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

from rich.markup import escape
from textual.widgets import Static

from httpchat.themes import ColorScheme, active_scheme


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

    def refresh_theme(self) -> None:
        """Re-render status bar markup using the active colorscheme."""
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
        s = active_scheme(self)
        target = self._base_url or "any url"
        scheme = urlparse(self._base_url).scheme.lower() if self._base_url else ""
        tls_tag = "tls" if scheme == "https" else ("http" if scheme else "")
        fmt_badge = f"[{s.muted}]pretty[/]" if self._pretty_output else f"[{s.warning}]raw[/]"
        save_badge = (
            f"[{s.success}]auto-save[/]" if self._autosave else f"[{s.warning}]auto-save paused[/]"
        )
        flight = f"   [bold {s.accent}]sending…[/]" if self._in_flight else ""

        meta = [
            f"[bold {s.accent}]httpchat[/]  [bold {s.text}]{escape(self._session_id)}[/]",
            f"[{s.accent_soft}]{escape(target)}[/]"
            + (f" [{s.muted}]({tls_tag})[/]" if tls_tag else ""),
            (
                f"[{s.muted}]cookies:{self._cookie_count}  "
                f"hdrs:{self._header_count}  vars:{self._var_count}[/]"
            ),
            fmt_badge,
            save_badge,
        ]
        self.update("  ·  ".join(meta) + flight)


def _render_keybar(mode: Literal["prompt", "bubble", "viewport"], scheme: ColorScheme) -> str:
    key = scheme.text
    if mode == "bubble":
        return (
            f"[bold {key}]j/k[/] move   "
            f"[bold {key}]h/b[/] expand   "
            f"[bold {key}]f[/] pretty/raw   "
            f"[bold {key}]i[/] inspect   "
            f"[bold {key}]c[/] curl   "
            f"[bold {key}]r[/] reuse   "
            f"[bold {key}]v[/] diff   "
            f"[bold {key}]Esc[/] prompt"
        )
    if mode == "viewport":
        return (
            f"[bold {key}]Up/Down[/] scroll   "
            f"[bold {key}]j/k[/] bubbles   "
            f"[bold {key}]Esc[/] prompt   "
            f"[bold {key}]Ctrl+Q[/] quit"
        )
    return (
        f"[bold {key}]Ctrl+Enter[/] send   "
        f"[bold {key}]Ctrl+Up[/] bubbles   "
        f"[bold {key}]help[/] commands   "
        f"[bold {key}]keys[/] shortcuts   "
        f"[bold {key}]Ctrl+Q[/] quit"
    )


class KeyBar(Static):
    """Quiet context-aware 1-line terminal keybinding bar docked at the bottom."""

    def __init__(self) -> None:
        self._mode: Literal["prompt", "bubble", "viewport"] = "prompt"
        super().__init__(_render_keybar("prompt", active_scheme()), id="key-bar")

    def on_mount(self) -> None:
        self._refresh_text()

    def refresh_theme(self) -> None:
        """Re-render keybar hints using the active colorscheme."""
        self._refresh_text()

    def _refresh_text(self) -> None:
        self.update(_render_keybar(self._mode, active_scheme(self)))

    @property
    def mode(self) -> Literal["prompt", "bubble", "viewport"]:
        return self._mode

    def set_mode(self, mode: Literal["prompt", "bubble", "viewport"]) -> None:
        """Update footer hints to match the currently focused region."""
        if mode == self._mode:
            return
        self._mode = mode
        self._refresh_text()
