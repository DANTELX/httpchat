"""Export and sequential Replay modal (Ctrl+E)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static


@dataclass(frozen=True)
class ExportAction:
    """Result returned by ExportModal."""

    kind: Literal["export", "replay"]
    format: Literal["md", "http", "jsonl"] = "md"
    mask_secrets: bool = True
    output_path: str = ""
    base_url_override: str = ""


class ExportModal(ModalScreen[ExportAction | None]):
    """Modal for exporting the session transcript or replaying it against a host."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
    ]

    def __init__(self, session_id: str, base_url: str = "") -> None:
        super().__init__()
        self._session_id = session_id
        self._base_url = base_url

    def compose(self) -> ComposeResult:
        default_path = str(Path.cwd() / f"{self._session_id}.md")
        with Vertical(id="export-dialog", classes="modal-dialog"):
            yield Label("Export or Replay Session", classes="modal-title")
            yield Select(
                [
                    ("Markdown Report (.md)", "md"),
                    ("REST Client (.http)", "http"),
                    ("JSONL Transcript (.jsonl)", "jsonl"),
                    ("Replay Session Requests", "replay"),
                ],
                value="md",
                allow_blank=False,
                id="export-mode-select",
            )
            yield Checkbox(
                "Mask sensitive headers & cookies",
                value=True,
                id="export-mask-cb",
            )
            yield Static("Destination File Path (for Export):", classes="section-subtitle")
            yield Input(value=default_path, id="export-path-input")
            yield Static(
                "Target Base URL Override (optional, for Replay):",
                classes="section-subtitle",
            )
            yield Input(
                value=self._base_url,
                placeholder="https://staging.example.com (leave blank to use original URLs)",
                id="replay-base-input",
            )
            with Horizontal(classes="modal-actions"):
                yield Button("Execute", id="export-exec-btn", variant="primary")
                yield Button("Cancel [Esc]", id="export-cancel-btn")

    @on(Select.Changed, "#export-mode-select")
    def _on_mode_changed(self, event: Select.Changed) -> None:
        val = str(event.value)
        if val in {"md", "http", "jsonl"}:
            path_inp = self.query_one("#export-path-input", Input)
            cur = Path(path_inp.value or f"{self._session_id}.{val}")
            path_inp.value = str(cur.with_suffix(f".{val}"))

    @on(Button.Pressed, "#export-exec-btn")
    def _on_exec_pressed(self) -> None:
        mode = str(self.query_one("#export-mode-select", Select).value)
        mask = self.query_one("#export-mask-cb", Checkbox).value
        out_path = self.query_one("#export-path-input", Input).value.strip()
        replay_base = self.query_one("#replay-base-input", Input).value.strip()

        if mode == "replay":
            self.dismiss(ExportAction(kind="replay", base_url_override=replay_base))
            return

        if not out_path:
            self.app.notify("Output file path is required", severity="warning")
            return

        fmt: Literal["md", "http", "jsonl"] = (
            "http" if mode == "http" else ("jsonl" if mode == "jsonl" else "md")
        )
        self.dismiss(
            ExportAction(
                kind="export",
                format=fmt,
                mask_secrets=mask,
                output_path=out_path,
            )
        )

    @on(Button.Pressed, "#export-cancel-btn")
    def _on_cancel_pressed(self) -> None:
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)
