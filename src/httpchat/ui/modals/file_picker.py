"""Built-in file picker modal for multipart/binary uploads and saving response payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DirectoryTree, Input, Label, Static


class FilePickerModal(ModalScreen[Path | None]):
    """Modal file browser supporting both opening files and choosing save paths."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
    ]

    def __init__(
        self,
        mode: Literal["open", "save"] = "open",
        start_dir: Path | None = None,
        default_filename: str = "",
    ) -> None:
        super().__init__()
        self._mode = mode
        self._start_dir = (start_dir or Path.cwd()).resolve()
        self._default_filename = default_filename

    def compose(self) -> ComposeResult:
        title = "Select File to Attach" if self._mode == "open" else "Save Response Payload to Disk"
        initial_path = (
            str(self._start_dir / self._default_filename)
            if self._mode == "save" and self._default_filename
            else str(self._start_dir)
        )
        with Vertical(id="file-picker-dialog", classes="modal-dialog"):
            yield Label(title, classes="modal-title")
            yield DirectoryTree(str(self._start_dir), id="file-tree")
            yield Input(
                value=initial_path,
                placeholder="Enter or select file path...",
                id="file-path-input",
            )
            yield Static("", id="file-picker-error", classes="val-err", markup=False)
            with Horizontal(classes="modal-actions"):
                confirm_label = "Attach File" if self._mode == "open" else "Save Here"
                yield Button(confirm_label, id="file-confirm-btn", variant="primary")
                yield Button("Cancel", id="file-cancel-btn")

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(DirectoryTree.FileSelected)
    def _on_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        self.query_one("#file-path-input", Input).value = str(event.path)
        self.query_one("#file-picker-error", Static).update("")

    @on(DirectoryTree.DirectorySelected)
    def _on_dir_selected(self, event: DirectoryTree.DirectorySelected) -> None:
        if self._mode == "save":
            inp = self.query_one("#file-path-input", Input)
            fname = Path(inp.value).name if inp.value.strip() else self._default_filename
            fname = fname or "download.bin"
            inp.value = str(event.path / fname)

    @on(Button.Pressed, "#file-cancel-btn")
    def _on_cancel_pressed(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#file-confirm-btn")
    def _on_confirm_pressed(self) -> None:
        self._confirm_path()

    @on(Input.Submitted, "#file-path-input")
    def _on_input_submitted(self) -> None:
        self._confirm_path()

    def _confirm_path(self) -> None:
        raw = self.query_one("#file-path-input", Input).value.strip()
        err = self.query_one("#file-picker-error", Static)
        if not raw:
            err.update("Please enter a valid file path.")
            return

        chosen = Path(raw).expanduser()
        if self._mode == "open":
            if not chosen.exists() or not chosen.is_file():
                err.update(f"Not a readable file: {chosen}")
                return
        elif chosen.exists() and chosen.is_dir():
            err.update("Target path is a directory; include a filename.")
            return

        self.dismiss(chosen)
