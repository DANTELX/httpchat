"""Inspection and Diff modals for chat message bubbles."""

from __future__ import annotations

import difflib
from collections.abc import Sequence

from rich.markup import escape
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Label, Select, Static, TabbedContent, TabPane

from httpchat.http_engine.curl_export import mask_header_value, to_curl
from httpchat.models import RequestMessage, ResponseMessage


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
    """Modal showing raw HTTP wire format and curl command for a chat bubble."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
    ]

    def __init__(
        self,
        message: RequestMessage | ResponseMessage,
        related_request: RequestMessage | None = None,
    ) -> None:
        super().__init__()
        self._message = message
        self._related_request = message if isinstance(message, RequestMessage) else related_request
        self._mask_secrets = True

    def compose(self) -> ComposeResult:
        with Vertical(id="inspect-dialog", classes="modal-dialog modal-wide"):
            yield Label(
                f"Inspect {self._message.direction.capitalize()} ({self._message.id})",
                classes="modal-title",
            )
            yield Checkbox("Mask sensitive headers", value=True, id="inspect-mask-cb")
            with TabbedContent():
                with (
                    TabPane("Raw Wire Format", id="tab-raw"),
                    VerticalScroll(classes="inspect-scroll"),
                ):
                    yield Static("", id="inspect-raw-text", markup=False)
                with (
                    TabPane("curl Command", id="tab-curl"),
                    VerticalScroll(classes="inspect-scroll"),
                ):
                    yield Static("", id="inspect-curl-text", markup=False)
            with Horizontal(classes="modal-actions"):
                yield Button("Copy curl", id="inspect-copy-curl-btn", variant="primary")
                yield Button("Copy Raw", id="inspect-copy-raw-btn")
                yield Button("Close [Esc]", id="inspect-close-btn")

    def on_mount(self) -> None:
        self._render_views()

    def _current_raw(self) -> str:
        raw = self._message.raw_http or "(no raw wire data)"
        return mask_raw_http_headers(raw) if self._mask_secrets else raw

    def _current_curl(self) -> str:
        if self._related_request is None:
            return "(no associated request)"
        return to_curl(self._related_request, mask_secrets=self._mask_secrets)

    def _render_views(self) -> None:
        self.query_one("#inspect-raw-text", Static).update(self._current_raw())
        self.query_one("#inspect-curl-text", Static).update(self._current_curl())

    @on(Checkbox.Changed, "#inspect-mask-cb")
    def _on_mask_changed(self, event: Checkbox.Changed) -> None:
        self._mask_secrets = event.value
        self._render_views()

    @on(Button.Pressed, "#inspect-copy-curl-btn")
    def _on_copy_curl(self) -> None:
        self.app.copy_to_clipboard(self._current_curl())
        self.app.notify("Copied curl command to clipboard", title="Copied")

    @on(Button.Pressed, "#inspect-copy-raw-btn")
    def _on_copy_raw(self) -> None:
        self.app.copy_to_clipboard(self._current_raw())
        self.app.notify("Copied raw HTTP to clipboard", title="Copied")

    @on(Button.Pressed, "#inspect-close-btn")
    def _on_close_btn(self) -> None:
        self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


class DiffModal(ModalScreen[None]):
    """Modal comparing the raw HTTP headers & body of two bubbles."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
    ]

    def __init__(
        self,
        base_message: RequestMessage | ResponseMessage,
        candidates: Sequence[RequestMessage | ResponseMessage],
    ) -> None:
        super().__init__()
        self._base = base_message
        self._candidates = [m for m in candidates if m.id != base_message.id]
        self._by_id = {m.id: m for m in self._candidates}

    def compose(self) -> ComposeResult:
        options: list[tuple[str, str]] = []
        default_id: str | None = None
        for m in self._candidates:
            summary = (
                f"{m.id}: {m.method} {m.url}"
                if isinstance(m, RequestMessage)
                else f"{m.id}: {m.status_code} {m.reason}"
            )
            options.append((summary, m.id))
            if m.direction == self._base.direction:
                default_id = m.id

        if default_id is None and options:
            default_id = options[0][1]

        with Vertical(id="diff-dialog", classes="modal-dialog modal-wide"):
            yield Label(f"Diff Bubble: {self._base.id}", classes="modal-title")
            if options:
                yield Select(
                    options,
                    value=default_id,
                    allow_blank=False,
                    id="diff-target-select",
                )
            with VerticalScroll(classes="inspect-scroll"):
                yield Static("", id="diff-output", markup=True)
            with Horizontal(classes="modal-actions"):
                yield Button("Close [Esc]", id="diff-close-btn", variant="primary")

    def on_mount(self) -> None:
        self._render_diff()

    @on(Select.Changed, "#diff-target-select")
    def _on_target_changed(self) -> None:
        self._render_diff()

    def _render_diff(self) -> None:
        output = self.query_one("#diff-output", Static)
        if not self._candidates:
            output.update("[dim]Need at least two bubbles to diff.[/]")
            return
        sel = self.query_one("#diff-target-select", Select).value
        other = self._by_id.get(str(sel))
        if other is None:
            output.update("[dim]Select a target bubble to compare.[/]")
            return

        diff_lines = build_bubble_diff_lines(self._base, other)
        if not diff_lines:
            output.update("[green]No differences between selected bubbles.[/]")
            return

        rendered: list[str] = []
        for line in diff_lines:
            escaped = escape(line)
            if line.startswith(("+++", "---", "@@")):
                rendered.append(f"[bold cyan]{escaped}[/]")
            elif line.startswith("+"):
                rendered.append(f"[green]{escaped}[/]")
            elif line.startswith("-"):
                rendered.append(f"[red]{escaped}[/]")
            else:
                rendered.append(escaped)
        output.update("\n".join(rendered))

    @on(Button.Pressed, "#diff-close-btn")
    def _on_close_btn(self) -> None:
        self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)
