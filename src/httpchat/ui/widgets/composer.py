"""Guided bottom request composer with live validation and raw HTTP preview."""

from __future__ import annotations

import mimetypes
from collections.abc import Mapping
from pathlib import Path

from textual import events, on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, Input, Select, Static, TextArea

from httpchat.http_engine.curl_export import to_curl
from httpchat.http_engine.raw_http import format_bytes, serialize_raw_request
from httpchat.models import BodyMode, MultipartPart, RequestBody, RequestMessage
from httpchat.ui.widgets.autocomplete_popup import AutocompletePopup
from httpchat.validator.engine import ValidationResult, validate_request

HTTP_METHODS: list[tuple[str, str]] = [
    ("GET", "GET"),
    ("POST", "POST"),
    ("PUT", "PUT"),
    ("PATCH", "PATCH"),
    ("DELETE", "DELETE"),
    ("HEAD", "HEAD"),
    ("OPTIONS", "OPTIONS"),
]

BODY_MODES: list[tuple[str, str]] = [
    ("None", BodyMode.NONE.value),
    ("JSON", BodyMode.JSON.value),
    ("Form URL-Encoded", BodyMode.FORM.value),
    ("Multipart/File", BodyMode.MULTIPART.value),
    ("Raw Text", BodyMode.RAW.value),
    ("Binary File", BodyMode.BINARY.value),
]


class Composer(Vertical):
    """Interactive bottom request composer with live validation and preview."""

    class SendRequested(Message):
        """Emitted when the user triggers sending the composed request."""

        def __init__(
            self,
            method: str,
            url: str,
            headers: dict[str, str],
            body: RequestBody,
        ) -> None:
            super().__init__()
            self.method = method
            self.url = url
            self.headers = headers
            self.body = body

    class PickFileRequested(Message):
        """Emitted when the user requests opening the file picker."""

    def __init__(
        self,
        base_url: str = "",
        variables: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(id="composer")
        self._base_url = base_url
        self._variables: dict[str, str] = dict(variables or {})
        self._headers: list[tuple[str, str]] = []
        self._preview_visible = False
        self._preview_curl_mode = False
        self._binary_file_path: str | None = None
        self._multipart_parts: list[MultipartPart] = []
        self._last_validation = ValidationResult()

    def compose(self) -> ComposeResult:
        with Horizontal(id="composer-top-row"):
            yield Select(HTTP_METHODS, value="GET", allow_blank=False, id="method-select")
            yield Input(placeholder="/path or https://api.example.com/path", id="url-input")
            yield Button("Send [Ctrl+Enter]", id="send-btn", variant="primary")
            yield Button("Raw [Ctrl+P]", id="preview-btn")

        with Horizontal(id="composer-main-split"):
            with Vertical(id="composer-fields"):
                with Horizontal(id="headers-row"):
                    yield Input(
                        placeholder="Add header: Key: Value (Tab to autocomplete, Enter to add)",
                        id="header-input",
                    )
                    yield Button("+ Add", id="add-header-btn")
                yield AutocompletePopup()
                yield Static("Headers: (none)", id="headers-summary", markup=False)
                with Horizontal(id="body-controls-row"):
                    yield Select(
                        BODY_MODES,
                        value=BodyMode.NONE.value,
                        allow_blank=False,
                        id="body-mode-select",
                    )
                    yield Static("No body", id="body-info-label", markup=False)
                    yield Button("Pick File [Ctrl+O]", id="pick-file-btn")
                yield TextArea("", id="body-area")

            with Vertical(id="raw-preview-pane"):
                yield Static("Live Raw HTTP Preview", id="raw-preview-title", markup=False)
                yield Static("", id="raw-preview-text", markup=False)

        yield Static("✓ Valid HTTP/1.1", id="validation-bar", classes="val-ok", markup=False)

    def on_mount(self) -> None:
        self._sync_body_area_visibility()
        self.refresh_state()

    def set_context(self, base_url: str, variables: Mapping[str, str]) -> None:
        """Update base URL and template variables used for validation & preview."""
        self._base_url = base_url
        self._variables = dict(variables)
        self.refresh_state()

    def toggle_preview(self) -> bool:
        """Toggle the live raw HTTP preview split pane."""
        self._preview_visible = not self._preview_visible
        pane = self.query_one("#raw-preview-pane", Vertical)
        pane.set_class(self._preview_visible, "visible")
        self.refresh_state()
        return self._preview_visible

    def toggle_preview_format(self) -> None:
        """Switch live preview between raw HTTP wire format and curl command."""
        self._preview_curl_mode = not self._preview_curl_mode
        self.refresh_state()

    @property
    def preview_visible(self) -> bool:
        return self._preview_visible

    def add_header_from_line(self, raw_line: str) -> bool:
        """Parse 'Name: Value' and append to the composer headers."""
        if ":" not in raw_line:
            return False
        name, value = raw_line.split(":", 1)
        name = name.strip()
        value = value.strip()
        if not name:
            return False
        self._headers.append((name, value))
        self._render_headers_summary()
        self.refresh_state()
        return True

    def clear_headers(self) -> None:
        """Clear all custom headers in the composer."""
        self._headers.clear()
        self._render_headers_summary()
        self.refresh_state()

    def _effective_header_items(self) -> list[tuple[str, str]]:
        items = list(self._headers)
        pending = self.query_one("#header-input", Input).value.strip()
        if ":" in pending:
            name, val = pending.split(":", 1)
            if name.strip():
                items.append((name.strip(), val.strip()))
        return items

    def current_payload(self) -> tuple[str, str, dict[str, str], RequestBody]:
        """Extract current method, url, headers dict, and RequestBody from controls."""
        method_val = self.query_one("#method-select", Select).value
        method = str(method_val) if method_val is not None else "GET"
        url = self.query_one("#url-input", Input).value.strip()
        mode_val = self.query_one("#body-mode-select", Select).value
        mode = BodyMode(str(mode_val)) if mode_val is not None else BodyMode.NONE
        body_text = self.query_one("#body-area", TextArea).text

        if mode == BodyMode.BINARY:
            body = RequestBody(mode=mode, file_path=self._binary_file_path)
        elif mode == BodyMode.MULTIPART:
            parts = list(self._multipart_parts)
            # Also parse optional key=value lines from body-area if entered
            for line in body_text.splitlines():
                line = line.strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip():
                        parts.append(MultipartPart(field_name=k.strip(), value=v.strip()))
            body = RequestBody(mode=BodyMode.MULTIPART, parts=parts)
        elif mode == BodyMode.NONE:
            body = RequestBody(mode=BodyMode.NONE)
        else:
            body = RequestBody(mode=mode, content=body_text)

        headers_dict: dict[str, str] = {}
        for k, v in self._effective_header_items():
            headers_dict[k] = v

        return method, url, headers_dict, body

    def attach_file(self, path: Path, field_name: str = "file") -> None:
        """Attach a picked file to the composer as Binary or Multipart part."""
        mode_val = self.query_one("#body-mode-select", Select).value
        mode = BodyMode(str(mode_val)) if mode_val is not None else BodyMode.NONE
        if mode not in {BodyMode.BINARY, BodyMode.MULTIPART}:
            mode = BodyMode.MULTIPART
            self.query_one("#body-mode-select", Select).value = BodyMode.MULTIPART.value

        if mode == BodyMode.BINARY:
            self._binary_file_path = str(path)
        else:
            guessed, _ = mimetypes.guess_type(path.name)
            self._multipart_parts.append(
                MultipartPart(
                    field_name=field_name,
                    file_path=str(path),
                    filename=path.name,
                    content_type=guessed or "application/octet-stream",
                )
            )
        self._sync_body_area_visibility()
        self.refresh_state()

    def clear_attachments(self) -> None:
        """Reset binary and multipart attachments."""
        self._binary_file_path = None
        self._multipart_parts.clear()
        self._sync_body_area_visibility()
        self.refresh_state()

    def load_request(self, req: RequestMessage) -> None:
        """Populate the composer from an existing RequestMessage (Duplicate to Composer)."""
        self.query_one("#method-select", Select).value = req.method.upper()
        self.query_one("#url-input", Input).value = req.url
        self._headers = list(req.headers.items())
        self.query_one("#header-input", Input).value = ""
        self.query_one("#body-mode-select", Select).value = req.body.mode.value
        self._binary_file_path = req.body.file_path
        self._multipart_parts = [p for p in req.body.parts if p.file_path is not None]
        text_fields = "\n".join(
            f"{p.field_name}={p.value or ''}" for p in req.body.parts if p.file_path is None
        )
        self.query_one("#body-area", TextArea).load_text(
            text_fields if req.body.mode == BodyMode.MULTIPART else req.body.content
        )
        self._render_headers_summary()
        self._sync_body_area_visibility()
        self.refresh_state()

    def _render_headers_summary(self) -> None:
        summary = self.query_one("#headers-summary", Static)
        if not self._headers:
            summary.update("Headers: (none)")
        else:
            formatted = "  |  ".join(f"{k}: {v}" for k, v in self._headers)
            summary.update(f"Headers ({len(self._headers)}): {formatted}")

    def _sync_body_area_visibility(self) -> None:
        mode_val = self.query_one("#body-mode-select", Select).value
        mode = BodyMode(str(mode_val)) if mode_val is not None else BodyMode.NONE
        body_area = self.query_one("#body-area", TextArea)
        info_label = self.query_one("#body-info-label", Static)
        pick_btn = self.query_one("#pick-file-btn", Button)
        if mode == BodyMode.NONE:
            body_area.display = False
            pick_btn.display = False
            info_label.update("No body")
        elif mode == BodyMode.BINARY:
            body_area.display = False
            pick_btn.display = True
            if self._binary_file_path and Path(self._binary_file_path).is_file():
                size = Path(self._binary_file_path).stat().st_size
                info_label.update(
                    f"File: {Path(self._binary_file_path).name} ({format_bytes(size)})"
                )
            else:
                info_label.update(self._binary_file_path or "No binary file selected")
        elif mode == BodyMode.MULTIPART:
            body_area.display = True
            pick_btn.display = True
            if self._multipart_parts:
                names = ", ".join(p.filename or p.field_name for p in self._multipart_parts)
                info_label.update(f"Attached ({len(self._multipart_parts)}): {names}")
            else:
                info_label.update("Pick files with Ctrl+O or add key=value fields below")
        else:
            body_area.display = True
            pick_btn.display = False
            info_label.update(f"Editing {mode.value.upper()} payload")

    def refresh_state(self) -> ValidationResult:
        """Re-run pre-flight validation and update the live raw preview."""
        method, url, headers_dict, body = self.current_payload()
        header_items = self._effective_header_items()
        result = validate_request(
            method=method,
            url=url,
            headers=header_items,
            body=body,
            base_url=self._base_url,
            variables=self._variables,
        )
        self._last_validation = result

        val_bar = self.query_one("#validation-bar", Static)
        val_bar.remove_class("val-ok", "val-warn", "val-err")
        if result.errors:
            first = result.errors[0]
            loc = f" (line {first.line}, col {first.column})" if first.line else ""
            val_bar.add_class("val-err")
            val_bar.update(f"✗ {first.message}{loc}")
        elif result.warnings:
            first = result.warnings[0]
            loc = f" (line {first.line}, col {first.column})" if first.line else ""
            val_bar.add_class("val-warn")
            val_bar.update(f"⚠ {first.message}{loc}")
        else:
            val_bar.add_class("val-ok")
            val_bar.update("✓ Valid HTTP/1.1  |  Ctrl+Enter: Send  |  Ctrl+P: Raw Preview")

        if self._preview_visible:
            title = self.query_one("#raw-preview-title", Static)
            preview = self.query_one("#raw-preview-text", Static)
            if self._preview_curl_mode:
                title.update("Live curl Preview")
                req_msg = RequestMessage(
                    id="preview",
                    method=method,
                    url=url or self._base_url or "/",
                    headers=headers_dict,
                    body=body,
                )
                preview.update(to_curl(req_msg, mask_secrets=False))
            else:
                title.update("Live Raw HTTP Preview")
                raw = serialize_raw_request(
                    method=method,
                    url=url,
                    headers=headers_dict,
                    body=body,
                    base_url=self._base_url,
                    variables=self._variables,
                )
                preview.update(raw)

        return result

    def trigger_send(self) -> None:
        """Validate and emit SendRequested if no blocking errors exist."""
        header_input = self.query_one("#header-input", Input)
        if header_input.value.strip() and self.add_header_from_line(header_input.value.strip()):
            header_input.value = ""

        result = self.refresh_state()
        if not result.is_valid:
            first = result.errors[0]
            self.app.notify(first.message, title="Validation Error", severity="error")
            return

        method, url, headers_dict, body = self.current_payload()
        self.post_message(self.SendRequested(method, url, headers_dict, body))

    @on(Button.Pressed, "#send-btn")
    def _on_send_pressed(self) -> None:
        self.trigger_send()

    @on(Button.Pressed, "#preview-btn")
    def _on_preview_pressed(self) -> None:
        self.toggle_preview()

    @on(Button.Pressed, "#pick-file-btn")
    def _on_pick_file_pressed(self) -> None:
        self.post_message(self.PickFileRequested())

    @on(Button.Pressed, "#add-header-btn")
    def _on_add_header_pressed(self) -> None:
        inp = self.query_one("#header-input", Input)
        if self.add_header_from_line(inp.value):
            inp.value = ""
        else:
            self.app.notify("Enter header as 'Name: Value'", severity="warning")

    @on(Input.Submitted, "#header-input")
    def _on_header_submitted(self, event: Input.Submitted) -> None:
        popup = self.query_one(AutocompletePopup)
        if popup.is_open and ":" not in event.value:
            popup.accept_current()
            return
        if self.add_header_from_line(event.value):
            event.input.value = ""
            popup.dismiss()

    @on(Input.Submitted, "#url-input")
    def _on_url_submitted(self) -> None:
        self.trigger_send()

    @on(Input.Changed)
    def _on_any_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "header-input":
            self.query_one(AutocompletePopup).update_for_input(event.value)
        self.refresh_state()

    @on(AutocompletePopup.SuggestionAccepted)
    def _on_suggestion_accepted(self, event: AutocompletePopup.SuggestionAccepted) -> None:
        header_input = self.query_one("#header-input", Input)
        if event.mode == "name":
            header_input.value = f"{event.value}: "
            header_input.cursor_position = len(header_input.value)
            self.query_one(AutocompletePopup).update_for_input(header_input.value)
        else:
            header_input.value = f"{event.header_name}: {event.value}"
            header_input.cursor_position = len(header_input.value)
        header_input.focus()
        self.refresh_state()

    def on_key(self, event: events.Key) -> None:
        header_input = self.query_one("#header-input", Input)
        popup = self.query_one(AutocompletePopup)
        if not header_input.has_focus or not popup.is_open:
            return
        if event.key == "down":
            popup.move_selection(1)
            event.stop()
            event.prevent_default()
        elif event.key == "up":
            popup.move_selection(-1)
            event.stop()
            event.prevent_default()
        elif event.key == "tab":
            popup.accept_current()
            event.stop()
            event.prevent_default()
        elif event.key == "escape":
            popup.dismiss()
            event.stop()
            event.prevent_default()

    @on(Select.Changed)
    def _on_any_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "body-mode-select":
            self._sync_body_area_visibility()
        self.refresh_state()

    @on(TextArea.Changed)
    def _on_body_changed(self) -> None:
        self.refresh_state()
