"""Chat bubble widgets for outgoing HTTP requests and incoming HTTP responses."""

from __future__ import annotations

from rich.markup import escape
from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, Static

from httpchat.http_engine.raw_http import format_bytes
from httpchat.models import BodyMode, RequestMessage, ResponseMessage
from httpchat.session.state import CarryOverSuggestions

DEFAULT_COLLAPSE_LINES = 15
DEFAULT_COLLAPSE_BYTES = 2048
DEFAULT_MAX_LINE_LEN = 220
DEFAULT_MAX_HEADERS = 8


def compute_collapsed_preview(
    text: str,
    max_lines: int = DEFAULT_COLLAPSE_LINES,
    max_bytes: int = DEFAULT_COLLAPSE_BYTES,
    max_line_len: int = DEFAULT_MAX_LINE_LEN,
) -> tuple[str, bool, int, int]:
    """Shorten long text bodies and report (preview, was_truncated, hidden_lines, hidden_bytes)."""
    if not text:
        return "", False, 0, 0

    total_bytes = len(text.encode("utf-8"))
    lines = text.splitlines()
    needs_line_trim = len(lines) > max_lines
    needs_byte_trim = total_bytes > max_bytes
    needs_single_line_trim = any(len(line) > max_line_len for line in lines[:max_lines])

    if not (needs_line_trim or needs_byte_trim or needs_single_line_trim):
        return text, False, 0, 0

    kept_lines: list[str] = []
    running_bytes = 0
    for line in lines[:max_lines]:
        if len(line) > max_line_len:
            line = line[:max_line_len] + "…"
        line_bytes = len(line.encode("utf-8")) + 1
        if kept_lines and running_bytes + line_bytes > max_bytes:
            break
        kept_lines.append(line)
        running_bytes += line_bytes

    if not kept_lines and lines:
        kept_lines.append(lines[0][:max_line_len] + "…")

    preview = "\n".join(kept_lines)
    hidden_lines = max(0, len(lines) - len(kept_lines))
    hidden_bytes = max(0, total_bytes - len(preview.encode("utf-8")))
    return preview, True, hidden_lines, hidden_bytes


def _format_headers_block(
    headers: dict[str, str],
    expanded: bool,
) -> tuple[str, int]:
    items = list(headers.items())
    if not items:
        return "", 0
    if expanded or len(items) <= DEFAULT_MAX_HEADERS:
        return "\n".join(f"{k}: {v}" for k, v in items), 0
    shown = items[:DEFAULT_MAX_HEADERS]
    hidden = len(items) - DEFAULT_MAX_HEADERS
    lines = [f"{k}: {v}" for k, v in shown]
    lines.append(f"… (+{hidden} more headers)")
    return "\n".join(lines), hidden


class MessageBubble(Vertical):
    """Base focusable, collapsible chat bubble widget."""

    can_focus = True

    BINDINGS = [
        Binding("space", "toggle_expand", "Expand/Collapse", show=False),
        Binding("enter", "toggle_expand", "Expand/Collapse", show=False),
    ]

    def __init__(self, message: RequestMessage | ResponseMessage) -> None:
        super().__init__(id=f"bubble-{message.id}")
        self.message = message
        self.expanded = False
        self._is_collapsible = False

    def action_toggle_expand(self) -> None:
        """Toggle full vs. collapsed body & header display."""
        if not self._is_collapsible:
            return
        self.expanded = not self.expanded
        self._sync_content()

    def on_click(self, event: events.Click) -> None:
        self.focus()
        if event.widget is not None and event.widget.has_class("bubble-toggle"):
            self.action_toggle_expand()

    def _sync_content(self) -> None:
        raise NotImplementedError


class RequestBubble(MessageBubble):
    """Right-aligned outgoing HTTP request bubble."""

    def __init__(self, message: RequestMessage) -> None:
        super().__init__(message)
        self.req = message

    def compose(self) -> ComposeResult:
        yield Static("", classes="bubble-header", id=f"hdr-{self.req.id}")
        yield Static("", classes="bubble-headers", id=f"hdrs-{self.req.id}", markup=False)
        yield Static("", classes="bubble-body", id=f"body-{self.req.id}", markup=False)
        yield Static("", classes="bubble-toggle", id=f"tog-{self.req.id}", markup=False)

    def on_mount(self) -> None:
        self._sync_content()

    def _body_text(self) -> str:
        body = self.req.body
        if body.mode == BodyMode.NONE:
            return ""
        if body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW}:
            return body.content
        if body.mode == BodyMode.BINARY:
            return (
                f"[Binary file: {body.file_path or 'none'} | {format_bytes(self.req.size_bytes)}]"
            )
        if body.mode == BodyMode.MULTIPART:
            part_desc = ", ".join(
                f"{p.field_name}={p.filename or p.file_path or p.value or ''}" for p in body.parts
            )
            return f"[Multipart: {part_desc}]"
        return ""

    def _sync_content(self) -> None:
        hdr_widget = self.query_one(f"#hdr-{self.req.id}", Static)
        hdrs_widget = self.query_one(f"#hdrs-{self.req.id}", Static)
        body_widget = self.query_one(f"#body-{self.req.id}", Static)
        tog_widget = self.query_one(f"#tog-{self.req.id}", Static)

        size_str = format_bytes(self.req.size_bytes) if self.req.size_bytes else "0 B"
        hdr_widget.update(
            f"[bold cyan]{escape(f'[{self.req.method} {self.req.url}]')}[/]  "
            f"[dim]{size_str}  ({escape(self.req.id)})[/]"
        )

        headers_text, hidden_hdrs = _format_headers_block(self.req.headers, self.expanded)
        hdrs_widget.update(headers_text)
        hdrs_widget.display = bool(headers_text)

        raw_body = self._body_text()
        preview, was_truncated, hidden_lines, hidden_bytes = compute_collapsed_preview(raw_body)
        self._is_collapsible = was_truncated or hidden_hdrs > 0

        if self.expanded:
            body_widget.update(raw_body)
        else:
            body_widget.update(preview)
        body_widget.display = bool(raw_body)

        if self._is_collapsible:
            if self.expanded:
                tog_widget.update("[▾ Collapse — press Space/Enter]")
            else:
                detail = (
                    f"{hidden_lines} lines / {format_bytes(hidden_bytes)} hidden"
                    if was_truncated
                    else f"{hidden_hdrs} headers hidden"
                )
                tog_widget.update(f"[▸ Show more ({detail}) — press Space/Enter to expand]")
            tog_widget.display = True
        else:
            tog_widget.display = False


class ResponseBubble(MessageBubble):
    """Left-aligned incoming HTTP response bubble."""

    class SaveRequested(Message):
        """Emitted when the user chooses to save a binary response payload."""

        def __init__(self, bubble: ResponseBubble) -> None:
            super().__init__()
            self.bubble = bubble

    class DiscardRequested(Message):
        """Emitted when the user chooses to discard a binary response payload."""

        def __init__(self, bubble: ResponseBubble) -> None:
            super().__init__()
            self.bubble = bubble

    class PinCarryOverRequested(Message):
        """Emitted when the user pins detected cookies/tokens to session state."""

        def __init__(self, bubble: ResponseBubble) -> None:
            super().__init__()
            self.bubble = bubble

    BINDINGS = [
        *MessageBubble.BINDINGS,
        Binding("s", "save_file", "Save File", show=False),
        Binding("d", "discard_file", "Discard File", show=False),
        Binding("p", "pin_carryover", "Pin to Session", show=False),
    ]

    def __init__(
        self,
        message: ResponseMessage,
        carryover: CarryOverSuggestions | None = None,
    ) -> None:
        super().__init__(message)
        self.resp = message
        self.carryover = carryover
        self._carryover_pinned = False
        self.add_class(self._status_class(message.status_code))

    @staticmethod
    def _status_class(code: int) -> str:
        if 200 <= code < 300:
            return "status-2xx"
        if 300 <= code < 400:
            return "status-3xx"
        if 400 <= code < 500:
            return "status-4xx"
        if 500 <= code < 600:
            return "status-5xx"
        return "status-err"

    @staticmethod
    def _status_color(code: int) -> str:
        if 200 <= code < 300:
            return "green"
        if 300 <= code < 400:
            return "cyan"
        if 400 <= code < 500:
            return "yellow"
        return "red"

    def compose(self) -> ComposeResult:
        yield Static("", classes="bubble-header", id=f"hdr-{self.resp.id}")
        yield Static("", classes="bubble-headers", id=f"hdrs-{self.resp.id}", markup=False)
        yield Static("", classes="bubble-body", id=f"body-{self.resp.id}", markup=False)
        if self.resp.file_info is not None:
            with Horizontal(classes="file-card-actions", id=f"fcard-{self.resp.id}"):
                yield Button("[s] Save to disk...", id=f"save-{self.resp.id}", variant="primary")
                yield Button("[d] Discard payload", id=f"discard-{self.resp.id}", variant="warning")
        if self.carryover is not None and not self.carryover.is_empty:
            with Horizontal(classes="carryover-row", id=f"carry-{self.resp.id}"):
                yield Button(
                    f"[p] Pin to session ({self.carryover.summary()})",
                    id=f"pin-{self.resp.id}",
                    variant="success",
                )
        yield Static("", classes="bubble-toggle", id=f"tog-{self.resp.id}", markup=False)

    def on_mount(self) -> None:
        self._sync_content()

    def refresh_file_card(self) -> None:
        """Re-render the file card after Save or Discard updates file_info."""
        self._sync_content()

    def mark_carryover_pinned(self) -> None:
        """Update the carry-over prompt after pinning to session state."""
        self._carryover_pinned = True
        if self.carryover is not None and not self.carryover.is_empty:
            btn = self.query_one(f"#pin-{self.resp.id}", Button)
            btn.label = "✓ Pinned to session"
            btn.disabled = True

    def action_save_file(self) -> None:
        if self.resp.file_info is not None and self.resp.file_info.status == "pending":
            self.post_message(self.SaveRequested(self))

    def action_discard_file(self) -> None:
        if self.resp.file_info is not None and self.resp.file_info.status == "pending":
            self.post_message(self.DiscardRequested(self))

    def action_pin_carryover(self) -> None:
        if (
            not self._carryover_pinned
            and self.carryover is not None
            and not self.carryover.is_empty
        ):
            self.post_message(self.PinCarryOverRequested(self))

    @on(Button.Pressed)
    def _on_file_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == f"save-{self.resp.id}":
            self.action_save_file()
        elif event.button.id == f"discard-{self.resp.id}":
            self.action_discard_file()
        elif event.button.id == f"pin-{self.resp.id}":
            self.action_pin_carryover()

    def _sync_content(self) -> None:
        hdr_widget = self.query_one(f"#hdr-{self.resp.id}", Static)
        hdrs_widget = self.query_one(f"#hdrs-{self.resp.id}", Static)
        body_widget = self.query_one(f"#body-{self.resp.id}", Static)
        tog_widget = self.query_one(f"#tog-{self.resp.id}", Static)

        color = self._status_color(self.resp.status_code)
        size_str = format_bytes(self.resp.size_bytes)
        hdr_widget.update(
            f"[dim]({escape(self.resp.id)})[/] "
            f"[bold {color}]{escape(f'[{self.resp.status_code} {self.resp.reason}]')}[/]  "
            f"[dim]{self.resp.latency_ms}ms  {size_str}[/]"
        )

        headers_text, hidden_hdrs = _format_headers_block(self.resp.headers, self.expanded)
        hdrs_widget.update(headers_text)
        hdrs_widget.display = bool(headers_text)

        if self.resp.file_info is not None:
            fi = self.resp.file_info
            status_detail = (
                f"Saved to {fi.saved_path}"
                if fi.status == "saved" and fi.saved_path
                else fi.status.capitalize()
            )
            body_widget.update(
                f"[File: {fi.filename} | {fi.content_type} | {format_bytes(fi.size_bytes)}]\n"
                f"Status: {status_detail}"
            )
            body_widget.display = True
            actions = self.query_one(f"#fcard-{self.resp.id}", Horizontal)
            is_pending = fi.status == "pending"
            actions.display = is_pending
            self._is_collapsible = hidden_hdrs > 0
            tog_widget.display = False
            return

        preview, was_truncated, hidden_lines, hidden_bytes = compute_collapsed_preview(
            self.resp.body
        )
        self._is_collapsible = was_truncated or hidden_hdrs > 0

        if self.expanded:
            body_widget.update(self.resp.body)
        else:
            body_widget.update(preview)
        body_widget.display = bool(self.resp.body)

        if self._is_collapsible:
            if self.expanded:
                tog_widget.update("[▾ Collapse — press Space/Enter]")
            else:
                detail = (
                    f"{hidden_lines} lines / {format_bytes(hidden_bytes)} hidden"
                    if was_truncated
                    else f"{hidden_hdrs} headers hidden"
                )
                tog_widget.update(f"[▸ Show more ({detail}) — press Space/Enter to expand]")
            tog_widget.display = True
        else:
            tog_widget.display = False
