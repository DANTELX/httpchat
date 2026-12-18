"""Session State, Cookie Jar, Persistent Headers/Variables, and Snapshots drawer (Ctrl+S)."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Input,
    Label,
    Static,
    TabbedContent,
    TabPane,
)

from httpchat.models import CookieEntry
from httpchat.session.state import SessionStateManager
from httpchat.session.storage import SessionStorage


class StateDrawerModal(ModalScreen[bool]):
    """Modal drawer for managing cookies, persistent headers, variables, and snapshots."""

    BINDINGS = [
        Binding("escape", "close", "Close", priority=True),
    ]

    def __init__(
        self,
        manager: SessionStateManager,
        storage: SessionStorage,
    ) -> None:
        super().__init__()
        self._manager = manager
        self._storage = storage
        self._dirty = False
        self._selected_cookie_idx: int | None = None
        self._selected_header_key: str | None = None
        self._selected_var_key: str | None = None
        self._selected_snapshot: str | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="state-drawer-dialog", classes="modal-dialog modal-wide"):
            yield Label("Session State & Cookie Manager", classes="modal-title")
            with TabbedContent():
                with TabPane("Cookies", id="tab-cookies"):
                    yield DataTable(id="cookies-table", cursor_type="row")
                    with Horizontal(classes="drawer-form-row"):
                        yield Input(placeholder="domain", id="cookie-domain")
                        yield Input(placeholder="name", id="cookie-name")
                        yield Input(placeholder="value", id="cookie-value")
                        yield Input(placeholder="/", value="/", id="cookie-path")
                    with Horizontal(classes="drawer-form-row"):
                        yield Checkbox("HttpOnly", id="cookie-httponly")
                        yield Checkbox("Secure", id="cookie-secure")
                        yield Button("Add / Update", id="cookie-add-btn", variant="primary")
                        yield Button("Toggle On/Off", id="cookie-toggle-btn")
                        yield Button("Delete", id="cookie-del-btn", variant="warning")
                        yield Button("Clear All", id="cookie-clear-btn", variant="error")

                with TabPane("Headers & Variables", id="tab-hdrs-vars"):
                    yield Static("Persistent Headers", classes="section-subtitle")
                    yield DataTable(id="headers-table", cursor_type="row")
                    with Horizontal(classes="drawer-form-row"):
                        yield Input(placeholder="Header Name", id="state-hdr-name")
                        yield Input(placeholder="Header Value", id="state-hdr-val")
                        yield Button("Set", id="state-hdr-set-btn", variant="primary")
                        yield Button("Toggle", id="state-hdr-tog-btn")
                        yield Button("Delete", id="state-hdr-del-btn", variant="warning")

                    yield Static("Session Variables ({{name}})", classes="section-subtitle")
                    yield DataTable(id="vars-table", cursor_type="row")
                    with Horizontal(classes="drawer-form-row"):
                        yield Input(placeholder="Variable Name", id="state-var-name")
                        yield Input(placeholder="Variable Value", id="state-var-val")
                        yield Button("Set Var", id="state-var-set-btn", variant="primary")
                        yield Button("Delete Var", id="state-var-del-btn", variant="warning")

                with TabPane("Snapshots", id="tab-snapshots"):
                    yield DataTable(id="snapshots-table", cursor_type="row")
                    with Horizontal(classes="drawer-form-row"):
                        yield Input(
                            placeholder="Snapshot name (e.g. admin_session)", id="snap-name"
                        )
                        yield Button("Save Current", id="snap-save-btn", variant="primary")
                        yield Button("Restore", id="snap-restore-btn")
                        yield Button("Delete", id="snap-del-btn", variant="warning")

            with Horizontal(classes="modal-actions"):
                yield Button("Done [Esc]", id="state-close-btn", variant="primary")

    def on_mount(self) -> None:
        ct = self.query_one("#cookies-table", DataTable)
        ct.add_columns("On", "Domain", "Name", "Value", "Path", "Flags")
        ht = self.query_one("#headers-table", DataTable)
        ht.add_columns("On", "Header", "Value")
        vt = self.query_one("#vars-table", DataTable)
        vt.add_columns("Variable", "Value")
        st = self.query_one("#snapshots-table", DataTable)
        st.add_columns("Snapshot Name", "Created")
        self._refresh_all_tables()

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
                snap = self._storage.load_snapshot(snap_name)
                created = snap.created_at
            except Exception:
                created = "-"
            st.add_row(snap_name, created, key=snap_name)

    @on(DataTable.RowHighlighted, "#cookies-table")
    def _on_cookie_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is None:
            return
        idx = int(event.row_key.value)
        if 0 <= idx < len(self._manager.state.cookies):
            self._selected_cookie_idx = idx
            c = self._manager.state.cookies[idx]
            self.query_one("#cookie-domain", Input).value = c.domain
            self.query_one("#cookie-name", Input).value = c.name
            self.query_one("#cookie-value", Input).value = c.value
            self.query_one("#cookie-path", Input).value = c.path
            self.query_one("#cookie-httponly", Checkbox).value = c.http_only
            self.query_one("#cookie-secure", Checkbox).value = c.secure

    @on(DataTable.RowHighlighted, "#headers-table")
    def _on_header_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is None:
            return
        key = str(event.row_key.value)
        self._selected_header_key = key
        if key in self._manager.state.persistent_headers:
            self.query_one("#state-hdr-name", Input).value = key
            self.query_one("#state-hdr-val", Input).value = self._manager.state.persistent_headers[
                key
            ].value

    @on(DataTable.RowHighlighted, "#vars-table")
    def _on_var_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is None:
            return
        key = str(event.row_key.value)
        self._selected_var_key = key
        if key in self._manager.state.variables:
            self.query_one("#state-var-name", Input).value = key
            self.query_one("#state-var-val", Input).value = self._manager.state.variables[key]

    @on(DataTable.RowHighlighted, "#snapshots-table")
    def _on_snapshot_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key.value is not None:
            self._selected_snapshot = str(event.row_key.value)

    @on(Button.Pressed, "#cookie-add-btn")
    def _on_cookie_add(self) -> None:
        domain = self.query_one("#cookie-domain", Input).value.strip() or "localhost"
        name = self.query_one("#cookie-name", Input).value.strip()
        value = self.query_one("#cookie-value", Input).value
        path = self.query_one("#cookie-path", Input).value.strip() or "/"
        http_only = self.query_one("#cookie-httponly", Checkbox).value
        secure = self.query_one("#cookie-secure", Checkbox).value
        if not name:
            self.app.notify("Cookie name is required", severity="warning")
            return
        self._manager.add_or_update_cookie(
            CookieEntry(
                domain=domain,
                name=name,
                value=value,
                path=path,
                http_only=http_only,
                secure=secure,
                enabled=True,
            )
        )
        self._dirty = True
        self._refresh_all_tables()

    @on(Button.Pressed, "#cookie-toggle-btn")
    def _on_cookie_toggle(self) -> None:
        idx = self._resolve_cookie_index()
        if idx is None:
            return
        self._manager.toggle_cookie(idx)
        self._dirty = True
        self._refresh_all_tables()

    @on(Button.Pressed, "#cookie-del-btn")
    def _on_cookie_delete(self) -> None:
        idx = self._resolve_cookie_index()
        if idx is None:
            return
        self._manager.delete_cookie(idx)
        self._selected_cookie_idx = None
        self._dirty = True
        self._refresh_all_tables()

    @on(Button.Pressed, "#cookie-clear-btn")
    def _on_cookie_clear(self) -> None:
        self._manager.clear_cookies()
        self._selected_cookie_idx = None
        self._dirty = True
        self._refresh_all_tables()

    def _resolve_cookie_index(self) -> int | None:
        if self._selected_cookie_idx is not None and 0 <= self._selected_cookie_idx < len(
            self._manager.state.cookies
        ):
            return self._selected_cookie_idx
        if self._manager.state.cookies:
            return 0
        return None

    @on(Button.Pressed, "#state-hdr-set-btn")
    def _on_header_set(self) -> None:
        name = self.query_one("#state-hdr-name", Input).value.strip()
        val = self.query_one("#state-hdr-val", Input).value
        if not name:
            self.app.notify("Header name is required", severity="warning")
            return
        self._manager.set_header(name, val, enabled=True)
        self._dirty = True
        self._refresh_all_tables()

    @on(Button.Pressed, "#state-hdr-tog-btn")
    def _on_header_toggle(self) -> None:
        key = self._selected_header_key or self.query_one("#state-hdr-name", Input).value.strip()
        if key in self._manager.state.persistent_headers:
            self._manager.toggle_header(key)
            self._dirty = True
            self._refresh_all_tables()

    @on(Button.Pressed, "#state-hdr-del-btn")
    def _on_header_delete(self) -> None:
        key = self._selected_header_key or self.query_one("#state-hdr-name", Input).value.strip()
        if key in self._manager.state.persistent_headers:
            self._manager.delete_header(key)
            self._selected_header_key = None
            self._dirty = True
            self._refresh_all_tables()

    @on(Button.Pressed, "#state-var-set-btn")
    def _on_var_set(self) -> None:
        name = self.query_one("#state-var-name", Input).value.strip()
        val = self.query_one("#state-var-val", Input).value
        if not name:
            self.app.notify("Variable name is required", severity="warning")
            return
        self._manager.set_variable(name, val)
        self._dirty = True
        self._refresh_all_tables()

    @on(Button.Pressed, "#state-var-del-btn")
    def _on_var_delete(self) -> None:
        key = self._selected_var_key or self.query_one("#state-var-name", Input).value.strip()
        if key in self._manager.state.variables:
            self._manager.delete_variable(key)
            self._selected_var_key = None
            self._dirty = True
            self._refresh_all_tables()

    @on(Button.Pressed, "#snap-save-btn")
    def _on_snapshot_save(self) -> None:
        name = self.query_one("#snap-name", Input).value.strip()
        if not name:
            self.app.notify("Enter a snapshot name", severity="warning")
            return
        path = self._storage.save_snapshot(name, self._manager.state)
        self._selected_snapshot = path.stem
        self._refresh_all_tables()
        self.app.notify(f"Saved snapshot '{path.stem}' (0600)", title="Snapshot Saved")

    @on(Button.Pressed, "#snap-restore-btn")
    def _on_snapshot_restore(self) -> None:
        name = self._selected_snapshot or self.query_one("#snap-name", Input).value.strip()
        if not name:
            return
        try:
            snap = self._storage.load_snapshot(name)
        except OSError:
            self.app.notify(f"Snapshot '{name}' not found", severity="error")
            return
        self._manager.replace_state(snap.state)
        self._dirty = True
        self._refresh_all_tables()
        self.app.notify(f"Restored snapshot '{snap.name}'", title="Snapshot Restored")

    @on(Button.Pressed, "#snap-del-btn")
    def _on_snapshot_delete(self) -> None:
        name = self._selected_snapshot or self.query_one("#snap-name", Input).value.strip()
        if not name:
            return
        self._storage.delete_snapshot(name)
        self._selected_snapshot = None
        self._refresh_all_tables()

    @on(Button.Pressed, "#state-close-btn")
    def _on_close_btn(self) -> None:
        self.dismiss(self._dirty)

    def action_close(self) -> None:
        self.dismiss(self._dirty)
