"""Main Textual application for httpchat."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Literal

import httpx
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import Input

from httpchat.config import AppConfig, ConfigStore
from httpchat.http_engine.client import HttpClient
from httpchat.http_engine.curl_export import to_curl
from httpchat.models import (
    RequestBody,
    RequestMessage,
    ResponseMessage,
    SessionState,
    SessionTranscript,
)
from httpchat.session.exporter import (
    export_http_file,
    export_jsonl,
    export_markdown,
    replay_transcript,
)
from httpchat.session.search import SearchHit
from httpchat.session.state import SessionStateManager, apply_carryover, detect_carryover
from httpchat.session.storage import SessionStorage
from httpchat.themes import (
    DEFAULT_SCHEME,
    THEME_NAMES,
    ColorScheme,
    get_scheme,
    list_schemes,
    resolve_scheme,
)
from httpchat.ui.modals.body_editor import BodyEditorModal
from httpchat.ui.modals.export_modal import ExportAction, ExportModal
from httpchat.ui.modals.file_picker import FilePickerModal
from httpchat.ui.modals.help_modal import HelpModal
from httpchat.ui.modals.inspect_modal import DiffModal, InspectModal
from httpchat.ui.modals.search_modal import SearchModal
from httpchat.ui.modals.state_drawer import StateDrawerModal
from httpchat.ui.modals.theme_modal import ThemeModal
from httpchat.ui.widgets.bubble import MessageBubble, ResponseBubble
from httpchat.ui.widgets.chat_viewport import ChatArea, ChatViewport
from httpchat.ui.widgets.composer import Composer
from httpchat.ui.widgets.status_bar import KeyBar, StatusBar


def _default_session_id() -> str:
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


class HttpChatApp(App[None]):
    """Conversational CLI HTTP client powered by Textual and httpx."""

    TITLE = "httpchat"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+enter", "send_request", "Send", priority=True),
        Binding("ctrl+p", "toggle_preview", "Raw/curl", priority=True),
        Binding("ctrl+s", "open_state_drawer", "State", priority=True),
        Binding("ctrl+f", "open_search", "Search", priority=True),
        Binding("ctrl+e", "open_export", "Export", priority=True),
        Binding("ctrl+o", "pick_file", "File", priority=True),
        Binding("ctrl+up", "focus_prev_bubble", "Prev Bubble", priority=True),
        Binding("ctrl+down", "focus_next_bubble", "Next Bubble", priority=True),
        Binding("escape", "focus_prompt", "Focus Prompt", show=False),
        Binding("j", "step_next_bubble", "Next Bubble", show=False),
        Binding("k", "step_prev_bubble", "Prev Bubble", show=False),
        Binding("left_square_bracket", "step_prev_bubble", "Prev Bubble", show=False),
        Binding("right_square_bracket", "step_next_bubble", "Next Bubble", show=False),
        Binding("i", "inspect_bubble", "Inspect", show=False),
        Binding("c", "copy_bubble_curl", "Copy curl", show=False),
        Binding("r", "duplicate_bubble", "Duplicate", show=False),
        Binding("v", "diff_bubble", "Diff", show=False),
        Binding("G", "scroll_to_latest", "Latest Bubble", show=False),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(
        self,
        base_url: str = "",
        session_id: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        storage: SessionStorage | None = None,
        config_store: ConfigStore | None = None,
    ) -> None:
        super().__init__()
        self.base_url = base_url.strip()
        self.session_id = session_id or _default_session_id()
        self.state = SessionState()
        self.state_manager = SessionStateManager(self.state)
        self.storage = storage or self._create_default_storage()
        self.config_store = config_store or ConfigStore(config_dir=self.storage.config_dir)
        self.config: AppConfig = self.config_store.load()
        for scheme in list_schemes():
            self.register_theme(scheme.to_textual_theme())
        self.color_scheme: ColorScheme = resolve_scheme(self.config.ui.theme)
        self.theme = self.color_scheme.textual_theme_name
        self.http_client = HttpClient(transport=transport)
        self.autosave: bool = self.config.session.autosave
        self.pretty_output: bool = self.config.ui.pretty_output
        self.messages: list[RequestMessage | ResponseMessage] = []
        self.pending_downloads: dict[str, bytes] = {}
        self._msg_seq = 0

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Provide fallback values for all custom `$hc-*` CSS variables."""
        return DEFAULT_SCHEME.css_variables()

    @staticmethod
    def _create_default_storage() -> SessionStorage:
        try:
            return SessionStorage()
        except OSError:
            fallback = Path(tempfile.gettempdir()) / f"httpchat-{os.getuid()}"
            return SessionStorage(config_dir=fallback)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Disable app-level shortcuts while a ModalScreen is active (except quit)."""
        return action == "quit" or not isinstance(self.screen, ModalScreen)

    def compose(self) -> ComposeResult:
        yield StatusBar(
            session_id=self.session_id,
            base_url=self.base_url,
            autosave=self.autosave,
            pretty_output=self.pretty_output,
            cookie_count=len(self.state.cookies),
            header_count=len(self.state.persistent_headers),
            var_count=len(self.state.variables),
        )
        yield ChatArea(pretty_output=self.pretty_output)
        yield Composer(base_url=self.base_url, variables=self.state.variables)
        yield KeyBar()

    def on_mount(self) -> None:
        path = self.storage.session_path(self.session_id)
        if path.exists():
            try:
                transcript = self.storage.load_session(self.session_id)
                self._load_transcript_into_ui(transcript)
            except Exception:
                self.storage.start_session(self.current_transcript())
        else:
            self.storage.start_session(self.current_transcript())
        if self.config_store.last_load_error:
            self.notify(
                f"Config warning: {self.config_store.last_load_error}",
                title="Config",
                severity="warning",
            )
        self.query_one("#prompt-input", Input).focus()

    async def on_unmount(self) -> None:
        await self.http_client.aclose()

    def current_transcript(self) -> SessionTranscript:
        """Build a SessionTranscript snapshot of the active conversation."""
        return SessionTranscript(
            session_id=self.session_id,
            base_url=self.base_url,
            state=self.state,
            messages=list(self.messages),
        )

    def _load_transcript_into_ui(self, transcript: SessionTranscript) -> None:
        self.session_id = transcript.session_id
        if transcript.base_url:
            self.base_url = transcript.base_url
        self.state_manager.replace_state(transcript.state)
        self.messages = list(transcript.messages)
        self._msg_seq = len(self.messages)

        viewport = self.query_one(ChatViewport)
        viewport.clear_messages()
        for msg in self.messages:
            viewport.add_message(msg)

        self._on_state_updated(record=False)

    def _next_msg_id(self) -> str:
        self._msg_seq += 1
        return f"msg_{self._msg_seq:02d}"

    def _sync_status_bar(self, in_flight: bool | None = None) -> None:
        bar = self.query_one(StatusBar)
        bar.update_status(
            session_id=self.session_id,
            base_url=self.base_url,
            autosave=self.autosave,
            pretty_output=self.pretty_output,
            cookie_count=len([c for c in self.state.cookies if c.enabled]),
            header_count=len([h for h in self.state.persistent_headers.values() if h.enabled]),
            var_count=len(self.state.variables),
            in_flight=in_flight,
        )

    def _recent_urls(self) -> list[str]:
        return [m.url for m in self.messages if isinstance(m, RequestMessage)]

    def _on_state_updated(self, record: bool = True) -> None:
        self._sync_status_bar()
        self.query_one(Composer).set_context(
            self.base_url,
            self.state.variables,
            recent_urls=self._recent_urls(),
        )
        if record and self.autosave:
            self.storage.append_state(self.session_id, self.state)

    def _refresh_themed_widgets(self) -> None:
        self.query_one(StatusBar).refresh_theme()
        self.query_one(KeyBar).refresh_theme()
        self.query_one(ChatViewport).refresh_theme()
        self.query_one(Composer).refresh_theme()

    def apply_theme_preview(self, scheme: ColorScheme) -> None:
        """Apply a colorscheme live across the app without persisting it to disk."""
        self.color_scheme = scheme
        self.theme = scheme.textual_theme_name
        self._refresh_themed_widgets()

    def action_open_theme_picker(self) -> None:
        """Open the interactive colorscheme picker modal with live preview."""

        def _handle_choice(chosen: ColorScheme | None) -> None:
            if chosen is not None:
                self.action_set_theme(chosen.name)

        self.push_screen(
            ThemeModal(self.color_scheme, on_preview=self.apply_theme_preview),
            callback=_handle_choice,
        )

    def action_set_theme(self, theme_name: str = "") -> None:
        """Open the theme picker modal or directly switch & persist a colorscheme."""
        if not theme_name:
            self.action_open_theme_picker()
            return

        composer = self.query_one(Composer)
        scheme = get_scheme(theme_name)
        if scheme is None:
            composer.show_feedback(
                f"Unknown theme '{theme_name}'. Available: {', '.join(THEME_NAMES)}",
                is_error=True,
            )
            return

        self.apply_theme_preview(scheme)
        self.config.ui.theme = scheme.name
        try:
            self.config_store.save(self.config)
        except OSError as exc:
            self.notify(f"Could not save config: {exc}", title="Config", severity="warning")

        composer.show_feedback(f"Theme set to {scheme.name}")
        self.notify(f"Theme: {scheme.display_name} ({scheme.name})", title="Theme")

    def action_set_autosave(
        self,
        mode: Literal["toggle", "pause", "resume"] = "toggle",
    ) -> None:
        """Toggle, pause, or resume automatic JSONL session persistence."""
        if mode == "pause":
            self.autosave = False
        elif mode == "resume":
            self.autosave = True
        else:
            self.autosave = not self.autosave
        self._sync_status_bar()
        self.notify(
            "Session auto-save enabled" if self.autosave else "Session auto-save paused",
            title="Auto-Save",
        )

    def action_set_output_format(
        self,
        mode: Literal["toggle", "pretty", "raw"] = "toggle",
    ) -> None:
        """Toggle or set pretty (formatted + highlighted) vs. raw bubble output."""
        if mode == "pretty":
            self.pretty_output = True
        elif mode == "raw":
            self.pretty_output = False
        else:
            self.pretty_output = not self.pretty_output
        self.query_one(ChatViewport).set_all_pretty_output(self.pretty_output)
        self._sync_status_bar()
        self.notify(
            "Bubble output: pretty" if self.pretty_output else "Bubble output: raw",
            title="Output Format",
        )

    def action_send_request(self) -> None:
        """Validate and trigger sending the request currently in the composer."""
        self.query_one(Composer).trigger_send()

    def action_toggle_preview(self) -> None:
        """Toggle the live draft strip between Raw HTTP/1.1 and curl."""
        self.query_one(Composer).toggle_preview_format()

    def action_pick_file(self, file_mode: str | None = None) -> None:
        """Open the built-in file picker modal to attach a file to the composer."""

        def _handle_pick(path: Path | None) -> None:
            if path is not None:
                mode_arg = (
                    "binary"
                    if file_mode == "binary"
                    else ("multipart" if file_mode == "multipart" else None)
                )
                self.query_one(Composer).attach_file(path, file_mode=mode_arg)

        self.push_screen(FilePickerModal(mode="open"), callback=_handle_pick)

    def action_open_state_drawer(
        self,
        initial_tab: Literal["cookies", "hdrs", "snapshots"] = "cookies",
    ) -> None:
        """Open the Session State, Cookie Jar & Snapshots drawer (Ctrl+S)."""

        def _handle_close(dirty: bool | None) -> None:
            if dirty:
                self._on_state_updated(record=True)

        self.push_screen(
            StateDrawerModal(self.state_manager, self.storage, initial_tab=initial_tab),
            callback=_handle_close,
        )

    def action_open_search(self) -> None:
        """Open the in-session and cross-session fuzzy search modal (Ctrl+F)."""

        def _handle_hit(hit: SearchHit | None) -> None:
            if hit is None:
                return
            if hit.session_id != self.session_id:
                try:
                    loaded = self.storage.load_session(hit.session_id)
                except OSError as exc:
                    self.notify(str(exc), title="Load Error", severity="error")
                    return
                self._load_transcript_into_ui(loaded)
            viewport = self.query_one(ChatViewport)
            self.call_after_refresh(viewport.focus_message, hit.message_id)

        self.push_screen(
            SearchModal(self.current_transcript(), self.storage),
            callback=_handle_hit,
        )

    def action_open_export(
        self,
        initial_mode: Literal["md", "http", "jsonl", "replay"] = "md",
    ) -> None:
        """Open the Export & Session Replay modal (Ctrl+E)."""

        def _handle_action(action: ExportAction | None) -> None:
            if action is None:
                return
            if action.kind == "replay":
                self._execute_replay(action.base_url_override)
                return

            transcript = self.current_transcript()
            if action.format == "md":
                content = export_markdown(transcript, mask_secrets=action.mask_secrets)
            elif action.format == "http":
                content = export_http_file(transcript, mask_secrets=action.mask_secrets)
            else:
                content = export_jsonl(transcript, mask_secrets=action.mask_secrets)

            out = Path(action.output_path).expanduser()
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(content, encoding="utf-8")
            self.notify(f"Exported {action.format.upper()} to {out}", title="Export Complete")

        self.push_screen(
            ExportModal(self.session_id, self.base_url, initial_mode=initial_mode),
            callback=_handle_action,
        )

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        """Keep the quiet KeyBar aligned with the focused region."""
        if isinstance(self.screen, ModalScreen):
            return
        key_bar = self.query_one(KeyBar)
        if isinstance(event.widget, MessageBubble):
            key_bar.set_mode("bubble")
        elif isinstance(event.widget, ChatViewport):
            key_bar.set_mode("viewport")
        else:
            key_bar.set_mode("prompt")

    def action_focus_prompt(self) -> None:
        """Return focus straight to the command prompt."""
        self.query_one("#prompt-input", Input).focus()

    def action_focus_prev_bubble(self) -> None:
        """Jump from prompt to the latest bubble or step to the previous bubble."""
        viewport = self.query_one(ChatViewport)
        cur = self.focused if isinstance(self.focused, MessageBubble) else None
        viewport.focus_adjacent_bubble(cur, -1)

    def action_focus_next_bubble(self) -> None:
        """Step to the next bubble or return to the prompt after the last bubble."""
        viewport = self.query_one(ChatViewport)
        if isinstance(self.focused, MessageBubble):
            outcome = viewport.focus_adjacent_bubble(self.focused, 1)
            if outcome == "to_prompt":
                self.action_focus_prompt()
        elif isinstance(self.focused, ChatViewport):
            viewport.focus_adjacent_bubble(None, 1)

    def action_step_prev_bubble(self) -> None:
        """Step to the previous bubble when browsing chat history."""
        if not isinstance(self.focused, (MessageBubble, ChatViewport)):
            return
        cur = self.focused if isinstance(self.focused, MessageBubble) else None
        self.query_one(ChatViewport).focus_adjacent_bubble(cur, -1)

    def action_step_next_bubble(self) -> None:
        """Step to the next bubble when browsing chat history (clamps at bottom)."""
        if not isinstance(self.focused, (MessageBubble, ChatViewport)):
            return
        viewport = self.query_one(ChatViewport)
        items = viewport.bubbles()
        if not items:
            return
        if isinstance(self.focused, ChatViewport):
            target = items[0]
            target.scroll_visible(animate=False)
            target.focus()
            return
        try:
            idx = items.index(self.focused)
        except ValueError:
            return
        target = items[min(len(items) - 1, idx + 1)]
        target.scroll_visible(animate=False)
        target.focus()

    def action_scroll_to_latest(self) -> None:
        """Scroll to the bottom of the chat viewport (and focus latest bubble when browsing)."""
        if not isinstance(self.focused, (MessageBubble, ChatViewport)):
            return
        viewport = self.query_one(ChatViewport)
        viewport.scroll_to_latest(focus_latest=isinstance(self.focused, MessageBubble))

    def _selected_bubble_message(self) -> RequestMessage | ResponseMessage | None:
        focused = self.focused
        if isinstance(focused, MessageBubble):
            return focused.message
        return None

    def _find_related_request(
        self, message: RequestMessage | ResponseMessage
    ) -> RequestMessage | None:
        if isinstance(message, RequestMessage):
            return message
        for msg in self.messages:
            if isinstance(msg, RequestMessage) and msg.id == message.reply_to:
                return msg
        return None

    def action_inspect_bubble(self) -> None:
        """Open raw wire format and curl inspection modal for the focused bubble."""
        msg = self._selected_bubble_message()
        if msg is None:
            return
        self.push_screen(InspectModal(msg, related_request=self._find_related_request(msg)))

    def action_copy_bubble_curl(self) -> None:
        """Copy the focused bubble's request as a curl command."""
        msg = self._selected_bubble_message()
        if msg is None:
            return
        req = self._find_related_request(msg)
        if req is None:
            self.notify("No associated request to export as curl", severity="warning")
            return
        self.copy_to_clipboard(to_curl(req, mask_secrets=True))
        self.notify(f"Copied {req.id} as curl (secrets masked)", title="Copied")

    def action_duplicate_bubble(self) -> None:
        """Load the focused bubble's request back into the composer."""
        msg = self._selected_bubble_message()
        if msg is None:
            return
        req = self._find_related_request(msg)
        if req is None:
            self.notify("No associated request to duplicate", severity="warning")
            return
        self.query_one(Composer).load_request(req)
        self.notify(f"Loaded {req.method} {req.url} into composer", title="Duplicated")

    def action_diff_bubble(self) -> None:
        """Open the diff modal comparing the focused bubble with another bubble."""
        msg = self._selected_bubble_message()
        if msg is None:
            return
        if len(self.messages) < 2:
            self.notify("Send at least two messages to diff", severity="warning")
            return
        self.push_screen(DiffModal(msg, self.messages))

    @on(ResponseBubble.SaveRequested)
    def _on_save_requested(self, event: ResponseBubble.SaveRequested) -> None:
        bubble = event.bubble
        resp = bubble.resp
        if resp.file_info is None or resp.id not in self.pending_downloads:
            return

        def _handle_save(dest: Path | None) -> None:
            if dest is None:
                return
            payload = self.pending_downloads.pop(resp.id, None)
            if payload is None:
                return
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
            assert resp.file_info is not None
            resp.file_info.status = "saved"
            resp.file_info.saved_path = str(dest)
            bubble.refresh_file_card()
            if self.autosave:
                self.storage.update_file_info(self.session_id, resp.id, resp.file_info)
            self.notify(f"Saved file to {dest}", title="File Saved")

        self.push_screen(
            FilePickerModal(mode="save", default_filename=resp.file_info.filename),
            callback=_handle_save,
        )

    @on(ResponseBubble.DiscardRequested)
    def _on_discard_requested(self, event: ResponseBubble.DiscardRequested) -> None:
        bubble = event.bubble
        resp = bubble.resp
        self.pending_downloads.pop(resp.id, None)
        if resp.file_info is not None:
            resp.file_info.status = "discarded"
            bubble.refresh_file_card()
            if self.autosave:
                self.storage.update_file_info(self.session_id, resp.id, resp.file_info)
            self.notify(f"Discarded {resp.file_info.filename}", title="Payload Discarded")

    @on(ResponseBubble.PinCarryOverRequested)
    def _on_pin_carryover(self, event: ResponseBubble.PinCarryOverRequested) -> None:
        bubble = event.bubble
        if bubble.carryover is None or bubble.carryover.is_empty:
            return
        applied = apply_carryover(self.state_manager, bubble.carryover)
        bubble.mark_carryover_pinned()
        self._on_state_updated(record=True)
        self.notify(f"Pinned: {', '.join(applied)}", title="Session State Updated")

    @on(Composer.CommandActionRequested)
    def _on_command_action_requested(self, event: Composer.CommandActionRequested) -> None:
        res = event.result
        if res.kind == "open_state":
            tab: Literal["cookies", "hdrs", "snapshots"] = (
                "hdrs"
                if res.subtarget == "hdrs"
                else ("snapshots" if res.subtarget == "snapshots" else "cookies")
            )
            self.action_open_state_drawer(initial_tab=tab)
        elif res.kind == "open_search":
            self.action_open_search()
        elif res.kind == "open_export":
            mode: Literal["md", "http", "jsonl", "replay"] = (
                "http"
                if res.subtarget == "http"
                else (
                    "jsonl"
                    if res.subtarget == "jsonl"
                    else ("replay" if res.subtarget == "replay" else "md")
                )
            )
            self.action_open_export(initial_mode=mode)
        elif res.kind == "open_help":
            self.push_screen(HelpModal(initial_tab=res.help_tab))
        elif res.kind == "toggle_output_format":
            fmt_mode: Literal["toggle", "pretty", "raw"] = (
                "pretty"
                if res.subtarget == "pretty"
                else ("raw" if res.subtarget == "raw" else "toggle")
            )
            self.action_set_output_format(fmt_mode)
        elif res.kind == "toggle_autosave":
            mode_arg: Literal["toggle", "pause", "resume"] = (
                "pause"
                if res.subtarget == "pause"
                else ("resume" if res.subtarget == "resume" else "toggle")
            )
            self.action_set_autosave(mode_arg)
        elif res.kind == "set_theme":
            self.action_set_theme(res.subtarget)
        elif res.kind == "quit":
            self.exit()
        elif res.kind == "open_file_picker":
            self.action_pick_file(file_mode=res.file_mode)
        elif res.kind == "open_body_editor":
            composer = self.query_one(Composer)

            def _handle_body(body: RequestBody | None) -> None:
                if body is not None:
                    composer.set_body(body)

            self.push_screen(
                BodyEditorModal(
                    initial_body=composer.draft.body,
                    initial_mode=res.initial_body_mode,
                ),
                callback=_handle_body,
            )

    @on(Composer.SendRequested)
    def _on_send_requested(self, event: Composer.SendRequested) -> None:
        self._execute_http_exchange(
            method=event.method,
            url=event.url,
            headers=event.headers,
            body=event.body,
        )

    @work(exclusive=False)
    async def _execute_http_exchange(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: RequestBody,
    ) -> None:
        req_id = self._next_msg_id()
        resp_id = self._next_msg_id()
        viewport = self.query_one(ChatViewport)
        self._sync_status_bar(in_flight=True)

        try:
            req_msg, resp_msg, pending = await self.http_client.send(
                method=method,
                url=url,
                headers=headers,
                body=body,
                base_url=self.base_url,
                state=self.state,
                req_id=req_id,
                resp_id=resp_id,
            )
            if pending is not None:
                self.pending_downloads[resp_msg.id] = pending
            self.messages.extend([req_msg, resp_msg])
            self.query_one(Composer).record_recent_url(req_msg.url)
            if self.autosave:
                self.storage.append_message(self.session_id, req_msg)
                self.storage.append_message(self.session_id, resp_msg)
            carryover = detect_carryover(resp_msg, req_msg.url)
            viewport.add_message(req_msg)
            viewport.add_message(resp_msg, carryover=carryover)
        except Exception as exc:
            err_msg = ResponseMessage(
                id=resp_id,
                reply_to=req_id,
                status_code=0,
                reason="Request Failed",
                latency_ms=0,
                body=str(exc),
                raw_http=f"ERROR: {exc}",
            )
            self.messages.append(err_msg)
            if self.autosave:
                self.storage.append_message(self.session_id, err_msg)
            viewport.add_message(err_msg)
            self.notify(str(exc), title="HTTP Error", severity="error")
        finally:
            self._sync_status_bar(in_flight=False)

    @work(exclusive=True)
    async def _execute_replay(self, base_url_override: str) -> None:
        transcript = self.current_transcript()
        viewport = self.query_one(ChatViewport)
        self._sync_status_bar(in_flight=True)
        try:

            async def _on_step(req: RequestMessage, resp: ResponseMessage) -> None:
                self.messages.extend([req, resp])
                if self.autosave:
                    self.storage.append_message(self.session_id, req)
                    self.storage.append_message(self.session_id, resp)
                viewport.add_message(req)
                viewport.add_message(resp, carryover=detect_carryover(resp, req.url))

            steps = await replay_transcript(
                transcript,
                self.http_client,
                base_url_override=base_url_override or None,
                on_step=_on_step,
            )
            self.notify(f"Replayed {len(steps)} request(s)", title="Replay Complete")
        except Exception as exc:
            self.notify(str(exc), title="Replay Error", severity="error")
        finally:
            self._sync_status_bar(in_flight=False)
