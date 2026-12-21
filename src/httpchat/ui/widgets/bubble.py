"""Minimalist accent-bar chat bubble widgets for HTTP requests and responses."""

from __future__ import annotations

from rich.markup import escape
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Static

from httpchat.http_engine.raw_http import format_bytes
from httpchat.models import BodyMode, RequestMessage, ResponseMessage
from httpchat.session.state import CarryOverSuggestions
from httpchat.themes import DEFAULT_SCHEME, ColorScheme, active_scheme
from httpchat.ui.formatting import (
    detect_body_format,
    extract_raw_body_from_http,
    format_pretty_body,
    highlight_body,
)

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
) -> tuple[str, bool, int]:
    """Format headers and report (rendered_text, is_collapsible, hidden_when_collapsed)."""
    items = list(headers.items())
    if not items:
        return "", False, 0
    total_hidden = max(0, len(items) - DEFAULT_MAX_HEADERS)
    is_collapsible = total_hidden > 0
    if expanded or not is_collapsible:
        return "\n".join(f"{k}: {v}" for k, v in items), is_collapsible, total_hidden
    shown = items[:DEFAULT_MAX_HEADERS]
    return "\n".join(f"{k}: {v}" for k, v in shown), True, total_hidden


class MessageBubble(Vertical):
    """Base focusable, collapsible chat message block."""

    can_focus = True

    BINDINGS = [
        Binding("space", "toggle_expand", "Expand/Collapse All", show=False),
        Binding("enter", "toggle_expand", "Expand/Collapse All", show=False),
        Binding("h", "toggle_headers", "Expand/Collapse Headers", show=False),
        Binding("b", "toggle_body", "Expand/Collapse Body", show=False),
        Binding("f", "toggle_format", "Pretty/Raw Output", show=False),
    ]

    def __init__(
        self,
        message: RequestMessage | ResponseMessage,
        *,
        pretty_output: bool = True,
    ) -> None:
        super().__init__(id=f"bubble-{message.id}")
        self.message = message
        self.headers_expanded = False
        self.body_expanded = False
        self.pretty_output = pretty_output
        self._headers_collapsible = False
        self._body_collapsible = False

    @property
    def _is_collapsible(self) -> bool:
        return self._headers_collapsible or self._body_collapsible

    @property
    def expanded(self) -> bool:
        return (
            self._is_collapsible
            and ((not self._headers_collapsible) or self.headers_expanded)
            and ((not self._body_collapsible) or self.body_expanded)
        )

    def action_toggle_expand(self) -> None:
        """Toggle full vs. collapsed display for both headers and body."""
        if not self._is_collapsible:
            return
        target = not self.expanded
        if self._headers_collapsible:
            self.headers_expanded = target
        if self._body_collapsible:
            self.body_expanded = target
        self._sync_content()

    def action_toggle_headers(self) -> None:
        """Toggle full vs. collapsed display for headers independently."""
        if not self._headers_collapsible:
            return
        self.headers_expanded = not self.headers_expanded
        self._sync_content()

    def action_toggle_body(self) -> None:
        """Toggle full vs. collapsed display for body independently."""
        if not self._body_collapsible:
            return
        self.body_expanded = not self.body_expanded
        self._sync_content()

    def action_toggle_format(self) -> None:
        """Toggle pretty (formatted + highlighted) vs. raw body output."""
        self.pretty_output = not self.pretty_output
        self._sync_content()

    def set_pretty_output(self, pretty: bool) -> None:
        """Set whether this bubble displays pretty or raw body output."""
        self.pretty_output = pretty
        self._sync_content()

    def refresh_theme(self) -> None:
        """Re-render bubble markup and syntax highlighting with the active colorscheme."""
        self._sync_content()

    def on_click(self, event: events.Click) -> None:
        self.focus()
        if event.widget is None:
            return
        if event.widget.has_class("bubble-headers-toggle"):
            self.action_toggle_headers()
        elif event.widget.has_class("bubble-body-toggle"):
            self.action_toggle_body()

    def _sync_headers_section(
        self,
        headers: dict[str, str],
        hdrs_widget: Static,
        hdr_tog_widget: Static,
    ) -> None:
        headers_text, is_collapsible, hidden_hdrs = _format_headers_block(
            headers, self.headers_expanded
        )
        self._headers_collapsible = is_collapsible
        hdrs_widget.update(headers_text)
        hdrs_widget.display = bool(headers_text)

        if is_collapsible:
            if self.headers_expanded:
                hdr_tog_widget.update("▾ collapse headers — h")
            else:
                noun = "header" if hidden_hdrs == 1 else "headers"
                hdr_tog_widget.update(f"▸ +{hidden_hdrs} more {noun} — h")
            hdr_tog_widget.display = True
        else:
            hdr_tog_widget.display = False

    def _sync_body_section(
        self,
        raw_body: str,
        body_widget: Static,
        body_tog_widget: Static,
        *,
        fmt: str = "text",
        allow_format: bool = True,
    ) -> None:
        use_pretty = allow_format and self.pretty_output
        display_text = format_pretty_body(raw_body, fmt) if use_pretty else raw_body
        preview, was_truncated, hidden_lines, hidden_bytes = compute_collapsed_preview(display_text)
        self._body_collapsible = was_truncated
        shown_text = display_text if self.body_expanded else preview
        rendered = (
            highlight_body(shown_text, fmt, scheme=active_scheme(self))
            if use_pretty
            else shown_text
        )
        body_widget.update(rendered)
        body_widget.display = bool(raw_body)

        if was_truncated:
            if self.body_expanded:
                body_tog_widget.update("▾ collapse body — b")
            else:
                detail = (
                    f"{hidden_lines} lines / {format_bytes(hidden_bytes)} hidden"
                    if hidden_lines > 0
                    else f"{format_bytes(hidden_bytes)} hidden"
                )
                body_tog_widget.update(f"▸ show more ({detail}) — b")
            body_tog_widget.display = True
        else:
            body_tog_widget.display = False

    def _sync_content(self) -> None:
        raise NotImplementedError


class RequestBubble(MessageBubble):
    """Right-aligned outgoing HTTP request message."""

    def __init__(self, message: RequestMessage, *, pretty_output: bool = True) -> None:
        super().__init__(message, pretty_output=pretty_output)
        self.req = message

    def compose(self) -> ComposeResult:
        yield Static("", classes="bubble-header", id=f"hdr-{self.req.id}")
        yield Static("", classes="bubble-headers", id=f"hdrs-{self.req.id}", markup=False)
        yield Static(
            "",
            classes="bubble-toggle bubble-headers-toggle",
            id=f"hdr-tog-{self.req.id}",
            markup=False,
        )
        yield Static("", classes="bubble-body", id=f"body-{self.req.id}", markup=False)
        yield Static(
            "",
            classes="bubble-toggle bubble-body-toggle",
            id=f"body-tog-{self.req.id}",
            markup=False,
        )

    def on_mount(self) -> None:
        self._sync_content()

    def _body_text(self) -> str:
        body = self.req.body
        if body.mode == BodyMode.NONE:
            return ""
        if body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW}:
            return body.content
        if body.mode == BodyMode.BINARY:
            return f"binary: {body.file_path or 'none'} ({format_bytes(self.req.size_bytes)})"
        if body.mode == BodyMode.MULTIPART:
            part_desc = ", ".join(
                f"{p.field_name}={p.filename or p.file_path or p.value or ''}" for p in body.parts
            )
            return f"multipart: {part_desc}"
        return ""

    def _sync_content(self) -> None:
        hdr_widget = self.query_one(f"#hdr-{self.req.id}", Static)
        hdrs_widget = self.query_one(f"#hdrs-{self.req.id}", Static)
        hdr_tog_widget = self.query_one(f"#hdr-tog-{self.req.id}", Static)
        body_widget = self.query_one(f"#body-{self.req.id}", Static)
        body_tog_widget = self.query_one(f"#body-tog-{self.req.id}", Static)

        size_str = format_bytes(self.req.size_bytes) if self.req.size_bytes else "0 B"
        allow_format = self.req.body.mode in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW}
        raw_body = self.req.body.content if allow_format else self._body_text()
        fmt = (
            detect_body_format(raw_body, self.req.headers, body_mode=self.req.body.mode)
            if allow_format
            else "text"
        )
        s = active_scheme(self)
        fmt_badge = ""
        if allow_format and raw_body:
            if not self.pretty_output:
                fmt_badge = f"  ·  [{s.warning}]raw[/]"
            elif fmt != "text":
                fmt_badge = f"  ·  {escape(fmt)}"

        hdr_widget.update(
            f"[bold {s.accent}]{escape(f'{self.req.method} {self.req.url}')}[/]  "
            f"[{s.muted}]·  {size_str}{fmt_badge}  ·  {escape(self.req.id)}[/]"
        )

        self._sync_headers_section(self.req.headers, hdrs_widget, hdr_tog_widget)
        self._sync_body_section(
            raw_body,
            body_widget,
            body_tog_widget,
            fmt=fmt,
            allow_format=allow_format,
        )


class ResponseBubble(MessageBubble):
    """Left-aligned incoming HTTP response message."""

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
        *,
        pretty_output: bool = True,
    ) -> None:
        super().__init__(message, pretty_output=pretty_output)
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
    def _status_color(code: int, scheme: ColorScheme = DEFAULT_SCHEME) -> str:
        if 200 <= code < 300:
            return scheme.success
        if 300 <= code < 400:
            return scheme.accent
        if 400 <= code < 500:
            return scheme.warning
        return scheme.error

    def compose(self) -> ComposeResult:
        yield Static("", classes="bubble-header", id=f"hdr-{self.resp.id}")
        yield Static("", classes="bubble-headers", id=f"hdrs-{self.resp.id}", markup=False)
        yield Static(
            "",
            classes="bubble-toggle bubble-headers-toggle",
            id=f"hdr-tog-{self.resp.id}",
            markup=False,
        )
        yield Static("", classes="bubble-body", id=f"body-{self.resp.id}", markup=False)
        yield Static(
            "",
            classes="bubble-toggle bubble-body-toggle",
            id=f"body-tog-{self.resp.id}",
            markup=False,
        )
        if self.resp.file_info is not None:
            with Horizontal(classes="bubble-action-row", id=f"fcard-{self.resp.id}"):
                yield Static("s save", id=f"save-{self.resp.id}", classes="bubble-action-link")
                yield Static(
                    "d discard",
                    id=f"discard-{self.resp.id}",
                    classes="bubble-action-link",
                )
        if self.carryover is not None and not self.carryover.is_empty:
            yield Static(
                f"p pin ({escape(self.carryover.summary())})",
                id=f"pin-{self.resp.id}",
                classes="bubble-action-link",
            )

    def on_mount(self) -> None:
        self._sync_content()

    def refresh_file_card(self) -> None:
        """Re-render the file card after Save or Discard updates file_info."""
        self._sync_content()

    def mark_carryover_pinned(self) -> None:
        """Update the inline carry-over hint after pinning to session state."""
        self._carryover_pinned = True
        if self.carryover is not None and not self.carryover.is_empty:
            pin = self.query_one(f"#pin-{self.resp.id}", Static)
            pin.add_class("done")
            pin.update("✓ pinned to session")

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

    def on_click(self, event: events.Click) -> None:
        wid = event.widget.id if event.widget is not None else None
        if wid == f"save-{self.resp.id}":
            self.action_save_file()
        elif wid == f"discard-{self.resp.id}":
            self.action_discard_file()
        elif wid == f"pin-{self.resp.id}":
            self.action_pin_carryover()

    def _sync_content(self) -> None:
        hdr_widget = self.query_one(f"#hdr-{self.resp.id}", Static)
        hdrs_widget = self.query_one(f"#hdrs-{self.resp.id}", Static)
        hdr_tog_widget = self.query_one(f"#hdr-tog-{self.resp.id}", Static)
        body_widget = self.query_one(f"#body-{self.resp.id}", Static)
        body_tog_widget = self.query_one(f"#body-tog-{self.resp.id}", Static)

        s = active_scheme(self)
        color = self._status_color(self.resp.status_code, s)
        size_str = format_bytes(self.resp.size_bytes)

        if self.resp.file_info is not None:
            hdr_widget.update(
                f"[bold {color}]{escape(f'{self.resp.status_code} {self.resp.reason}')}[/]  "
                f"[{s.muted}]·  {self.resp.latency_ms}ms  ·  {size_str}"
                f"  ·  {escape(self.resp.id)}[/]"
            )
            self._sync_headers_section(self.resp.headers, hdrs_widget, hdr_tog_widget)
            fi = self.resp.file_info
            status_detail = (
                f"saved -> {fi.saved_path}" if fi.status == "saved" and fi.saved_path else fi.status
            )
            body_widget.update(
                f"file: {fi.filename} ({fi.content_type} · {format_bytes(fi.size_bytes)})  ·  "
                f"{status_detail}"
            )
            body_widget.display = True
            actions = self.query_one(f"#fcard-{self.resp.id}", Horizontal)
            actions.display = fi.status == "pending"
            self._body_collapsible = False
            body_tog_widget.display = False
            return

        extracted = extract_raw_body_from_http(self.resp.raw_http)
        raw_body = extracted if extracted is not None else self.resp.body
        fmt = detect_body_format(raw_body, self.resp.headers)
        fmt_badge = ""
        if raw_body:
            if not self.pretty_output:
                fmt_badge = f"  ·  [{s.warning}]raw[/]"
            elif fmt != "text":
                fmt_badge = f"  ·  {escape(fmt)}"

        hdr_widget.update(
            f"[bold {color}]{escape(f'{self.resp.status_code} {self.resp.reason}')}[/]  "
            f"[{s.muted}]·  {self.resp.latency_ms}ms  ·  {size_str}"
            f"{fmt_badge}  ·  {escape(self.resp.id)}[/]"
        )

        self._sync_headers_section(self.resp.headers, hdrs_widget, hdr_tog_widget)
        self._sync_body_section(
            raw_body,
            body_widget,
            body_tog_widget,
            fmt=fmt,
            allow_format=True,
        )
