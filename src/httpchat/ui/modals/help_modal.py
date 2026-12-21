"""Minimalist Help & Keyboard Shortcuts modal invoked by help and keys."""

from __future__ import annotations

from typing import Literal

from rich.markup import escape
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from httpchat.commands import COMMANDS
from httpchat.themes import ColorScheme, active_scheme

_SHORTCUT_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "Global",
        (
            ("Ctrl+Enter", "Validate and send current draft request"),
            ("Ctrl+P", "Toggle live draft preview between Raw HTTP/1.1 and curl"),
            ("Ctrl+S", "Open Session State, Cookies, Headers & Snapshots"),
            ("Ctrl+F", "Search current or all saved session transcripts"),
            ("Ctrl+E", "Export session (Markdown / .http / JSONL) or Replay"),
            ("Ctrl+O", "Open visual file picker to attach multipart/binary file"),
            ("Ctrl+Up / Ctrl+Down", "Jump to bubbles and step up/down (returns to prompt)"),
            ("Ctrl+Q", "Quit httpchat"),
        ),
    ),
    (
        "Command Prompt",
        (
            ("Enter", "Execute command or HTTP shorthand"),
            ("Tab", "Accept highlighted command, header, or file path"),
            ("Up / Down", "Navigate autocomplete or recall command history"),
            ("PageUp / PageDown", "Scroll chat history while staying in prompt"),
            ("Esc", "Dismiss autocomplete popup"),
        ),
    ),
    (
        "Focused Chat Bubble",
        (
            ("j / k  or  [ / ]", "Focus next / previous chat bubble"),
            ("G / End", "Scroll to the latest bubble at the bottom"),
            ("h", "Expand or collapse truncated headers"),
            ("b", "Expand or collapse truncated body"),
            ("f", "Toggle pretty (formatted + highlighted) vs. raw body"),
            ("Space / Enter", "Expand or collapse both headers and body"),
            ("i", "Inspect exact raw wire format and curl command"),
            ("c", "Copy request as curl (secrets masked by default)"),
            ("r", "Load request back into the draft prompt"),
            ("v", "Unified diff against another message bubble"),
            ("p", "Pin detected Set-Cookie / Bearer token into session state"),
            ("s / d", "Save binary download to disk or discard payload"),
            ("Esc", "Return focus to command prompt"),
        ),
    ),
    (
        "Modals",
        (
            ("1 / 2 / 3", "Switch tabs in State or Help modals"),
            ("Tab / Shift+Tab", "Switch focus or cycle Export format"),
            ("Ctrl+T", "Cycle Body Editor mode or toggle Export secret mask"),
            ("Ctrl+S", "Apply and close Body Editor (terminal-safe alternative to Ctrl+Enter)"),
            ("Backspace / Ctrl+Up", "Go to parent directory in File Picker"),
            ("Esc", "Return from add-input to table, or close active modal"),
        ),
    ),
)


def _render_commands_text(scheme: ColorScheme) -> str:
    lines: list[str] = [
        f"[bold {scheme.accent}]HTTP Shorthands[/]",
        f"  [bold {scheme.text}]{'METHOD /path [json]':<32}[/]  "
        "Set method, path, and optional JSON body",
        f"  [bold {scheme.text}]{'https://host/path or /path':<32}[/]  "
        "Set target URL or relative path directly",
        "",
        f"[bold {scheme.accent}]Commands[/]",
    ]
    for spec in COMMANDS:
        alias_str = f" ({', '.join(spec.aliases)})" if spec.aliases else ""
        left = f"{spec.usage}{alias_str}"
        lines.append(
            f"  [bold {scheme.text}]{escape(f'{left:<34}')}[/]  {escape(spec.description)}"
        )
    return "\n".join(lines)


def _render_shortcuts_text(scheme: ColorScheme) -> str:
    lines: list[str] = []
    for group_name, entries in _SHORTCUT_GROUPS:
        lines.append(f"[bold {scheme.accent}]{escape(group_name)}[/]")
        for key, desc in entries:
            lines.append(f"  [bold {scheme.text}]{escape(f'{key:<18}')}[/]  {escape(desc)}")
        lines.append("")
    return "\n".join(lines).rstrip()


class HelpModal(ModalScreen[None]):
    """Minimalist reference modal for all prompt commands and keyboard shortcuts."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
        Binding("tab", "toggle_tab", "Switch Tab", priority=True),
        Binding("1", "show_commands", "Commands", show=False),
        Binding("2", "show_shortcuts", "Shortcuts", show=False),
        Binding("j", "scroll_down", "Scroll Down", show=False),
        Binding("k", "scroll_up", "Scroll Up", show=False),
    ]

    def __init__(self, initial_tab: Literal["commands", "shortcuts"] = "commands") -> None:
        super().__init__()
        self._tab: Literal["commands", "shortcuts"] = initial_tab

    def compose(self) -> ComposeResult:
        with Vertical(id="help-dialog", classes="modal-dialog modal-wide"):
            yield Static("httpchat Reference", classes="modal-title")
            with Horizontal(classes="modal-bar"):
                yield Static("[1] commands", id="help-tab-commands", classes="modal-tab")
                yield Static("[2] shortcuts", id="help-tab-shortcuts", classes="modal-tab")
            with VerticalScroll(classes="modal-scroll", id="help-scroll"):
                yield Static("", id="help-content", markup=True)
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]1/2[/] or [bold {s.text}]Tab[/] switch tab   "
                f"[bold {s.text}]Up/Down[/] scroll   [bold {s.text}]Esc[/] close",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self._render_tab()
        self.query_one("#help-scroll", VerticalScroll).focus()

    def _render_tab(self) -> None:
        self.query_one("#help-tab-commands", Static).set_class(
            self._tab == "commands",
            "active",
        )
        self.query_one("#help-tab-shortcuts", Static).set_class(
            self._tab == "shortcuts",
            "active",
        )
        s = active_scheme(self)
        content = self.query_one("#help-content", Static)
        if self._tab == "commands":
            content.update(_render_commands_text(s))
        else:
            content.update(_render_shortcuts_text(s))
        self.query_one("#help-scroll", VerticalScroll).scroll_home(animate=False)

    def on_click(self, event: events.Click) -> None:
        wid = event.widget.id if event.widget is not None else None
        if wid == "help-tab-commands":
            self.action_show_commands()
        elif wid == "help-tab-shortcuts":
            self.action_show_shortcuts()

    def action_show_commands(self) -> None:
        self._tab = "commands"
        self._render_tab()

    def action_show_shortcuts(self) -> None:
        self._tab = "shortcuts"
        self._render_tab()

    def action_toggle_tab(self) -> None:
        self._tab = "shortcuts" if self._tab == "commands" else "commands"
        self._render_tab()

    def action_scroll_down(self) -> None:
        self.query_one("#help-scroll", VerticalScroll).scroll_down(animate=False)

    def action_scroll_up(self) -> None:
        self.query_one("#help-scroll", VerticalScroll).scroll_up(animate=False)

    def action_close(self) -> None:
        self.dismiss(None)
