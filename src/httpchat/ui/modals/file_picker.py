"""Minimalist file picker modal for uploads and saving response payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import DirectoryTree, Input, Static

from httpchat.themes import active_scheme


class FilePickerModal(ModalScreen[Path | None]):
    """Keyboard-first file browser for opening attachments or choosing save paths."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
        Binding("ctrl+up", "parent_dir", "Parent Dir", priority=True),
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
        self._current_dir = self._start_dir
        self._default_filename = default_filename

    def compose(self) -> ComposeResult:
        title = "Attach File" if self._mode == "open" else "Save Payload to Disk"
        initial_path = (
            str(self._start_dir / self._default_filename)
            if self._mode == "save" and self._default_filename
            else str(self._start_dir)
        )
        with Vertical(id="file-picker-dialog", classes="modal-dialog"):
            yield Static(title, classes="modal-title")
            yield DirectoryTree(str(self._start_dir), id="file-tree")
            with Horizontal(classes="modal-input-row"):
                yield Static("path > ", classes="modal-sigil")
                yield Input(
                    value=initial_path,
                    placeholder="Enter or select file path...",
                    id="file-path-input",
                    classes="modal-input",
                )
            yield Static("", id="file-picker-error", classes="modal-status val-err", markup=False)
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]Enter[/] select/confirm   [bold {s.text}]Tab[/] tree/path   "
                f"[bold {s.text}]Backspace/Ctrl+Up[/] parent dir   [bold {s.text}]Esc[/] cancel",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self.query_one("#file-path-input", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_parent_dir(self) -> None:
        """Navigate DirectoryTree up to the parent directory."""
        parent = self._current_dir.parent
        if parent == self._current_dir:
            return
        self._current_dir = parent
        self.query_one("#file-tree", DirectoryTree).path = self._current_dir
        inp = self.query_one("#file-path-input", Input)
        if self._mode == "save":
            fname = Path(inp.value).name if inp.value.strip() else self._default_filename
            fname = fname or "download.bin"
            inp.value = str(self._current_dir / fname)
        else:
            inp.value = str(self._current_dir)
        inp.cursor_position = len(inp.value)
        self.query_one("#file-picker-error", Static).update("")

    def on_key(self, event: events.Key) -> None:
        if event.key == "backspace" and isinstance(self.focused, DirectoryTree):
            self.action_parent_dir()
            event.stop()
            event.prevent_default()

    @on(DirectoryTree.FileSelected)
    def _on_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        inp = self.query_one("#file-path-input", Input)
        inp.value = str(event.path)
        inp.cursor_position = len(inp.value)
        self.query_one("#file-picker-error", Static).update("")
        inp.focus()

    @on(DirectoryTree.DirectorySelected)
    def _on_dir_selected(self, event: DirectoryTree.DirectorySelected) -> None:
        if self._mode == "save":
            inp = self.query_one("#file-path-input", Input)
            fname = Path(inp.value).name if inp.value.strip() else self._default_filename
            fname = fname or "download.bin"
            inp.value = str(event.path / fname)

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
