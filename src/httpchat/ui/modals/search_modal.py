"""In-session and cross-session fuzzy transcript search modal (Ctrl+F)."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, OptionList, Static
from textual.widgets.option_list import Option

from httpchat.models import SessionTranscript
from httpchat.session.search import SearchHit, search_all_sessions, search_transcript
from httpchat.session.storage import SessionStorage


class SearchModal(ModalScreen[SearchHit | None]):
    """Modal for fuzzy searching current or all saved session transcripts."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
    ]

    def __init__(
        self,
        transcript: SessionTranscript,
        storage: SessionStorage,
    ) -> None:
        super().__init__()
        self._transcript = transcript
        self._storage = storage
        self._hits: list[SearchHit] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="search-dialog", classes="modal-dialog modal-wide"):
            yield Label("Search Session History", classes="modal-title")
            with Horizontal(classes="drawer-form-row"):
                yield Input(
                    placeholder="Search URLs, methods, status codes, headers, or body...",
                    id="search-query-input",
                )
                yield Checkbox("All saved sessions", value=False, id="search-all-cb")
            yield OptionList(id="search-results")
            yield Static("", id="search-status", markup=False)
            with Horizontal(classes="modal-actions"):
                yield Button("Jump to Match", id="search-jump-btn", variant="primary")
                yield Button("Close [Esc]", id="search-close-btn")

    def on_mount(self) -> None:
        self.query_one("#search-query-input", Input).focus()
        self._run_search()

    def _run_search(self) -> None:
        query = self.query_one("#search-query-input", Input).value
        search_all = self.query_one("#search-all-cb", Checkbox).value

        if search_all:
            self._hits = search_all_sessions(self._storage, query)
        else:
            self._hits = search_transcript(self._transcript, query)

        opt_list = self.query_one("#search-results", OptionList)
        opt_list.clear_options()
        for idx, hit in enumerate(self._hits):
            label = f"[{hit.session_id} · {hit.message_id}] {hit.summary} — {hit.snippet}"
            opt_list.add_option(Option(label, id=str(idx)))

        status = self.query_one("#search-status", Static)
        status.update(f"{len(self._hits)} matching message(s)")

    @on(Input.Changed, "#search-query-input")
    def _on_query_changed(self) -> None:
        self._run_search()

    @on(Checkbox.Changed, "#search-all-cb")
    def _on_scope_changed(self) -> None:
        self._run_search()

    @on(Input.Submitted, "#search-query-input")
    def _on_query_submitted(self) -> None:
        self._accept_highlighted()

    @on(OptionList.OptionSelected, "#search-results")
    def _on_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id is not None:
            idx = int(event.option_id)
            if 0 <= idx < len(self._hits):
                self.dismiss(self._hits[idx])

    @on(Button.Pressed, "#search-jump-btn")
    def _on_jump_pressed(self) -> None:
        self._accept_highlighted()

    @on(Button.Pressed, "#search-close-btn")
    def _on_close_pressed(self) -> None:
        self.dismiss(None)

    def _accept_highlighted(self) -> None:
        opt_list = self.query_one("#search-results", OptionList)
        idx = opt_list.highlighted
        if idx is None and self._hits:
            idx = 0
        if idx is not None and 0 <= idx < len(self._hits):
            self.dismiss(self._hits[idx])

    def action_cancel(self) -> None:
        self.dismiss(None)
