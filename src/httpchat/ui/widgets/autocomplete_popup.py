"""Keyboard-driven fuzzy autocomplete list for the command prompt."""

from __future__ import annotations

from collections.abc import Sequence

from rich.markup import escape
from textual import events
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import Static

from httpchat.commands import PromptSuggestion, RequestDraft, suggest_prompt_completions
from httpchat.themes import active_scheme


class _SuggestionRow(Static):
    """Single clickable row in the autocomplete list."""

    def __init__(self, index: int, text: str) -> None:
        super().__init__(text, classes="ac-row", markup=True)
        self.index = index


class PromptAutocompletePopup(Vertical):
    """Inline suggestion list for commands, headers, paths, and URLs."""

    class PromptSuggestionAccepted(Message):
        """Emitted when a prompt suggestion is accepted via keyboard or click."""

        def __init__(self, suggestion: PromptSuggestion) -> None:
            super().__init__()
            self.suggestion = suggestion

    def __init__(self) -> None:
        super().__init__(id="prompt-autocomplete")
        self._suggestions: list[PromptSuggestion] = []
        self._selected_idx = 0

    def on_mount(self) -> None:
        self.display = False

    @property
    def is_open(self) -> bool:
        return bool(self.display and self._suggestions)

    @property
    def suggestions(self) -> list[PromptSuggestion]:
        return list(self._suggestions)

    def update_for_prompt(
        self,
        raw_text: str,
        draft: RequestDraft,
        recent_urls: Sequence[str] | None = None,
    ) -> None:
        """Compute and render suggestions for the current command prompt text."""
        self._suggestions = suggest_prompt_completions(
            raw_text,
            draft,
            limit=8,
            recent_urls=recent_urls,
        )
        self._selected_idx = 0
        self._render_rows()

    def refresh_theme(self) -> None:
        """Re-render visible autocomplete rows with the active colorscheme."""
        if self.is_open:
            self._render_rows()

    def move_selection(self, delta: int) -> None:
        if not self._suggestions:
            return
        self._selected_idx = (self._selected_idx + delta) % len(self._suggestions)
        self._render_rows()

    def accept_current(self) -> PromptSuggestion | None:
        if not self.is_open:
            return None
        chosen = self._suggestions[self._selected_idx]
        self.post_message(self.PromptSuggestionAccepted(chosen))
        self.dismiss()
        return chosen

    def dismiss(self) -> None:
        self._suggestions = []
        self.display = False

    def _render_rows(self) -> None:
        for child in list(self.children):
            child.remove()

        if not self._suggestions:
            self.display = False
            return

        s = active_scheme(self)
        self.display = True
        col_width = max(len(item.display) for item in self._suggestions) + 4
        col_width = max(24, min(col_width, 38))
        for idx, item in enumerate(self._suggestions):
            prefix = "▸ " if idx == self._selected_idx else "  "
            left = f"{prefix}{item.display}"
            padded = f"{left:<{col_width}}"
            label = f"[bold {s.text}]{escape(padded)}[/]  [{s.muted}]{escape(item.description)}[/]"
            row = _SuggestionRow(idx, label)
            if idx == self._selected_idx:
                row.add_class("ac-selected")
            self.mount(row)

    def on_click(self, event: events.Click) -> None:
        if isinstance(event.widget, _SuggestionRow):
            self._selected_idx = event.widget.index
            self.accept_current()
