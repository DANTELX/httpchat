"""Minimalist fuzzy transcript search modal (Ctrl+F)."""

from __future__ import annotations

from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from httpchat.models import SessionTranscript
from httpchat.session.search import SearchHit, search_all_sessions, search_transcript
from httpchat.session.storage import SessionStorage
from httpchat.themes import active_scheme


class SearchModal(ModalScreen[SearchHit | None]):
    """Keyboard-first fuzzy search across current or all saved transcripts."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
        Binding("tab", "toggle_scope", "Toggle Scope", priority=True),
    ]

    def __init__(
        self,
        transcript: SessionTranscript,
        storage: SessionStorage,
    ) -> None:
        super().__init__()
        self._transcript = transcript
        self._storage = storage
        self._search_all = False
        self._hits: list[SearchHit] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="search-dialog", classes="modal-dialog modal-wide"):
            yield Static("Search History", classes="modal-title")
            with Horizontal(classes="modal-bar"):
                yield Static(
                    "scope: current session", id="search-scope-label", classes="modal-tab active"
                )
                yield Static("", id="search-status", classes="modal-tab")
            with Horizontal(classes="modal-input-row"):
                yield Static("/ ", classes="modal-sigil")
                yield Input(
                    placeholder="url, method, status, header, or body...",
                    id="search-query-input",
                    classes="modal-input",
                )
            yield OptionList(id="search-results")
            s = active_scheme(self)
            yield Static(
                f"[bold {s.text}]Enter[/] jump   [bold {s.text}]Up/Down[/] select   "
                f"[bold {s.text}]Tab[/] scope   [bold {s.text}]Esc[/] close",
                classes="modal-footer",
            )

    def on_mount(self) -> None:
        self.query_one("#search-query-input", Input).focus()
        self._run_search()

    def _run_search(self) -> None:
        query = self.query_one("#search-query-input", Input).value
        if self._search_all:
            self._hits = search_all_sessions(self._storage, query)
        else:
            self._hits = search_transcript(self._transcript, query)

        self.query_one("#search-scope-label", Static).update(
            "scope: all saved sessions" if self._search_all else "scope: current session"
        )

        opt_list = self.query_one("#search-results", OptionList)
        opt_list.clear_options()
        for idx, hit in enumerate(self._hits):
            label = f"[{hit.session_id} · {hit.message_id}] {hit.summary} — {hit.snippet}"
            opt_list.add_option(Option(label, id=str(idx)))

        self.query_one("#search-status", Static).update(f"{len(self._hits)} match(es)")

    def action_toggle_scope(self) -> None:
        self._search_all = not self._search_all
        self._run_search()

    def on_click(self, event: events.Click) -> None:
        if event.widget is not None and event.widget.id == "search-scope-label":
            self.action_toggle_scope()

    @on(Input.Changed, "#search-query-input")
    def _on_query_changed(self) -> None:
        self._run_search()

    @on(Input.Submitted, "#search-query-input")
    def _on_query_submitted(self) -> None:
        self._accept_highlighted()

    def on_key(self, event: events.Key) -> None:
        inp = self.query_one("#search-query-input", Input)
        opt_list = self.query_one("#search-results", OptionList)
        if inp.has_focus and self._hits:
            if event.key == "down":
                opt_list.action_cursor_down()
                event.stop()
                event.prevent_default()
            elif event.key == "up":
                opt_list.action_cursor_up()
                event.stop()
                event.prevent_default()
            elif event.key == "pagedown":
                opt_list.action_page_down()
                event.stop()
                event.prevent_default()
            elif event.key == "pageup":
                opt_list.action_page_up()
                event.stop()
                event.prevent_default()

    @on(OptionList.OptionSelected, "#search-results")
    def _on_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id is not None:
            idx = int(event.option_id)
            if 0 <= idx < len(self._hits):
                self.dismiss(self._hits[idx])

    def _accept_highlighted(self) -> None:
        opt_list = self.query_one("#search-results", OptionList)
        idx = opt_list.highlighted
        if idx is None and self._hits:
            idx = 0
        if idx is not None and 0 <= idx < len(self._hits):
            self.dismiss(self._hits[idx])

    def action_cancel(self) -> None:
        self.dismiss(None)
