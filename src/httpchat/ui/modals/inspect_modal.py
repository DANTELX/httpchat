"""Minimalist keyboard-first Inspect and Diff modals for chat bubbles."""

from __future__ import annotations

import difflib
from collections.abc import Sequence
from typing import Literal

from rich.markup import escape
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from httpchat.http_engine.curl_export import mask_header_value, to_curl
from httpchat.models import RequestMessage, ResponseMessage
from httpchat.themes import active_scheme


def mask_raw_http_headers(raw_http: str) -> str:
    """Mask sensitive header values in raw HTTP wire text while leaving the rest intact."""
    if not raw_http:
        return ""
    sep = "\r\n\r\n" if "\r\n\r\n" in raw_http else "\n\n"
    line_sep = "\r\n" if "\r\n" in raw_http else "\n"
    if sep in raw_http:
        head, body = raw_http.split(sep, 1)
    else:
        head, body = raw_http, ""

    head_lines = head.split(line_sep)
    if not head_lines:
        return raw_http

    masked_lines = [head_lines[0]]
    for line in head_lines[1:]:
        if ":" in line:
            name, val = line.split(":", 1)
            masked_lines.append(f"{name}: {mask_header_value(name, val.strip())}")
        else:
            masked_lines.append(line)

    rebuilt = line_sep.join(masked_lines)
    return f"{rebuilt}{sep}{body}" if sep in raw_http else rebuilt


def build_bubble_diff_lines(
    left: RequestMessage | ResponseMessage,
    right: RequestMessage | ResponseMessage,
) -> list[str]:
    """Compute a unified diff comparing headers and body of two chat messages."""
    left_lines = (left.raw_http or "").splitlines()
    right_lines = (right.raw_http or "").splitlines()
    return list(
        difflib.unified_diff(
            left_lines,
            right_lines,
            fromfile=f"{left.id} ({left.direction})",
            tofile=f"{right.id} ({right.direction})",
            lineterm="",
        )
    )


class InspectModal(ModalScreen[None]):
    """Minimalist modal showing raw HTTP wire format and curl command for a bubble."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
        Binding("tab", "toggle_view", "Raw/curl", priority=True),
        Binding("m", "toggle_mask", "Mask secrets", show=False),
        Binding("y", "copy_active", "Copy", show=False),
        Binding("j", "scroll_down", "Scroll Down", show=False),
        Binding("k", "scroll_up", "Scroll Up", show=False),
    ]

    def __init__(
        self,
        message: RequestMessage | ResponseMessage,
        related_request: RequestMessage | None = None,
    ) -> None:
        super().__init__()
        self._message = message
        self._related_request = message if isinstance(message, RequestMessage) else related_request
        self._view: Literal["raw", "curl"] = "raw"
        self._mask_secrets = True

    def compose(self) -> ComposeResult:
        with Vertical(id="inspect-dialog", classes="modal-dialog modal-wide"):
            yield Static(
                f"Inspect {self._message.direction} ({self._message.id})",
                classes="modal-title",
            )
            with Horizontal(classes="modal-bar"):
                yield Static("[raw]", id="inspect-tab-raw", classes="modal-tab active")
                yield Static("[curl]", id="inspect-tab-curl", classes="modal-tab")
                yield Static("", id="inspect-mask-state", classes="modal-tab")
            with VerticalScroll(classes="modal-scroll"):
                yield Static("", id="inspect-content-text", markup=False)
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]tab[/] raw/curl   [bold {s.text}]m[/] toggle mask   "
                f"[bold {s.text}]y[/] copy   [bold {s.text}]esc[/] close",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self._render_view()

    def _current_text(self) -> str:
        if self._view == "curl":
            if self._related_request is None:
                return "(no associated request)"
            return to_curl(self._related_request, mask_secrets=self._mask_secrets)
        raw = self._message.raw_http or "(no raw wire data)"
        return mask_raw_http_headers(raw) if self._mask_secrets else raw

    def _render_view(self) -> None:
        self.query_one("#inspect-tab-raw", Static).set_class(self._view == "raw", "active")
        self.query_one("#inspect-tab-curl", Static).set_class(self._view == "curl", "active")
        self.query_one("#inspect-mask-state", Static).update(
            f"secrets: {'masked' if self._mask_secrets else 'visible'}"
        )
        self.query_one("#inspect-content-text", Static).update(self._current_text())

    def on_click(self, event: events.Click) -> None:
        wid = event.widget.id if event.widget is not None else None
        if wid == "inspect-tab-raw":
            self._view = "raw"
            self._render_view()
        elif wid == "inspect-tab-curl":
            self._view = "curl"
            self._render_view()
        elif wid == "inspect-mask-state":
            self.action_toggle_mask()

    def action_toggle_view(self) -> None:
        self._view = "curl" if self._view == "raw" else "raw"
        self._render_view()

    def action_toggle_mask(self) -> None:
        self._mask_secrets = not self._mask_secrets
        self._render_view()

    def action_copy_active(self) -> None:
        self.app.copy_to_clipboard(self._current_text())
        self.app.notify(f"Copied {self._view} output to clipboard", title="Copied")

    def action_scroll_down(self) -> None:
        self.query_one(VerticalScroll).scroll_down(animate=False)

    def action_scroll_up(self) -> None:
        self.query_one(VerticalScroll).scroll_up(animate=False)

    def action_close(self) -> None:
        self.dismiss(None)


class DiffModal(ModalScreen[None]):
    """Minimalist modal comparing raw HTTP headers & body of two bubbles."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
        Binding("left_square_bracket", "prev_target", "Prev", show=False),
        Binding("right_square_bracket", "next_target", "Next", show=False),
        Binding("n", "next_target", "Next", show=False),
        Binding("p", "prev_target", "Prev", show=False),
        Binding("j", "scroll_down", "Scroll Down", show=False),
        Binding("k", "scroll_up", "Scroll Up", show=False),
    ]

    def __init__(
        self,
        base_message: RequestMessage | ResponseMessage,
        candidates: Sequence[RequestMessage | ResponseMessage],
    ) -> None:
        super().__init__()
        self._base = base_message
        self._candidates = [m for m in candidates if m.id != base_message.id]
        self._idx = 0
        for idx, m in enumerate(self._candidates):
            if m.direction == base_message.direction:
                self._idx = idx

    def compose(self) -> ComposeResult:
        with Vertical(id="diff-dialog", classes="modal-dialog modal-wide"):
            yield Static(f"Diff {self._base.id}", classes="modal-title")
            yield Static("", id="diff-target-bar", classes="modal-bar", markup=False)
            with VerticalScroll(classes="modal-scroll"):
                yield Static("", id="diff-output", markup=True)
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]n/p[/] or [bold {s.text}][ / ][/] switch target   "
                f"[bold {s.text}]esc[/] close",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self._render_diff()

    def _render_diff(self) -> None:
        s = active_scheme(self)
        bar = self.query_one("#diff-target-bar", Static)
        output = self.query_one("#diff-output", Static)
        if not self._candidates:
            bar.update("no other bubble to compare")
            output.update(f"[{s.muted}]Need at least two bubbles to diff.[/]")
            return

        other = self._candidates[self._idx]
        summary = (
            f"{other.id}: {other.method} {other.url}"
            if isinstance(other, RequestMessage)
            else f"{other.id}: {other.status_code} {other.reason}"
        )
        bar.update(
            f"comparing {self._base.id} ↔ {summary}  ({self._idx + 1}/{len(self._candidates)})"
        )

        diff_lines = build_bubble_diff_lines(self._base, other)
        if not diff_lines:
            output.update(f"[{s.success}]No differences between selected bubbles.[/]")
            return

        rendered: list[str] = []
        for line in diff_lines:
            escaped = escape(line)
            if line.startswith(("+++", "---", "@@")):
                rendered.append(f"[bold {s.accent}]{escaped}[/]")
            elif line.startswith("+"):
                rendered.append(f"[{s.success}]{escaped}[/]")
            elif line.startswith("-"):
                rendered.append(f"[{s.error}]{escaped}[/]")
            else:
                rendered.append(escaped)
        output.update("\n".join(rendered))

    def action_next_target(self) -> None:
        if self._candidates:
            self._idx = (self._idx + 1) % len(self._candidates)
            self._render_diff()

    def action_prev_target(self) -> None:
        if self._candidates:
            self._idx = (self._idx - 1) % len(self._candidates)
            self._render_diff()

    def action_scroll_down(self) -> None:
        self.query_one(VerticalScroll).scroll_down(animate=False)

    def action_scroll_up(self) -> None:
        self.query_one(VerticalScroll).scroll_up(animate=False)

    def action_close(self) -> None:
        self.dismiss(None)
