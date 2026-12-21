"""Minimalist Export and Replay modal (Ctrl+E)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from httpchat.themes import active_scheme


@dataclass(frozen=True)
class ExportAction:
    """Result returned by ExportModal."""

    kind: Literal["export", "replay"]
    format: Literal["md", "http", "jsonl"] = "md"
    mask_secrets: bool = True
    output_path: str = ""
    base_url_override: str = ""


class ExportModal(ModalScreen[ExportAction | None]):
    """Keyboard-first modal for exporting transcripts or replaying requests."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
        Binding("tab", "cycle_format", "Format", priority=True),
        Binding("shift+tab", "prev_format", "Prev Format", priority=True),
        Binding("ctrl+t", "toggle_mask", "Mask", priority=True),
        Binding("alt+1", "mode_md", "Markdown", priority=True, show=False),
        Binding("alt+2", "mode_http", ".http", priority=True, show=False),
        Binding("alt+3", "mode_jsonl", "JSONL", priority=True, show=False),
        Binding("alt+4", "mode_replay", "Replay", priority=True, show=False),
        Binding("ctrl+enter", "execute", "Execute", priority=True),
    ]

    def __init__(
        self,
        session_id: str,
        base_url: str = "",
        initial_mode: Literal["md", "http", "jsonl", "replay"] = "md",
    ) -> None:
        super().__init__()
        self._session_id = session_id
        self._base_url = base_url
        self._mode: Literal["md", "http", "jsonl", "replay"] = initial_mode
        self._mask_secrets = True

    def compose(self) -> ComposeResult:
        default_path = str(Path.cwd() / f"{self._session_id}.md")
        with Vertical(id="export-dialog", classes="modal-dialog"):
            yield Static("Export or Replay Session", classes="modal-title")
            with Horizontal(classes="modal-bar"):
                yield Static("md", id="exp-md", classes="modal-tab active")
                yield Static("http", id="exp-http", classes="modal-tab")
                yield Static("jsonl", id="exp-jsonl", classes="modal-tab")
                yield Static("replay", id="exp-replay", classes="modal-tab")
                yield Static("mask: on", id="exp-mask", classes="modal-tab")
            yield Static("output file:", id="export-field-label", classes="section-label")
            with Horizontal(classes="modal-input-row"):
                yield Static("> ", classes="modal-sigil")
                yield Input(value=default_path, id="export-path-input", classes="modal-input")
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]Tab[/] format   [bold {s.text}]Ctrl+T[/] mask   "
                f"[bold {s.text}]Enter[/] execute   [bold {s.text}]Esc[/] cancel",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self._set_mode(self._mode)
        self.query_one("#export-path-input", Input).focus()

    def _set_mode(self, mode: Literal["md", "http", "jsonl", "replay"]) -> None:
        self._mode = mode
        self.query_one("#exp-md", Static).set_class(mode == "md", "active")
        self.query_one("#exp-http", Static).set_class(mode == "http", "active")
        self.query_one("#exp-jsonl", Static).set_class(mode == "jsonl", "active")
        self.query_one("#exp-replay", Static).set_class(mode == "replay", "active")

        inp = self.query_one("#export-path-input", Input)
        label = self.query_one("#export-field-label", Static)
        if mode == "replay":
            label.update("target base url override (blank = original):")
            inp.value = self._base_url
        else:
            label.update("output file:")
            cur = (
                Path(inp.value) if inp.value.strip() else Path.cwd() / f"{self._session_id}.{mode}"
            )
            if cur.suffix in {".md", ".http", ".jsonl"}:
                inp.value = str(cur.with_suffix(f".{mode}"))
            else:
                inp.value = str(Path.cwd() / f"{self._session_id}.{mode}")

    def on_click(self, event: events.Click) -> None:
        wid = event.widget.id if event.widget is not None else None
        if wid == "exp-md":
            self._set_mode("md")
        elif wid == "exp-http":
            self._set_mode("http")
        elif wid == "exp-jsonl":
            self._set_mode("jsonl")
        elif wid == "exp-replay":
            self._set_mode("replay")
        elif wid == "exp-mask":
            self.action_toggle_mask()

    def action_cycle_format(self) -> None:
        order: tuple[Literal["md", "http", "jsonl", "replay"], ...] = (
            "md",
            "http",
            "jsonl",
            "replay",
        )
        idx = order.index(self._mode)
        self._set_mode(order[(idx + 1) % len(order)])

    def action_prev_format(self) -> None:
        order: tuple[Literal["md", "http", "jsonl", "replay"], ...] = (
            "md",
            "http",
            "jsonl",
            "replay",
        )
        idx = order.index(self._mode)
        self._set_mode(order[(idx - 1) % len(order)])

    def action_mode_md(self) -> None:
        self._set_mode("md")

    def action_mode_http(self) -> None:
        self._set_mode("http")

    def action_mode_jsonl(self) -> None:
        self._set_mode("jsonl")

    def action_mode_replay(self) -> None:
        self._set_mode("replay")

    def action_toggle_mask(self) -> None:
        self._mask_secrets = not self._mask_secrets
        self.query_one("#exp-mask", Static).update(f"mask: {'on' if self._mask_secrets else 'off'}")

    @on(Input.Submitted, "#export-path-input")
    def _on_submitted(self) -> None:
        self.action_execute()

    def action_execute(self) -> None:
        val = self.query_one("#export-path-input", Input).value.strip()
        if self._mode == "replay":
            self.dismiss(ExportAction(kind="replay", base_url_override=val))
            return
        if not val:
            self.app.notify("Output file path is required", severity="warning")
            return
        self.dismiss(
            ExportAction(
                kind="export",
                format=self._mode,
                mask_secrets=self._mask_secrets,
                output_path=val,
            )
        )

    def action_cancel(self) -> None:
        self.dismiss(None)
