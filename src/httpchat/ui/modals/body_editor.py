"""Multiline body editor modal invoked by /json, /form, /raw, or /body."""

from __future__ import annotations

import json

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Select, Static, TextArea

from httpchat.models import BodyMode, RequestBody

_EDITOR_MODES: list[tuple[str, str]] = [
    ("JSON", BodyMode.JSON.value),
    ("Form URL-Encoded", BodyMode.FORM.value),
    ("Raw Text", BodyMode.RAW.value),
    ("None", BodyMode.NONE.value),
]


class BodyEditorModal(ModalScreen[RequestBody | None]):
    """Modal editor for composing multiline JSON, Form, or Raw HTTP request bodies."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
        Binding("ctrl+enter", "apply", "Apply", priority=True),
    ]

    def __init__(
        self,
        initial_body: RequestBody | None = None,
        initial_mode: BodyMode | None = None,
    ) -> None:
        super().__init__()
        base = initial_body or RequestBody()
        mode = initial_mode or base.mode
        if mode not in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW, BodyMode.NONE}:
            mode = BodyMode.JSON
        self._mode = mode
        self._content = base.content

    def compose(self) -> ComposeResult:
        with Vertical(id="body-editor-dialog", classes="modal-dialog modal-wide"):
            yield Label("Edit Request Body", classes="modal-title")
            yield Select(
                _EDITOR_MODES,
                value=self._mode.value,
                allow_blank=False,
                id="body-editor-mode",
            )
            yield TextArea(self._content, id="body-editor-area")
            yield Static("", id="body-editor-status", markup=False)
            with Horizontal(classes="modal-actions"):
                yield Button("Apply [Ctrl+Enter]", id="body-apply-btn", variant="primary")
                yield Button("Cancel [Esc]", id="body-cancel-btn")

    def on_mount(self) -> None:
        self._validate()
        self.query_one("#body-editor-area", TextArea).focus()

    def _validate(self) -> bool:
        mode = BodyMode(str(self.query_one("#body-editor-mode", Select).value))
        text = self.query_one("#body-editor-area", TextArea).text
        status = self.query_one("#body-editor-status", Static)
        status.remove_class("val-ok", "val-err")

        if mode == BodyMode.JSON and text.strip():
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                status.add_class("val-err")
                status.update(f"✗ Invalid JSON: {exc.msg} (line {exc.lineno}, col {exc.colno})")
                return False

        status.add_class("val-ok")
        status.update(f"✓ {mode.value.upper()} payload ready ({len(text.encode('utf-8'))} B)")
        return True

    @on(Select.Changed, "#body-editor-mode")
    def _on_mode_changed(self) -> None:
        self._validate()

    @on(TextArea.Changed, "#body-editor-area")
    def _on_text_changed(self) -> None:
        self._validate()

    @on(Button.Pressed, "#body-apply-btn")
    def _on_apply_pressed(self) -> None:
        self.action_apply()

    @on(Button.Pressed, "#body-cancel-btn")
    def _on_cancel_pressed(self) -> None:
        self.dismiss(None)

    def action_apply(self) -> None:
        mode = BodyMode(str(self.query_one("#body-editor-mode", Select).value))
        text = self.query_one("#body-editor-area", TextArea).text
        if mode == BodyMode.NONE:
            self.dismiss(RequestBody(mode=BodyMode.NONE))
            return
        self.dismiss(RequestBody(mode=mode, content=text))

    def action_cancel(self) -> None:
        self.dismiss(None)
