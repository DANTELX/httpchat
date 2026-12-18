"""Headless Textual Pilot tests for httpchat TUI."""

from pathlib import Path

import httpx
from textual.widgets import Checkbox, Input, OptionList, Select, Static, TabbedContent, TextArea

from httpchat.models import BodyMode, RequestMessage, ResponseMessage
from httpchat.session.storage import SessionStorage
from httpchat.ui.app import HttpChatApp
from httpchat.ui.modals.body_editor import BodyEditorModal
from httpchat.ui.modals.export_modal import ExportModal
from httpchat.ui.modals.file_picker import FilePickerModal
from httpchat.ui.modals.inspect_modal import DiffModal, InspectModal
from httpchat.ui.modals.search_modal import SearchModal
from httpchat.ui.modals.state_drawer import StateDrawerModal
from httpchat.ui.widgets.autocomplete_popup import AutocompletePopup, PromptAutocompletePopup
from httpchat.ui.widgets.bubble import RequestBubble, ResponseBubble
from httpchat.ui.widgets.composer import Composer


def _mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login":
            return httpx.Response(
                200,
                headers={"Set-Cookie": "sid=demo_sid; HttpOnly"},
                json={"token": "jwt_demo_token"},
            )
        if request.url.path == "/long":
            lines = {f"key_{i}": f"value_{i}" for i in range(40)}
            return httpx.Response(200, json=lines)
        if request.url.path == "/echo":
            return httpx.Response(201, json={"received": request.content.decode("utf-8")})
        if request.url.path == "/report.pdf":
            return httpx.Response(
                200,
                headers={
                    "Content-Type": "application/pdf",
                    "Content-Disposition": 'attachment; filename="report.pdf"',
                },
                content=b"%PDF-1.4\nhello",
            )
        if request.url.path == "/v2":
            return httpx.Response(200, json={"hello": "v2"})
        return httpx.Response(200, json={"hello": "world"})

    return httpx.MockTransport(handler)


async def test_tui_send_request_and_render_bubbles() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        url_input = app.query_one("#url-input", Input)
        url_input.value = "/echo"
        app.query_one("#method-select", Select).value = "POST"
        app.query_one("#body-mode-select", Select).value = BodyMode.JSON.value
        app.query_one("#body-area", TextArea).load_text('{"name":"alice"}')
        await pilot.pause()

        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        req_bubbles = list(app.query(RequestBubble))
        resp_bubbles = list(app.query(ResponseBubble))
        assert len(req_bubbles) == 1
        assert len(resp_bubbles) == 1
        assert isinstance(app.messages[0], RequestMessage)
        assert isinstance(app.messages[1], ResponseMessage)
        assert app.messages[1].status_code == 201


async def test_tui_collapsible_long_response_and_toggle() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        app.query_one("#url-input", Input).value = "/long"
        await pilot.pause()
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_bubble = app.query_one(ResponseBubble)
        assert resp_bubble._is_collapsible is True
        assert resp_bubble.expanded is False

        resp_bubble.focus()
        await pilot.press("space")
        await pilot.pause()
        assert resp_bubble.expanded is True

        await pilot.press("enter")
        await pilot.pause()
        assert resp_bubble.expanded is False


async def test_tui_live_preview_and_validation_errors() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        composer = app.query_one(Composer)
        assert composer.preview_visible is False

        await pilot.press("ctrl+p")
        await pilot.pause()
        assert composer.preview_visible is True

        app.query_one("#url-input", Input).value = "/login"
        app.query_one("#method-select", Select).value = "POST"
        app.query_one("#body-mode-select", Select).value = BodyMode.JSON.value
        app.query_one("#body-area", TextArea).load_text('{"broken": ')
        await pilot.pause()

        val_bar = app.query_one("#validation-bar", Static)
        assert val_bar.has_class("val-err")

        # Attempting to send invalid JSON should be blocked cleanly
        await pilot.press("ctrl+enter")
        await pilot.pause()
        assert len(app.messages) == 0

        # Fix JSON -> raw preview updates & validation turns OK
        app.query_one("#body-area", TextArea).load_text('{"ok": true}')
        await pilot.pause()
        assert val_bar.has_class("val-ok")
        preview_text = str(app.query_one("#raw-preview-text", Static).render())
        assert "POST /login HTTP/1.1" in preview_text


async def test_tui_header_autocomplete_popup_and_tab_accept() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        header_input = app.query_one("#header-input", Input)
        header_input.focus()
        await pilot.press("c", "t", "y")
        await pilot.pause()

        popup = app.query_one(AutocompletePopup)
        assert popup.is_open is True
        assert popup.matches[0].text == "Content-Type"

        await pilot.press("tab")
        await pilot.pause()
        assert header_input.value == "Content-Type: "
        assert popup.is_open is True

        await pilot.press("j", "s", "o", "n", "tab")
        await pilot.pause()
        assert header_input.value == "Content-Type: application/json"

        await pilot.press("enter")
        await pilot.pause()
        assert header_input.value == ""
        assert app.query_one(Composer).current_payload()[2]["Content-Type"] == "application/json"


async def test_tui_file_picker_attaches_multipart_file(tmp_path: Path) -> None:
    sample = tmp_path / "notes.txt"
    sample.write_text("hello multipart", encoding="utf-8")

    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+o")
        await pilot.pause()
        assert isinstance(app.screen, FilePickerModal)

        app.screen.query_one("#file-path-input", Input).value = str(sample)
        await pilot.click("#file-confirm-btn")
        await pilot.pause()

        _method, _url, _hdrs, body = app.query_one(Composer).current_payload()
        assert body.mode == BodyMode.MULTIPART
        assert len(body.parts) == 1
        assert body.parts[0].filename == "notes.txt"


async def test_tui_binary_response_save_and_discard(tmp_path: Path) -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        # First download -> Save to disk
        app.query_one("#url-input", Input).value = "/report.pdf"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_id = app.messages[1].id
        assert resp_id in app.pending_downloads

        await pilot.click(f"#save-{resp_id}")
        await pilot.pause()
        assert isinstance(app.screen, FilePickerModal)

        save_dest = tmp_path / "saved-report.pdf"
        app.screen.query_one("#file-path-input", Input).value = str(save_dest)
        await pilot.click("#file-confirm-btn")
        await pilot.pause()

        assert save_dest.read_bytes() == b"%PDF-1.4\nhello"
        assert resp_id not in app.pending_downloads
        resp_msg = app.messages[1]
        assert isinstance(resp_msg, ResponseMessage)
        assert resp_msg.file_info is not None
        assert resp_msg.file_info.status == "saved"

        # Second download -> Discard
        app.query_one("#url-input", Input).value = "/report.pdf"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_id_2 = app.messages[3].id
        assert resp_id_2 in app.pending_downloads
        await pilot.click(f"#discard-{resp_id_2}")
        await pilot.pause()

        assert resp_id_2 not in app.pending_downloads
        resp_msg_2 = app.messages[3]
        assert isinstance(resp_msg_2, ResponseMessage)
        assert resp_msg_2.file_info is not None
        assert resp_msg_2.file_info.status == "discarded"


async def test_tui_inspect_duplicate_and_diff_bubbles() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        composer = app.query_one(Composer)
        composer.add_header_from_line("Authorization: Bearer secret-123")
        app.query_one("#url-input", Input).value = "/v1"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        app.query_one("#url-input", Input).value = "/v2"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        req_bubble = list(app.query(RequestBubble))[0]
        req_bubble.focus()
        await pilot.pause()

        # Inspect modal -> masked by default, toggle unmasks
        await pilot.press("i")
        await pilot.pause()
        assert isinstance(app.screen, InspectModal)
        raw_masked = str(app.screen.query_one("#inspect-raw-text", Static).render())
        assert "secret-123" not in raw_masked
        assert "Bearer ••••••••" in raw_masked

        app.screen.query_one("#inspect-mask-cb", Checkbox).value = False
        await pilot.pause()
        raw_unmasked = str(app.screen.query_one("#inspect-raw-text", Static).render())
        assert "secret-123" in raw_unmasked
        await pilot.press("escape")
        await pilot.pause()

        # Duplicate request to composer
        req_bubble.focus()
        await pilot.press("r")
        await pilot.pause()
        assert app.query_one("#url-input", Input).value == "https://api.example.com/v1"

        # Diff two responses
        resp_bubble = list(app.query(ResponseBubble))[0]
        resp_bubble.focus()
        await pilot.press("v")
        await pilot.pause()
        assert isinstance(app.screen, DiffModal)
        diff_text = str(app.screen.query_one("#diff-output", Static).render())
        assert "v2" in diff_text
        await pilot.press("escape")


async def test_tui_carryover_pin_and_state_drawer_snapshots(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="phase3-state",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        app.query_one("#url-input", Input).value = "/login"
        app.query_one("#method-select", Select).value = "POST"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_id = app.messages[1].id
        await pilot.click(f"#pin-{resp_id}")
        await pilot.pause()

        assert len(app.state.cookies) == 1
        assert app.state.cookies[0].name == "sid"
        assert app.state.persistent_headers["Authorization"].value == "Bearer jwt_demo_token"

        # Open StateDrawerModal (Ctrl+S), toggle cookie, and save snapshot
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert isinstance(app.screen, StateDrawerModal)

        await pilot.click("#cookie-toggle-btn")
        await pilot.pause()
        assert app.state.cookies[0].enabled is False

        # Switch to Snapshots tab and save snapshot
        snapshots_tab = app.screen.query_one(TabbedContent).get_tab("tab-snapshots")
        await pilot.click(snapshots_tab)
        await pilot.pause(0.25)

        app.screen.query_one("#snap-name", Input).value = "login_snap"
        await pilot.click("#snap-save-btn")
        await pilot.pause(0.1)
        assert "login_snap" in storage.list_snapshots()

        await pilot.click("#state-close-btn")
        await pilot.pause()

        # Verify JSONL transcript persisted on disk
        loaded = storage.load_session("phase3-state")
        assert len(loaded.messages) == 2
        assert loaded.state.persistent_headers["Authorization"].value == "Bearer jwt_demo_token"


async def test_tui_search_and_export_modals(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="phase3-search",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.press("ctrl+g")
        await pilot.pause()
        app.query_one("#url-input", Input).value = "/login"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)
        app.query_one("#url-input", Input).value = "/v2"
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        # Ctrl+F search for jwt_demo_token and jump to matched bubble
        await pilot.press("ctrl+f")
        await pilot.pause()
        assert isinstance(app.screen, SearchModal)
        app.screen.query_one("#search-query-input", Input).value = "jwt_demo_token"
        await pilot.pause()
        assert app.screen.query_one("#search-results", OptionList).option_count == 1
        await pilot.click("#search-jump-btn")
        await pilot.pause()

        # Ctrl+E export masked Markdown report to tmp_path
        export_dest = tmp_path / "session.md"
        await pilot.press("ctrl+e")
        await pilot.pause()
        assert isinstance(app.screen, ExportModal)
        app.screen.query_one("#export-path-input", Input).value = str(export_dest)
        await pilot.click("#export-exec-btn")
        await pilot.pause()

        assert export_dest.exists()
        text = export_dest.read_text(encoding="utf-8")
        assert "phase3-search" in text
        assert "demo_sid" not in text


async def test_tui_prompt_step_by_step_build_autocomplete_and_send() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        composer = app.query_one(Composer)
        assert composer.mode == "prompt"

        prompt = app.query_one("#prompt-input", Input)
        assert prompt.has_focus

        # Step 1: Method + path shorthand updates live raw draft
        prompt.value = "POST /echo"
        await pilot.press("enter")
        await pilot.pause()
        draft_text = str(app.query_one("#draft-preview-text", Static).render())
        assert "POST /echo HTTP/1.1" in draft_text

        # Step 2: Slash command + header autocomplete with Tab
        await pilot.press("/", "h")
        await pilot.pause()
        p_popup = app.query_one(PromptAutocompletePopup)
        assert p_popup.is_open is True
        await pilot.press("tab")
        await pilot.pause()
        assert prompt.value == "/header "

        await pilot.press("c", "t", "y", "tab")
        await pilot.pause()
        assert prompt.value == "/header Content-Type: "

        await pilot.press("j", "s", "o", "n", "tab")
        await pilot.pause()
        assert prompt.value == "/header Content-Type: application/json"
        await pilot.press("enter")
        await pilot.pause()

        draft_text = str(app.query_one("#draft-preview-text", Static).render())
        assert "Content-Type: application/json" in draft_text

        # Step 3: Set JSON body inline & send via /send
        prompt.value = '/json {"name":"alice"}'
        await pilot.press("enter")
        await pilot.pause()
        draft_text = str(app.query_one("#draft-preview-text", Static).render())
        assert '{"name":"alice"}' in draft_text

        prompt.value = "/send"
        await pilot.press("enter")
        await pilot.pause(0.1)

        assert len(app.messages) == 2
        assert isinstance(app.messages[1], ResponseMessage)
        assert app.messages[1].status_code == 201


async def test_tui_prompt_history_clear_body_editor_and_gui_toggle() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        composer = app.query_one(Composer)
        prompt = app.query_one("#prompt-input", Input)

        prompt.value = "PUT /items/7"
        await pilot.press("enter")
        await pilot.pause()

        # Up arrow recalls previous command
        await pilot.press("up")
        await pilot.pause()
        assert prompt.value == "PUT /items/7"

        # /body opens BodyEditorModal -> Apply updates draft
        prompt.value = "/body"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, BodyEditorModal)
        app.screen.query_one("#body-editor-area", TextArea).load_text('{"active": true}')
        await pilot.click("#body-apply-btn")
        await pilot.pause()
        assert composer.draft.body.content == '{"active": true}'

        # Ctrl+P switches draft preview to curl in Prompt mode
        await pilot.press("ctrl+p")
        await pilot.pause()
        draft_text = str(app.query_one("#draft-preview-text", Static).render())
        assert "curl -X PUT" in draft_text

        # Ctrl+G switches to Form mode preserving draft state
        await pilot.press("ctrl+g")
        await pilot.pause()
        assert composer.mode == "form"
        assert app.query_one("#url-input", Input).value == "/items/7"
        assert app.query_one("#method-select", Select).value == "PUT"

        # Ctrl+G switches back to Prompt mode & /clear resets draft
        await pilot.press("ctrl+g")
        await pilot.pause()
        assert composer.mode == "prompt"
        prompt.value = "/clear"
        await pilot.press("enter")
        await pilot.pause()
        assert composer.draft.url == ""
        assert composer.draft.method == "GET"
