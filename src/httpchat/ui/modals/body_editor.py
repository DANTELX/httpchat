"""Minimalist multiline body editor modal invoked by json, form, raw, or body."""

from __future__ import annotations

import json

from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Static, TextArea

from httpchat.models import BodyMode, RequestBody
from httpchat.themes import active_scheme

_EDITOR_MODES: tuple[BodyMode, ...] = (BodyMode.JSON, BodyMode.FORM, BodyMode.RAW, BodyMode.NONE)


class BodyEditorModal(ModalScreen[RequestBody | None]):
    """Keyboard-first modal for composing multiline JSON, Form, or Raw bodies."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
        Binding("ctrl+s", "apply", "Apply", priority=True),
        Binding("ctrl+enter", "apply", "Apply", priority=True),
        Binding("ctrl+t", "cycle_mode", "Cycle Mode", priority=True),
    ]

    def __init__(
        self,
        initial_body: RequestBody | None = None,
        initial_mode: BodyMode | None = None,
    ) -> None:
        super().__init__()
        base = initial_body or RequestBody()
        mode = initial_mode or base.mode
        if mode not in {BodyMode.JSON, BodyMode.FORM, BodyMode.RAW}:
            mode = BodyMode.JSON
        self._mode = mode
        self._content = base.content

    def compose(self) -> ComposeResult:
        with Vertical(id="body-editor-dialog", classes="modal-dialog modal-wide"):
            yield Static("Edit Request Body", classes="modal-title")
            with Horizontal(classes="modal-bar"):
                yield Static("json", id="bmode-json", classes="modal-tab")
                yield Static("form", id="bmode-form", classes="modal-tab")
                yield Static("raw", id="bmode-raw", classes="modal-tab")
                yield Static("none", id="bmode-none", classes="modal-tab")
            yield TextArea(self._content, id="body-editor-area")
            yield Static("", id="body-editor-status", classes="modal-status", markup=False)
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]Ctrl+S[/] or [bold {s.text}]Ctrl+Enter[/] apply   "
                f"[bold {s.text}]Ctrl+T[/] mode   [bold {s.text}]Esc[/] cancel",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self._sync_mode_tabs()
        self._validate()
        self.query_one("#body-editor-area", TextArea).focus()

    def _sync_mode_tabs(self) -> None:
        for mode in _EDITOR_MODES:
            self.query_one(f"#bmode-{mode.value}", Static).set_class(
                self._mode == mode,
                "active",
            )

    def _validate(self) -> bool:
        text = self.query_one("#body-editor-area", TextArea).text
        status = self.query_one("#body-editor-status", Static)
        status.remove_class("val-ok", "val-err")

        if self._mode == BodyMode.JSON and text.strip():
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                status.add_class("val-err")
                status.update(f"✗ invalid json: {exc.msg} (line {exc.lineno}, col {exc.colno})")
                return False

        status.add_class("val-ok")
        status.update(f"✓ {self._mode.value} payload ({len(text.encode('utf-8'))} B)")
        return True

    def on_click(self, event: events.Click) -> None:
        wid = event.widget.id if event.widget is not None else None
        for mode in _EDITOR_MODES:
            if wid == f"bmode-{mode.value}":
                self._mode = mode
                self._sync_mode_tabs()
                self._validate()

    def action_cycle_mode(self) -> None:
        idx = _EDITOR_MODES.index(self._mode)
        self._mode = _EDITOR_MODES[(idx + 1) % len(_EDITOR_MODES)]
        self._sync_mode_tabs()
        self._validate()

    @on(TextArea.Changed, "#body-editor-area")
    def _on_text_changed(self) -> None:
        self._validate()

    def action_apply(self) -> None:
        text = self.query_one("#body-editor-area", TextArea).text
        if self._mode == BodyMode.NONE:
            self.dismiss(RequestBody(mode=BodyMode.NONE))
            return
        self.dismiss(RequestBody(mode=self._mode, content=text))

    def action_cancel(self) -> None:
        self.dismiss(None)
