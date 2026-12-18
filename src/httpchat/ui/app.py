"""Main Textual application for httpchat."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import httpx
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer

from httpchat.http_engine.client import HttpClient
from httpchat.http_engine.curl_export import to_curl
from httpchat.models import RequestBody, RequestMessage, ResponseMessage, SessionState
from httpchat.ui.modals.file_picker import FilePickerModal
from httpchat.ui.modals.inspect_modal import DiffModal, InspectModal
from httpchat.ui.widgets.bubble import MessageBubble, ResponseBubble
from httpchat.ui.widgets.chat_viewport import ChatViewport
from httpchat.ui.widgets.composer import Composer
from httpchat.ui.widgets.status_bar import StatusBar


def _default_session_id() -> str:
    return datetime.now().strftime("%Y-%m-%d-session")


class HttpChatApp(App[None]):
    """Conversational CLI HTTP client powered by Textual and httpx."""

    TITLE = "httpchat"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+enter", "send_request", "Send", priority=True),
        Binding("ctrl+p", "toggle_preview", "Raw Preview", priority=True),
        Binding("ctrl+o", "pick_file", "Attach File", priority=True),
        Binding("i", "inspect_bubble", "Inspect", show=True),
        Binding("c", "copy_bubble_curl", "Copy curl", show=True),
        Binding("r", "duplicate_bubble", "Duplicate", show=True),
        Binding("v", "diff_bubble", "Diff", show=True),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(
        self,
        base_url: str = "",
        session_id: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__()
        self.base_url = base_url.strip()
        self.session_id = session_id or _default_session_id()
        self.state = SessionState()
        self.http_client = HttpClient(transport=transport)
        self.messages: list[RequestMessage | ResponseMessage] = []
        self.pending_downloads: dict[str, bytes] = {}
        self._msg_seq = 0

    def compose(self) -> ComposeResult:
        yield StatusBar(
            session_id=self.session_id,
            base_url=self.base_url,
            recording=True,
            cookie_count=len(self.state.cookies),
            header_count=len(self.state.persistent_headers),
            var_count=len(self.state.variables),
        )
        yield ChatViewport()
        yield Composer(base_url=self.base_url, variables=self.state.variables)
        yield Footer()

    async def on_unmount(self) -> None:
        await self.http_client.aclose()

    def _next_msg_id(self) -> str:
        self._msg_seq += 1
        return f"msg_{self._msg_seq:02d}"

    def _sync_status_bar(self, in_flight: bool | None = None) -> None:
        bar = self.query_one(StatusBar)
        bar.update_status(
            session_id=self.session_id,
            base_url=self.base_url,
            cookie_count=len([c for c in self.state.cookies if c.enabled]),
            header_count=len([h for h in self.state.persistent_headers.values() if h.enabled]),
            var_count=len(self.state.variables),
            in_flight=in_flight,
        )

    def action_send_request(self) -> None:
        """Validate and trigger sending the request currently in the composer."""
        self.query_one(Composer).trigger_send()

    def action_toggle_preview(self) -> None:
        """Toggle the live raw HTTP preview pane."""
        self.query_one(Composer).toggle_preview()

    def action_pick_file(self) -> None:
        """Open the built-in file picker modal to attach a file to the composer."""

        def _handle_pick(path: Path | None) -> None:
            if path is not None:
                self.query_one(Composer).attach_file(path)

        self.push_screen(FilePickerModal(mode="open"), callback=_handle_pick)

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
            self.notify(f"Discarded {resp.file_info.filename}", title="Payload Discarded")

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

    @on(Composer.PickFileRequested)
    def _on_pick_file_requested(self) -> None:
        self.action_pick_file()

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
            viewport.add_message(req_msg)
            viewport.add_message(resp_msg)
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
            viewport.add_message(err_msg)
            self.notify(str(exc), title="HTTP Error", severity="error")
        finally:
            self._sync_status_bar(in_flight=False)
