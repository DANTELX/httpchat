"""Minimalist keyboard-first Session State, Cookies, Headers/Vars & Snapshots modal (Ctrl+S)."""

from __future__ import annotations

from typing import Literal

from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import DataTable, Input, Static

from httpchat.models import CookieEntry
from httpchat.session.state import SessionStateManager
from httpchat.session.storage import SessionStorage
from httpchat.themes import active_scheme


class StateDrawerModal(ModalScreen[bool]):
    """Keyboard-first modal for managing cookies, headers, variables, and snapshots."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
        Binding("1", "tab_cookies", "Cookies", show=False),
        Binding("2", "tab_hdrs", "Headers/Vars", show=False),
        Binding("3", "tab_snapshots", "Snapshots", show=False),
        Binding("a", "focus_input", "Add", show=False),
        Binding("t", "toggle_item", "Toggle", show=False),
        Binding("d", "delete_item", "Delete", show=False),
        Binding("c", "clear_cookies", "Clear", show=False),
        Binding("r", "restore_snapshot", "Restore", show=False),
    ]

    def __init__(
        self,
        manager: SessionStateManager,
        storage: SessionStorage,
        initial_tab: Literal["cookies", "hdrs", "snapshots"] = "cookies",
    ) -> None:
        super().__init__()
        self._manager = manager
        self._storage = storage
        self._dirty = False
        self._active_tab: Literal["cookies", "hdrs", "snapshots"] = initial_tab
        self._selected_cookie_idx: int | None = None
        self._selected_header_key: str | None = None
        self._selected_var_key: str | None = None
        self._selected_snapshot: str | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="state-drawer-dialog", classes="modal-dialog modal-wide"):
            yield Static("Session State", classes="modal-title")
            with Horizontal(classes="modal-bar"):
                yield Static("[1] cookies", id="tab-cookies", classes="modal-tab active")
                yield Static("[2] headers & vars", id="tab-hdrs-vars", classes="modal-tab")
                yield Static("[3] snapshots", id="tab-snapshots", classes="modal-tab")

            with Vertical(id="pane-cookies"):
                yield DataTable(id="cookies-table", cursor_type="row")
                with Horizontal(classes="modal-input-row"):
                    yield Static("+ ", classes="modal-sigil")
                    yield Input(
                        placeholder="domain name=value [httponly] [secure]  (enter to add)",
                        id="cookie-input",
                        classes="modal-input",
                    )

            with Vertical(id="pane-hdrs"):
                yield Static("Persistent Headers", classes="section-label")
                yield DataTable(id="headers-table", cursor_type="row")
                yield Static("Variables ({{name}})", classes="section-label")
                yield DataTable(id="vars-table", cursor_type="row")
                with Horizontal(classes="modal-input-row"):
                    yield Static("+ ", classes="modal-sigil")
                    yield Input(
                        placeholder="Header: Value  or  var=value  (enter to set)",
                        id="state-kv-input",
                        classes="modal-input",
                    )

            with Vertical(id="pane-snapshots"):
                yield DataTable(id="snapshots-table", cursor_type="row")
                with Horizontal(classes="modal-input-row"):
                    yield Static("+ ", classes="modal-sigil")
                    yield Input(
                        placeholder="snapshot_name  (enter to save current state)",
                        id="snap-name",
                        classes="modal-input",
                    )

            yield Static("", id="state-status", classes="modal-status", markup=False)
            yield Static("", id="state-footer", classes="modal-footer")

    def on_mount(self) -> None:
        ct = self.query_one("#cookies-table", DataTable)
        ct.add_columns("On", "Domain", "Name", "Value", "Path", "Flags")
        ht = self.query_one("#headers-table", DataTable)
        ht.add_columns("On", "Header", "Value")
        vt = self.query_one("#vars-table", DataTable)
        vt.add_columns("Variable", "Value")
        st = self.query_one("#snapshots-table", DataTable)
        st.add_columns("Snapshot", "Created")

        self._refresh_all_tables()
        self._apply_tab(self._active_tab)

    def _apply_tab(self, tab: Literal["cookies", "hdrs", "snapshots"]) -> None:
        self._active_tab = tab
        self.query_one("#pane-cookies", Vertical).display = tab == "cookies"
        self.query_one("#pane-hdrs", Vertical).display = tab == "hdrs"
        self.query_one("#pane-snapshots", Vertical).display = tab == "snapshots"

        self.query_one("#tab-cookies", Static).set_class(tab == "cookies", "active")
        self.query_one("#tab-hdrs-vars", Static).set_class(tab == "hdrs", "active")
        self.query_one("#tab-snapshots", Static).set_class(tab == "snapshots", "active")

        s = active_scheme(self)
        footer = self.query_one("#state-footer", Static)
        if tab == "cookies":
            footer.update(
                f"[bold {s.text}]1/2/3[/] tabs   [bold {s.text}]a[/] add   "
                f"[bold {s.text}]t[/] toggle   [bold {s.text}]d[/] delete   "
                f"[bold {s.text}]c[/] clear   [bold {s.text}]esc[/] close"
            )
            self.query_one("#cookies-table", DataTable).focus()
        elif tab == "hdrs":
            footer.update(
                f"[bold {s.text}]1/2/3[/] tabs   [bold {s.text}]a[/] add   "
                f"[bold {s.text}]t[/] toggle hdr   [bold {s.text}]d[/] delete   "
                f"[bold {s.text}]tab[/] switch table   [bold {s.text}]esc[/] close"
            )
            self.query_one("#headers-table", DataTable).focus()
        else:
            footer.update(
                f"[bold {s.text}]1/2/3[/] tabs   [bold {s.text}]a[/] save as   "
                f"[bold {s.text}]r[/] restore   [bold {s.text}]d[/] delete   "
                f"[bold {s.text}]esc[/] close"
            )
            self.query_one("#snapshots-table", DataTable).focus()

    def _refresh_all_tables(self) -> None:
        ct = self.query_one("#cookies-table", DataTable)
        ct.clear()
        for idx, c in enumerate(self._manager.state.cookies):
            flags: list[str] = []
            if c.http_only:
                flags.append("HttpOnly")
            if c.secure:
                flags.append("Secure")
            ct.add_row(
                "✓" if c.enabled else "○",
                c.domain,
                c.name,
                c.value,
                c.path,
                ", ".join(flags) or "-",
                key=str(idx),
            )

        ht = self.query_one("#headers-table", DataTable)
        ht.clear()
        for name, ph in self._manager.state.persistent_headers.items():
            ht.add_row("✓" if ph.enabled else "○", name, ph.value, key=name)

        vt = self.query_one("#vars-table", DataTable)
        vt.clear()
        for name, val in self._manager.state.variables.items():
            vt.add_row(name, val, key=name)

        st = self.query_one("#snapshots-table", DataTable)
        st.clear()
        for snap_name in self._storage.list_snapshots():
            try:
                created = self._storage.load_snapshot(snap_name).created_at
            except Exception:
                created = "-"
            st.add_row(snap_name, created, key=snap_name)

    def _set_status(self, text: str) -> None:
        self.query_one("#state-status", Static).update(text)

    def on_click(self, event: events.Click) -> None:
        wid = event.widget.id if event.widget is not None else None
        if wid == "tab-cookies":
            self._apply_tab("cookies")
        elif wid == "tab-hdrs-vars":
            self._apply_tab("hdrs")
        elif wid == "tab-snapshots":
            self._apply_tab("snapshots")

    @on(DataTable.RowHighlighted, "#cookies-table")
    def _on_cookie_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is not None:
            self._selected_cookie_idx = int(event.row_key.value)

    @on(DataTable.RowHighlighted, "#headers-table")
    def _on_header_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is not None:
            self._selected_header_key = str(event.row_key.value)

    @on(DataTable.RowHighlighted, "#vars-table")
    def _on_var_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is not None:
            self._selected_var_key = str(event.row_key.value)

    @on(DataTable.RowHighlighted, "#snapshots-table")
    def _on_snapshot_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is not None:
            self._selected_snapshot = str(event.row_key.value)

    @on(Input.Submitted, "#cookie-input")
    def _on_cookie_submitted(self, event: Input.Submitted) -> None:
        tokens = event.value.strip().split()
        if not tokens:
            return
        # Support either: `domain name=value [flags...]` or `name=value [flags...]`
        flags = {t.lower() for t in tokens}
        core = [t for t in tokens if t.lower() not in {"httponly", "secure"}]
        domain = "localhost"
        kv = ""
        if len(core) == 1 and "=" in core[0]:
            kv = core[0]
        elif len(core) >= 2 and "=" in core[1]:
            domain, kv = core[0], core[1]
        else:
            self._set_status("Format: domain name=value [httponly] [secure]")
            return

        name, value = kv.split("=", 1)
        if not name.strip():
            self._set_status("Cookie name is required.")
            return

        self._manager.add_or_update_cookie(
            CookieEntry(
                domain=domain,
                name=name.strip(),
                value=value.strip(),
                http_only="httponly" in flags,
                secure="secure" in flags,
                enabled=True,
            )
        )
        event.input.value = ""
        self._dirty = True
        self._refresh_all_tables()
        self._set_status(f"Saved cookie {name.strip()}")
        self.query_one("#cookies-table", DataTable).focus()

    @on(Input.Submitted, "#state-kv-input")
    def _on_kv_submitted(self, event: Input.Submitted) -> None:
        raw = event.value.strip()
        if not raw:
            return
        is_var = False
        if ":" in raw:
            name, val = raw.split(":", 1)
            if not name.strip():
                self._set_status("Header name is required.")
                return
            self._manager.set_header(name.strip(), val.strip(), enabled=True)
            self._set_status(f"Set persistent header {name.strip()}")
        elif "=" in raw:
            name, val = raw.split("=", 1)
            if not name.strip():
                self._set_status("Variable name is required.")
                return
            self._manager.set_variable(name.strip(), val.strip())
            self._set_status(f"Set variable {name.strip()}")
            is_var = True
        else:
            self._set_status("Use 'Header: Value' or 'var=value'.")
            return

        event.input.value = ""
        self._dirty = True
        self._refresh_all_tables()
        target_id = "#vars-table" if is_var else "#headers-table"
        self.query_one(target_id, DataTable).focus()

    @on(Input.Submitted, "#snap-name")
    def _on_snapshot_submitted(self, event: Input.Submitted) -> None:
        name = event.value.strip()
        if not name:
            self._set_status("Snapshot name is required.")
            return
        path = self._storage.save_snapshot(name, self._manager.state)
        self._selected_snapshot = path.stem
        event.input.value = ""
        self._refresh_all_tables()
        self._set_status(f"Saved snapshot '{path.stem}' (0600)")
        self.query_one("#snapshots-table", DataTable).focus()

    def _resolve_cookie_index(self) -> int | None:
        if self._selected_cookie_idx is not None and 0 <= self._selected_cookie_idx < len(
            self._manager.state.cookies
        ):
            return self._selected_cookie_idx
        return 0 if self._manager.state.cookies else None

    def action_tab_cookies(self) -> None:
        self._apply_tab("cookies")

    def action_tab_hdrs(self) -> None:
        self._apply_tab("hdrs")

    def action_tab_snapshots(self) -> None:
        self._apply_tab("snapshots")

    def action_focus_input(self) -> None:
        if self._active_tab == "cookies":
            self.query_one("#cookie-input", Input).focus()
        elif self._active_tab == "hdrs":
            self.query_one("#state-kv-input", Input).focus()
        else:
            self.query_one("#snap-name", Input).focus()

    def action_toggle_item(self) -> None:
        if self._active_tab == "cookies":
            idx = self._resolve_cookie_index()
            if idx is not None:
                state = self._manager.toggle_cookie(idx)
                self._dirty = True
                self._refresh_all_tables()
                self._set_status(f"Cookie {'enabled' if state else 'disabled'}")
        elif self._active_tab == "hdrs":
            key = self._selected_header_key or next(
                iter(self._manager.state.persistent_headers), None
            )
            if key and key in self._manager.state.persistent_headers:
                state = self._manager.toggle_header(key)
                self._dirty = True
                self._refresh_all_tables()
                self._set_status(f"Header '{key}' {'enabled' if state else 'disabled'}")

    def action_delete_item(self) -> None:
        if self._active_tab == "cookies":
            idx = self._resolve_cookie_index()
            if idx is not None:
                self._manager.delete_cookie(idx)
                self._selected_cookie_idx = None
                self._dirty = True
                self._refresh_all_tables()
                self._set_status("Deleted cookie")
        elif self._active_tab == "hdrs":
            if isinstance(self.focused, DataTable) and self.focused.id == "vars-table":
                key = self._selected_var_key or next(iter(self._manager.state.variables), None)
                if key and key in self._manager.state.variables:
                    self._manager.delete_variable(key)
                    self._selected_var_key = None
                    self._dirty = True
                    self._refresh_all_tables()
                    self._set_status(f"Deleted variable '{key}'")
            else:
                key = self._selected_header_key or next(
                    iter(self._manager.state.persistent_headers), None
                )
                if key and key in self._manager.state.persistent_headers:
                    self._manager.delete_header(key)
                    self._selected_header_key = None
                    self._dirty = True
                    self._refresh_all_tables()
                    self._set_status(f"Deleted header '{key}'")
        else:
            name = self._selected_snapshot or next(iter(self._storage.list_snapshots()), None)
            if name:
                self._storage.delete_snapshot(name)
                self._selected_snapshot = None
                self._refresh_all_tables()
                self._set_status(f"Deleted snapshot '{name}'")

    def action_clear_cookies(self) -> None:
        if self._active_tab == "cookies":
            self._manager.clear_cookies()
            self._selected_cookie_idx = None
            self._dirty = True
            self._refresh_all_tables()
            self._set_status("Cleared all cookies")

    def action_restore_snapshot(self) -> None:
        if self._active_tab != "snapshots":
            return
        name = self._selected_snapshot or next(iter(self._storage.list_snapshots()), None)
        if not name:
            return
        try:
            snap = self._storage.load_snapshot(name)
        except OSError:
            self._set_status(f"Snapshot '{name}' not found")
            return
        self._manager.replace_state(snap.state)
        self._dirty = True
        self._refresh_all_tables()
        self._set_status(f"Restored snapshot '{snap.name}'")

    def _focus_active_table(self) -> None:
        if self._active_tab == "cookies":
            self.query_one("#cookies-table", DataTable).focus()
        elif self._active_tab == "hdrs":
            self.query_one("#headers-table", DataTable).focus()
        else:
            self.query_one("#snapshots-table", DataTable).focus()

    def action_close(self) -> None:
        if isinstance(self.focused, Input):
            self._focus_active_table()
            self._set_status("Returned to table (esc again to close)")
            return
        self.dismiss(self._dirty)
