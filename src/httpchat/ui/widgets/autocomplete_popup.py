"""Keyboard-driven fuzzy autocomplete dropdown for HTTP headers and values."""

from __future__ import annotations

from typing import Literal

from rich.markup import escape
from textual import events
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import Static

from httpchat.autocomplete import FuzzyMatch, suggest_header_names, suggest_header_values
from httpchat.commands import PromptSuggestion, RequestDraft, suggest_prompt_completions


class _SuggestionRow(Static):
    """Single clickable row in the autocomplete popup."""

    def __init__(self, index: int, text: str) -> None:
        super().__init__(text, classes="ac-row", markup=True)
        self.index = index


class AutocompletePopup(Vertical):
    """Floating suggestion list for header names and context-aware header values."""

    class SuggestionAccepted(Message):
        """Emitted when a suggestion is selected via keyboard or click."""

        def __init__(
            self,
            mode: Literal["name", "value"],
            header_name: str,
            value: str,
        ) -> None:
            super().__init__()
            self.mode = mode
            self.header_name = header_name
            self.value = value

    def __init__(self) -> None:
        super().__init__(id="autocomplete-popup")
        self._matches: list[FuzzyMatch] = []
        self._selected_idx = 0
        self._mode: Literal["name", "value"] = "name"
        self._header_name = ""

    def on_mount(self) -> None:
        self.display = False

    @property
    def is_open(self) -> bool:
        return bool(self.display and self._matches)

    @property
    def matches(self) -> list[FuzzyMatch]:
        return list(self._matches)

    @property
    def selected_index(self) -> int:
        return self._selected_idx

    def update_for_input(self, raw_text: str) -> None:
        """Compute and display matches for the current #header-input value."""
        if ":" in raw_text:
            hname, val_part = raw_text.split(":", 1)
            self._mode = "value"
            self._header_name = hname.strip()
            self._matches = suggest_header_values(self._header_name, val_part.lstrip(), limit=6)
        elif raw_text.strip():
            self._mode = "name"
            self._header_name = ""
            self._matches = suggest_header_names(raw_text.strip(), limit=6)
        else:
            self._matches = []

        self._selected_idx = 0
        self._render_rows()

    def move_selection(self, delta: int) -> None:
        """Move highlighted suggestion up or down."""
        if not self._matches:
            return
        self._selected_idx = (self._selected_idx + delta) % len(self._matches)
        self._render_rows()

    def accept_current(self) -> bool:
        """Emit SuggestionAccepted for the highlighted match."""
        if not self.is_open:
            return False
        match = self._matches[self._selected_idx]
        self.post_message(
            self.SuggestionAccepted(
                mode=self._mode,
                header_name=self._header_name,
                value=match.text,
            )
        )
        self.dismiss()
        return True

    def dismiss(self) -> None:
        """Hide the autocomplete dropdown."""
        self._matches = []
        self.display = False

    def _render_rows(self) -> None:
        for child in list(self.children):
            child.remove()

        if not self._matches:
            self.display = False
            return

        self.display = True
        for idx, match in enumerate(self._matches):
            prefix = "▸ " if idx == self._selected_idx else "  "
            label = f"[bold]{escape(prefix + match.text)}[/]  [dim]{escape(match.description)}[/]"
            row = _SuggestionRow(idx, label)
            if idx == self._selected_idx:
                row.add_class("ac-selected")
            self.mount(row)

    def on_click(self, event: events.Click) -> None:
        if isinstance(event.widget, _SuggestionRow):
            self._selected_idx = event.widget.index
            self.accept_current()


class PromptAutocompletePopup(Vertical):
    """Floating suggestion list for slash commands, headers, and methods in Prompt Mode."""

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

    def update_for_prompt(self, raw_text: str, draft: RequestDraft) -> None:
        """Compute and render suggestions for the current command prompt text."""
        self._suggestions = suggest_prompt_completions(raw_text, draft, limit=6)
        self._selected_idx = 0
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

        self.display = True
        for idx, item in enumerate(self._suggestions):
            prefix = "▸ " if idx == self._selected_idx else "  "
            label = f"[bold]{escape(prefix + item.display)}[/]  [dim]{escape(item.description)}[/]"
            row = _SuggestionRow(idx, label)
            if idx == self._selected_idx:
                row.add_class("ac-selected")
            self.mount(row)

    def on_click(self, event: events.Click) -> None:
        if isinstance(event.widget, _SuggestionRow):
            self._selected_idx = event.widget.index
            self.accept_current()
