"""Minimalist bottom command prompt with live raw HTTP / curl draft strip."""

from __future__ import annotations

import mimetypes
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from rich.markup import escape
from textual import events, on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Input, Static

from httpchat.commands import (
    CommandResult,
    RequestDraft,
    execute_prompt_command,
)
from httpchat.http_engine.curl_export import to_curl
from httpchat.http_engine.raw_http import serialize_raw_request
from httpchat.models import BodyMode, MultipartPart, RequestBody, RequestMessage
from httpchat.themes import active_scheme
from httpchat.ui.widgets.autocomplete_popup import PromptAutocompletePopup
from httpchat.validator.engine import ValidationResult, validate_request


class Composer(Vertical):
    """Minimalist terminal command prompt + live raw HTTP draft preview."""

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

    class CommandActionRequested(Message):
        """Emitted when a prompt command delegates a modal/app action."""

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
        self._preview_curl_mode = False
        self._recent_urls: list[str] = []
        self._history: list[str] = []
        self._history_idx: int | None = None

    def compose(self) -> ComposeResult:
        yield Static("DRAFT · HTTP/1.1", id="draft-header")
        with VerticalScroll(id="draft-scroll"):
            yield Static("", id="draft-preview-text", markup=False)
        yield PromptAutocompletePopup()
        with Horizontal(id="prompt-row"):
            yield Static("> ", id="prompt-sigil")
            yield Input(
                placeholder="Type a command or help...",
                id="prompt-input",
            )
        yield Static("", id="prompt-feedback", markup=False)

    def on_mount(self) -> None:
        self.query_one("#prompt-feedback", Static).display = False
        self.refresh_state()

    @property
    def draft(self) -> RequestDraft:
        return self._draft

    @property
    def preview_curl_mode(self) -> bool:
        return self._preview_curl_mode

    def set_context(
        self,
        base_url: str,
        variables: Mapping[str, str],
        recent_urls: list[str] | None = None,
    ) -> None:
        """Update base URL, template variables, and recent URLs for validation & completion."""
        self._base_url = base_url
        self._variables = dict(variables)
        if recent_urls is not None:
            self._recent_urls = list(recent_urls)
        self.refresh_state()

    def record_recent_url(self, url: str) -> None:
        """Track a sent URL for url autocomplete."""
        cleaned = url.strip()
        if cleaned and cleaned not in self._recent_urls:
            self._recent_urls.append(cleaned)

    def set_body(self, body: RequestBody) -> None:
        """Replace the current draft body."""
        self._draft.body = body
        self.refresh_state()

    def toggle_preview_format(self) -> bool:
        """Toggle live draft preview between Raw HTTP/1.1 and curl."""
        self._preview_curl_mode = not self._preview_curl_mode
        self.refresh_state()
        return self._preview_curl_mode

    def attach_file(
        self,
        path: Path,
        field_name: str = "file",
        file_mode: Literal["multipart", "binary"] | None = None,
    ) -> None:
        """Attach a picked file to the draft as Binary or Multipart part."""
        target_mode = file_mode or (
            "binary" if self._draft.body.mode == BodyMode.BINARY else "multipart"
        )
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
        self.refresh_state()

    def load_request(self, req: RequestMessage) -> None:
        """Populate the draft from an existing RequestMessage (Duplicate)."""
        self._draft.method = req.method.upper()
        self._draft.url = req.url
        self._draft.headers = list(req.headers.items())
        self._draft.body = req.body.model_copy(deep=True)
        self.refresh_state()

    def current_payload(self) -> tuple[str, str, dict[str, str], RequestBody]:
        """Extract current method, url, headers dict, and RequestBody."""
        return (
            self._draft.method.upper(),
            self._draft.url.strip(),
            self._draft.headers_dict(),
            self._draft.body.model_copy(deep=True),
        )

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
        """Re-run pre-flight validation and update the live draft strip."""
        method, url, headers_dict, body = self.current_payload()
        result = validate_request(
            method=method,
            url=url,
            headers=self._draft.headers,
            body=body,
            base_url=self._base_url,
            variables=self._variables,
        )

        s = active_scheme(self)
        if result.errors:
            first = result.errors[0]
            loc = f" (line {first.line}, col {first.column})" if first.line else ""
            status_markup = f"[{s.error}]✗ {escape(first.message + loc)}[/]"
        elif result.warnings:
            first = result.warnings[0]
            loc = f" (line {first.line}, col {first.column})" if first.line else ""
            status_markup = f"[{s.warning}]⚠ {escape(first.message + loc)}[/]"
        else:
            status_markup = f"[{s.success}]✓ valid[/]"

        mode_label = "DRAFT · curl" if self._preview_curl_mode else "DRAFT · HTTP/1.1"
        self.query_one("#draft-header", Static).update(
            f"[bold {s.text}]{mode_label}[/]   {status_markup}"
        )

        rendered = self._render_preview_text(method, url, headers_dict, body).rstrip()
        self.query_one("#draft-preview-text", Static).update(rendered)
        return result

    def refresh_theme(self) -> None:
        """Re-render draft header and open autocomplete popup with the active colorscheme."""
        self.refresh_state()
        self.query_one(PromptAutocompletePopup).refresh_theme()

    def show_feedback(self, message: str, *, is_error: bool = False) -> None:
        """Display a status or error message in the composer feedback line."""
        self._set_prompt_feedback(message, is_error=is_error)

    def trigger_send(self) -> None:
        """Validate and emit SendRequested if no blocking errors exist."""
        result = self.refresh_state()
        if not result.is_valid:
            first = result.errors[0]
            self._set_prompt_feedback(first.message, is_error=True)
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
            fmt = "Raw HTTP/1.1" if self._preview_curl_mode else "curl"
            self._set_prompt_feedback(f"draft preview: {fmt}")
            self.toggle_preview_format()
            return
        if result.kind in {
            "open_body_editor",
            "open_file_picker",
            "open_state",
            "open_search",
            "open_export",
            "open_help",
            "toggle_output_format",
            "toggle_autosave",
            "set_theme",
            "quit",
        }:
            self._set_prompt_feedback("")
            self.post_message(self.CommandActionRequested(result))
            return

        self._set_prompt_feedback(result.message, is_error=(result.kind == "error"))
        self.refresh_state()

    @on(PromptAutocompletePopup.PromptSuggestionAccepted)
    def _on_prompt_suggestion_accepted(
        self, event: PromptAutocompletePopup.PromptSuggestionAccepted
    ) -> None:
        prompt_inp = self.query_one("#prompt-input", Input)
        prompt_inp.value = event.suggestion.insert_text
        prompt_inp.cursor_position = len(prompt_inp.value)
        if prompt_inp.value.endswith((" ", ": ", "/")):
            self.query_one(PromptAutocompletePopup).update_for_prompt(
                prompt_inp.value,
                self._draft,
                recent_urls=self._recent_urls,
            )
        prompt_inp.focus()

    @on(Input.Changed, "#prompt-input")
    def _on_prompt_changed(self, event: Input.Changed) -> None:
        self._history_idx = None
        self.query_one(PromptAutocompletePopup).update_for_prompt(
            event.value,
            self._draft,
            recent_urls=self._recent_urls,
        )
        if event.value:
            self._set_prompt_feedback("")

    def on_key(self, event: events.Key) -> None:
        prompt_inp = self.query_one("#prompt-input", Input)
        if not prompt_inp.has_focus:
            return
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

        if event.key == "pageup":
            self.app.query_one("#chat-viewport").scroll_page_up(animate=False)
            event.stop()
            event.prevent_default()
            return
        if event.key == "pagedown":
            self.app.query_one("#chat-viewport").scroll_page_down(animate=False)
            event.stop()
            event.prevent_default()
            return

        if event.key == "up" and self._history:
            self._history_idx = (
                len(self._history) - 1
                if self._history_idx is None
                else max(0, self._history_idx - 1)
            )
            prompt_inp.value = self._history[self._history_idx]
            prompt_inp.cursor_position = len(prompt_inp.value)
            event.stop()
            event.prevent_default()
        elif event.key == "down" and self._history_idx is not None:
            if self._history_idx < len(self._history) - 1:
                self._history_idx += 1
                prompt_inp.value = self._history[self._history_idx]
            else:
                self._history_idx = None
                prompt_inp.value = ""
            prompt_inp.cursor_position = len(prompt_inp.value)
            event.stop()
            event.prevent_default()
