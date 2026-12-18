"""Hybrid bottom request composer: Antigravity-style command prompt + Ctrl+G form view."""

from __future__ import annotations

import mimetypes
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from textual import events, on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Button, Input, Select, Static, TextArea

from httpchat.commands import (
    CommandResult,
    RequestDraft,
    execute_prompt_command,
)
from httpchat.http_engine.curl_export import to_curl
from httpchat.http_engine.raw_http import format_bytes, serialize_raw_request
from httpchat.models import BodyMode, MultipartPart, RequestBody, RequestMessage
from httpchat.ui.widgets.autocomplete_popup import AutocompletePopup, PromptAutocompletePopup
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
    """Bottom request composer supporting Prompt Mode (default) and Form Mode (Ctrl+G)."""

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

        def __init__(self, file_mode: Literal["multipart", "binary"] = "multipart") -> None:
            super().__init__()
            self.file_mode = file_mode

    class CommandActionRequested(Message):
        """Emitted when a prompt command delegates an action to HttpChatApp."""

        def __init__(self, result: CommandResult) -> None:
            super().__init__()
            self.result = result

    def __init__(
        self,
        base_url: str = "",
        variables: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(id="composer")
        self._base_url = base_url
        self._variables: dict[str, str] = dict(variables or {})
        self._draft = RequestDraft()
        self._mode: Literal["prompt", "form"] = "prompt"
        self._preview_visible = False
        self._preview_curl_mode = False
        self._last_validation = ValidationResult()
        self._syncing_controls = False
        self._history: list[str] = []
        self._history_idx: int | None = None

    def compose(self) -> ComposeResult:
        # 1. Default Antigravity-style CLI Command Prompt + Live Raw Draft Preview
        with Vertical(id="prompt-mode-view"):
            with VerticalScroll(id="draft-preview-box"):
                yield Static("", id="draft-preview-text", markup=False)
            yield PromptAutocompletePopup()
            with Horizontal(id="prompt-input-box"):
                yield Static("httpchat >", id="prompt-sigil")
                yield Input(
                    placeholder='POST /login {"user":"alice"} or /header, /json, /send, /help',
                    id="prompt-input",
                )
                yield Static("Ctrl+Enter: Send  |  Ctrl+G: Form", id="prompt-hint")
            yield Static("", id="prompt-feedback", markup=False)

        # 2. Classic Form Composer (toggled via Ctrl+G or /gui)
        with Vertical(id="form-mode-view"):
            with Horizontal(id="composer-top-row"):
                yield Select(HTTP_METHODS, value="GET", allow_blank=False, id="method-select")
                yield Input(placeholder="/path or https://api.example.com/path", id="url-input")
                yield Button("Send [Ctrl+Enter]", id="send-btn", variant="primary")
                yield Button("Raw [Ctrl+P]", id="preview-btn")

            with Horizontal(id="composer-main-split"):
                with Vertical(id="composer-fields"):
                    with Horizontal(id="headers-row"):
                        yield Input(
                            placeholder="Header: Value (Tab to autocomplete, Enter to add)",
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
        self._apply_mode_visibility()
        self._sync_body_area_visibility()
        self.refresh_state()

    @property
    def mode(self) -> Literal["prompt", "form"]:
        return self._mode

    @property
    def preview_visible(self) -> bool:
        return self._preview_visible

    @property
    def draft(self) -> RequestDraft:
        return self._draft

    def set_mode(self, mode: Literal["prompt", "form"]) -> None:
        """Switch between Command Prompt mode and Form Composer mode."""
        if mode == self._mode:
            return
        if self._mode == "form":
            self._sync_form_to_draft()
        self._mode = mode
        if self._mode == "form":
            self._sync_draft_to_form()
        self._apply_mode_visibility()
        self.refresh_state()
        if self._mode == "prompt":
            self.query_one("#prompt-input", Input).focus()
        else:
            self.query_one("#url-input", Input).focus()

    def toggle_mode(self) -> Literal["prompt", "form"]:
        """Toggle between Command Prompt mode and Form Composer mode."""
        next_mode: Literal["prompt", "form"] = "form" if self._mode == "prompt" else "prompt"
        self.set_mode(next_mode)
        return next_mode

    def _apply_mode_visibility(self) -> None:
        prompt_view = self.query_one("#prompt-mode-view", Vertical)
        form_view = self.query_one("#form-mode-view", Vertical)
        prompt_view.display = self._mode == "prompt"
        form_view.display = self._mode == "form"
        feedback = self.query_one("#prompt-feedback", Static)
        feedback.display = bool(str(feedback.render()).strip())

    def set_context(self, base_url: str, variables: Mapping[str, str]) -> None:
        """Update base URL and template variables used for validation & preview."""
        self._base_url = base_url
        self._variables = dict(variables)
        self.refresh_state()

    def set_body(self, body: RequestBody) -> None:
        """Replace the current draft body (e.g. from BodyEditorModal)."""
        self._draft.body = body
        self._sync_draft_to_form()
        self.refresh_state()

    def toggle_preview(self) -> bool:
        """Toggle raw HTTP preview pane (in Form mode) or Raw/curl format (in Prompt mode)."""
        if self._mode == "prompt":
            self.toggle_preview_format()
            return True
        self._preview_visible = not self._preview_visible
        pane = self.query_one("#raw-preview-pane", Vertical)
        pane.set_class(self._preview_visible, "visible")
        self.refresh_state()
        return self._preview_visible

    def toggle_preview_format(self) -> None:
        """Switch live preview between raw HTTP wire format and curl command."""
        self._preview_curl_mode = not self._preview_curl_mode
        self.refresh_state()

    def add_header_from_line(self, raw_line: str) -> bool:
        """Parse 'Name: Value' and upsert into the draft headers."""
        if ":" not in raw_line:
            return False
        name, value = raw_line.split(":", 1)
        name = name.strip()
        value = value.strip()
        if not name:
            return False
        self._draft.set_header(name, value)
        self._render_headers_summary()
        self.refresh_state()
        return True

    def clear_headers(self) -> None:
        """Clear all custom headers in the draft."""
        self._draft.headers.clear()
        self._render_headers_summary()
        self.refresh_state()

    def attach_file(
        self,
        path: Path,
        field_name: str = "file",
        file_mode: Literal["multipart", "binary"] | None = None,
    ) -> None:
        """Attach a picked file to the draft as Binary or Multipart part."""
        target_mode = file_mode
        if target_mode is None:
            target_mode = "binary" if self._draft.body.mode == BodyMode.BINARY else "multipart"

        if target_mode == "binary":
            self._draft.body = RequestBody(mode=BodyMode.BINARY, file_path=str(path))
        else:
            guessed, _ = mimetypes.guess_type(path.name)
            parts = (
                list(self._draft.body.parts) if self._draft.body.mode == BodyMode.MULTIPART else []
            )
            parts.append(
                MultipartPart(
                    field_name=field_name,
                    file_path=str(path),
                    filename=path.name,
                    content_type=guessed or "application/octet-stream",
                )
            )
            self._draft.body = RequestBody(mode=BodyMode.MULTIPART, parts=parts)

        self._sync_draft_to_form()
        self._sync_body_area_visibility()
        self.refresh_state()

    def clear_attachments(self) -> None:
        """Reset binary and multipart attachments."""
        self._draft.body = RequestBody(mode=BodyMode.NONE)
        self._sync_draft_to_form()
        self._sync_body_area_visibility()
        self.refresh_state()

    def load_request(self, req: RequestMessage) -> None:
        """Populate the draft & controls from an existing RequestMessage (Duplicate)."""
        self._draft.method = req.method.upper()
        self._draft.url = req.url
        self._draft.headers = list(req.headers.items())
        self._draft.body = req.body.model_copy(deep=True)
        self._sync_draft_to_form()
        self.refresh_state()

    def _effective_header_items(self) -> list[tuple[str, str]]:
        items = list(self._draft.headers)
        if self._mode == "form":
            pending = self.query_one("#header-input", Input).value.strip()
            if ":" in pending:
                name, val = pending.split(":", 1)
                if name.strip():
                    items.append((name.strip(), val.strip()))
        return items

    def current_payload(self) -> tuple[str, str, dict[str, str], RequestBody]:
        """Extract current method, url, headers dict, and RequestBody."""
        if self._mode == "form":
            self._sync_form_to_draft()

        headers_dict: dict[str, str] = {}
        for k, v in self._effective_header_items():
            headers_dict[k] = v

        return (
            self._draft.method.upper(),
            self._draft.url.strip(),
            headers_dict,
            self._draft.body.model_copy(deep=True),
        )

    def _sync_form_to_draft(self) -> None:
        if self._syncing_controls:
            return
        method_val = self.query_one("#method-select", Select).value
        self._draft.method = str(method_val) if method_val is not None else "GET"
        self._draft.url = self.query_one("#url-input", Input).value.strip()
        mode_val = self.query_one("#body-mode-select", Select).value
        mode = BodyMode(str(mode_val)) if mode_val is not None else BodyMode.NONE
        body_text = self.query_one("#body-area", TextArea).text

        if mode == BodyMode.BINARY:
            self._draft.body = RequestBody(
                mode=BodyMode.BINARY,
                file_path=self._draft.body.file_path,
            )
        elif mode == BodyMode.MULTIPART:
            file_parts = [p for p in self._draft.body.parts if p.file_path is not None]
            for line in body_text.splitlines():
                line = line.strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip():
                        file_parts.append(MultipartPart(field_name=k.strip(), value=v.strip()))
            self._draft.body = RequestBody(mode=BodyMode.MULTIPART, parts=file_parts)
        elif mode == BodyMode.NONE:
            self._draft.body = RequestBody(mode=BodyMode.NONE)
        else:
            self._draft.body = RequestBody(mode=mode, content=body_text)

    def _sync_draft_to_form(self) -> None:
        self._syncing_controls = True
        try:
            self.query_one("#method-select", Select).value = self._draft.method.upper()
            self.query_one("#url-input", Input).value = self._draft.url
            self.query_one("#header-input", Input).value = ""
            self.query_one("#body-mode-select", Select).value = self._draft.body.mode.value
            text_val = (
                "\n".join(
                    f"{p.field_name}={p.value or ''}"
                    for p in self._draft.body.parts
                    if p.file_path is None
                )
                if self._draft.body.mode == BodyMode.MULTIPART
                else self._draft.body.content
            )
            self.query_one("#body-area", TextArea).load_text(text_val)
            self._render_headers_summary()
            self._sync_body_area_visibility()
        finally:
            self._syncing_controls = False

    def _render_headers_summary(self) -> None:
        summary = self.query_one("#headers-summary", Static)
        if not self._draft.headers:
            summary.update("Headers: (none)")
        else:
            formatted = "  |  ".join(f"{k}: {v}" for k, v in self._draft.headers)
            summary.update(f"Headers ({len(self._draft.headers)}): {formatted}")

    def _sync_body_area_visibility(self) -> None:
        mode = self._draft.body.mode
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
            fpath = self._draft.body.file_path
            if fpath and Path(fpath).is_file():
                size = Path(fpath).stat().st_size
                info_label.update(f"File: {Path(fpath).name} ({format_bytes(size)})")
            else:
                info_label.update(fpath or "No binary file selected")
        elif mode == BodyMode.MULTIPART:
            body_area.display = True
            pick_btn.display = True
            file_parts = [p for p in self._draft.body.parts if p.file_path is not None]
            if file_parts:
                names = ", ".join(p.filename or p.field_name for p in file_parts)
                info_label.update(f"Attached ({len(file_parts)}): {names}")
            else:
                info_label.update("Pick files with Ctrl+O or add key=value fields below")
        else:
            body_area.display = True
            pick_btn.display = False
            info_label.update(f"Editing {mode.value.upper()} payload")

    def _render_preview_text(
        self,
        method: str,
        url: str,
        headers_dict: dict[str, str],
        body: RequestBody,
    ) -> str:
        if self._preview_curl_mode:
            req_msg = RequestMessage(
                id="preview",
                method=method,
                url=url or self._base_url or "/",
                headers=headers_dict,
                body=body,
            )
            return to_curl(req_msg, mask_secrets=False)
        return serialize_raw_request(
            method=method,
            url=url,
            headers=headers_dict,
            body=body,
            base_url=self._base_url,
            variables=self._variables,
        )

    def refresh_state(self) -> ValidationResult:
        """Re-run pre-flight validation and update both Draft Preview and Form Preview."""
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

        if result.errors:
            first = result.errors[0]
            loc = f" (line {first.line}, col {first.column})" if first.line else ""
            status_text = f"✗ {first.message}{loc}"
            status_cls = "val-err"
            border_cls = "draft-err"
        elif result.warnings:
            first = result.warnings[0]
            loc = f" (line {first.line}, col {first.column})" if first.line else ""
            status_text = f"⚠ {first.message}{loc}"
            status_cls = "val-warn"
            border_cls = "draft-warn"
        else:
            status_text = "✓ Valid HTTP/1.1"
            status_cls = "val-ok"
            border_cls = "draft-ok"

        rendered_preview = self._render_preview_text(method, url, headers_dict, body)

        # Update Prompt Mode live draft preview box
        draft_box = self.query_one("#draft-preview-box", VerticalScroll)
        draft_box.remove_class("draft-ok", "draft-warn", "draft-err")
        draft_box.add_class(border_cls)
        draft_box.border_title = (
            "Draft Request · curl" if self._preview_curl_mode else "Draft Request · Raw HTTP/1.1"
        )
        draft_box.border_subtitle = status_text
        if not url and not self._base_url and not headers_dict and body.mode == BodyMode.NONE:
            self.query_one("#draft-preview-text", Static).update(
                f"{rendered_preview.strip()}\n"
                '# Tip: type  POST /login {"user":"alice"}  or  /header Accept: application/json'
            )
        else:
            self.query_one("#draft-preview-text", Static).update(rendered_preview.rstrip())

        # Update Form Mode validation bar & optional split preview
        val_bar = self.query_one("#validation-bar", Static)
        val_bar.remove_class("val-ok", "val-warn", "val-err")
        val_bar.add_class(status_cls)
        val_bar.update(
            f"{status_text}  |  Ctrl+Enter: Send  |  Ctrl+P: Raw Preview"
            if status_cls == "val-ok"
            else status_text
        )

        if self._preview_visible:
            title = self.query_one("#raw-preview-title", Static)
            title.update(
                "Live curl Preview" if self._preview_curl_mode else "Live Raw HTTP Preview"
            )
            self.query_one("#raw-preview-text", Static).update(rendered_preview)

        return result

    def trigger_send(self) -> None:
        """Validate and emit SendRequested if no blocking errors exist."""
        if self._mode == "form":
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

    def _set_prompt_feedback(self, message: str, is_error: bool = False) -> None:
        fb = self.query_one("#prompt-feedback", Static)
        fb.remove_class("val-err", "val-ok")
        if not message:
            fb.update("")
            fb.display = False
            return
        fb.add_class("val-err" if is_error else "val-ok")
        fb.update(message)
        fb.display = True

    @on(Input.Submitted, "#prompt-input")
    def _on_prompt_submitted(self, event: Input.Submitted) -> None:
        raw_line = event.value
        cleaned = raw_line.strip()
        if cleaned and (not self._history or self._history[-1] != cleaned):
            self._history.append(cleaned)
        self._history_idx = None

        event.input.value = ""
        self.query_one(PromptAutocompletePopup).dismiss()

        result = execute_prompt_command(raw_line, self._draft)
        if result.kind == "send":
            self._set_prompt_feedback("")
            self.trigger_send()
            return
        if result.kind == "toggle_preview_format":
            self._set_prompt_feedback(
                "Switched draft preview to "
                + ("Raw HTTP/1.1" if self._preview_curl_mode else "curl")
            )
            self.toggle_preview_format()
            return
        if result.kind == "toggle_gui":
            self._set_prompt_feedback("")
            self.toggle_mode()
            return
        if result.kind in {
            "open_body_editor",
            "open_file_picker",
            "open_state",
            "open_search",
            "open_export",
        }:
            self._set_prompt_feedback("")
            self.post_message(self.CommandActionRequested(result))
            return

        self._set_prompt_feedback(result.message, is_error=(result.kind == "error"))
        self._sync_draft_to_form()
        self.refresh_state()

    @on(PromptAutocompletePopup.PromptSuggestionAccepted)
    def _on_prompt_suggestion_accepted(
        self, event: PromptAutocompletePopup.PromptSuggestionAccepted
    ) -> None:
        prompt_inp = self.query_one("#prompt-input", Input)
        prompt_inp.value = event.suggestion.insert_text
        prompt_inp.cursor_position = len(prompt_inp.value)
        if prompt_inp.value.endswith((" ", ": ")):
            self.query_one(PromptAutocompletePopup).update_for_prompt(prompt_inp.value, self._draft)
        prompt_inp.focus()

    @on(Button.Pressed, "#send-btn")
    def _on_send_pressed(self) -> None:
        self.trigger_send()

    @on(Button.Pressed, "#preview-btn")
    def _on_preview_pressed(self) -> None:
        self.toggle_preview()

    @on(Button.Pressed, "#pick-file-btn")
    def _on_pick_file_pressed(self) -> None:
        file_mode: Literal["multipart", "binary"] = (
            "binary" if self._draft.body.mode == BodyMode.BINARY else "multipart"
        )
        self.post_message(self.PickFileRequested(file_mode))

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
        if self._syncing_controls:
            return
        if event.input.id == "prompt-input":
            self._history_idx = None
            self.query_one(PromptAutocompletePopup).update_for_prompt(event.value, self._draft)
            if event.value:
                self._set_prompt_feedback("")
            return
        if event.input.id == "header-input":
            self.query_one(AutocompletePopup).update_for_input(event.value)
        if self._mode == "form":
            self._sync_form_to_draft()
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
        prompt_inp = self.query_one("#prompt-input", Input)
        if prompt_inp.has_focus:
            p_popup = self.query_one(PromptAutocompletePopup)
            if p_popup.is_open:
                if event.key == "down":
                    p_popup.move_selection(1)
                    event.stop()
                    event.prevent_default()
                elif event.key == "up":
                    p_popup.move_selection(-1)
                    event.stop()
                    event.prevent_default()
                elif event.key == "tab":
                    p_popup.accept_current()
                    event.stop()
                    event.prevent_default()
                elif event.key == "escape":
                    p_popup.dismiss()
                    event.stop()
                    event.prevent_default()
                return

            if event.key == "up" and self._history:
                if self._history_idx is None:
                    self._history_idx = len(self._history) - 1
                else:
                    self._history_idx = max(0, self._history_idx - 1)
                prompt_inp.value = self._history[self._history_idx]
                prompt_inp.cursor_position = len(prompt_inp.value)
                event.stop()
                event.prevent_default()
                return
            if event.key == "down" and self._history_idx is not None:
                if self._history_idx < len(self._history) - 1:
                    self._history_idx += 1
                    prompt_inp.value = self._history[self._history_idx]
                else:
                    self._history_idx = None
                    prompt_inp.value = ""
                prompt_inp.cursor_position = len(prompt_inp.value)
                event.stop()
                event.prevent_default()
                return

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
        if self._syncing_controls:
            return
        if self._mode == "form":
            self._sync_form_to_draft()
        if event.select.id == "body-mode-select":
            self._sync_body_area_visibility()
        self.refresh_state()

    @on(TextArea.Changed)
    def _on_body_changed(self, event: TextArea.Changed) -> None:
        if self._syncing_controls or event.text_area.id != "body-area":
            return
        if self._mode == "form":
            self._sync_form_to_draft()
        self.refresh_state()
