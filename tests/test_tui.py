"""Headless Textual Pilot tests for the minimalist terminal-native httpchat TUI."""

import random
from pathlib import Path

import httpx
from textual.content import Content
from textual.widgets import DataTable, DirectoryTree, Input, OptionList, Static, TextArea

from httpchat.models import BodyMode, RequestMessage, ResponseMessage
from httpchat.session.storage import SessionStorage
from httpchat.ui.app import HttpChatApp
from httpchat.ui.modals.body_editor import BodyEditorModal
from httpchat.ui.modals.export_modal import ExportModal
from httpchat.ui.modals.file_picker import FilePickerModal
from httpchat.ui.modals.help_modal import HelpModal
from httpchat.ui.modals.inspect_modal import DiffModal, InspectModal
from httpchat.ui.modals.search_modal import SearchModal
from httpchat.ui.modals.state_drawer import StateDrawerModal
from httpchat.ui.widgets.autocomplete_popup import PromptAutocompletePopup
from httpchat.ui.widgets.bubble import RequestBubble, ResponseBubble
from httpchat.ui.widgets.chat_viewport import ChatViewport, ScrollToBottomButton
from httpchat.ui.widgets.composer import Composer
from httpchat.ui.widgets.mascot import WelcomeBanner, build_ping_text
from httpchat.ui.widgets.status_bar import KeyBar, StatusBar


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
        if request.url.path == "/many":
            extra_headers = {f"X-Hdr-{i:02d}": f"val-{i:02d}" for i in range(12)}
            lines = {f"key_{i}": f"value_{i}" for i in range(40)}
            return httpx.Response(200, headers=extra_headers, json=lines)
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
        if request.url.path == "/html":
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                content=b"<!DOCTYPE html><html><body><h1>Hello</h1><p>World</p></body></html>",
            )
        return httpx.Response(200, json={"hello": "world"})

    return httpx.MockTransport(handler)


async def test_tui_send_request_and_render_bubbles() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = 'POST /echo {"name":"alice"}'
        await pilot.press("enter")
        await pilot.pause()

        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        assert len(list(app.query(RequestBubble))) == 1
        assert len(list(app.query(ResponseBubble))) == 1
        assert isinstance(app.messages[0], RequestMessage)
        assert isinstance(app.messages[1], ResponseMessage)
        assert app.messages[1].status_code == 201


async def test_tui_collapsible_long_response_and_toggle() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "GET /long"
        await pilot.press("enter")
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


async def test_tui_independent_header_and_body_expand_collapse() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "GET /many"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_bubble = app.query_one(ResponseBubble)
        hdrs_widget = resp_bubble.query_one(f"#hdrs-{resp_bubble.resp.id}", Static)
        body_widget = resp_bubble.query_one(f"#body-{resp_bubble.resp.id}", Static)

        assert resp_bubble._headers_collapsible is True
        assert resp_bubble._body_collapsible is True
        assert resp_bubble.headers_expanded is False
        assert resp_bubble.body_expanded is False
        assert resp_bubble.expanded is False
        assert "X-Hdr-11" not in str(hdrs_widget.render())
        assert "key_39" not in str(body_widget.render())

        resp_bubble.focus()
        # Expand only headers with 'h'
        await pilot.press("h")
        await pilot.pause()
        assert resp_bubble.headers_expanded is True
        assert resp_bubble.body_expanded is False
        assert resp_bubble.expanded is False
        assert "X-Hdr-11" in str(hdrs_widget.render())
        assert "key_39" not in str(body_widget.render())

        # Expand body independently with 'b'
        await pilot.press("b")
        await pilot.pause()
        assert resp_bubble.headers_expanded is True
        assert resp_bubble.body_expanded is True
        assert resp_bubble.expanded is True
        assert "X-Hdr-11" in str(hdrs_widget.render())
        assert "key_39" in str(body_widget.render())

        # Collapse only headers with 'h'
        await pilot.press("h")
        await pilot.pause()
        assert resp_bubble.headers_expanded is False
        assert resp_bubble.body_expanded is True
        assert resp_bubble.expanded is False
        assert "X-Hdr-11" not in str(hdrs_widget.render())
        assert "key_39" in str(body_widget.render())

        # Space expands remaining collapsed section, then collapses both
        await pilot.press("space")
        await pilot.pause()
        assert resp_bubble.headers_expanded is True
        assert resp_bubble.body_expanded is True
        assert resp_bubble.expanded is True

        await pilot.press("space")
        await pilot.pause()
        assert resp_bubble.headers_expanded is False
        assert resp_bubble.body_expanded is False
        assert resp_bubble.expanded is False

        # Clicking inline header/body toggles independently
        await pilot.click(f"#hdr-tog-{resp_bubble.resp.id}")
        await pilot.pause()
        assert resp_bubble.headers_expanded is True
        assert resp_bubble.body_expanded is False

        body_tog = resp_bubble.query_one(f"#body-tog-{resp_bubble.resp.id}", Static)
        body_tog.scroll_visible(animate=False)
        await pilot.pause()
        await pilot.click(f"#body-tog-{resp_bubble.resp.id}")
        await pilot.pause()
        assert resp_bubble.headers_expanded is True
        assert resp_bubble.body_expanded is True

        # RequestBubble with >8 headers and short body: 'h' expands & collapses back; 'b' is no-op
        prompt.focus()
        for i in range(10):
            prompt.value = f"header X-Req-{i}: {i}"
            await pilot.press("enter")
        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        req_bubble = list(app.query(RequestBubble))[1]
        req_bubble.focus()
        assert req_bubble._headers_collapsible is True
        assert req_bubble._body_collapsible is False

        await pilot.press("b")
        await pilot.pause()
        assert req_bubble.body_expanded is False

        await pilot.press("h")
        await pilot.pause()
        assert req_bubble.headers_expanded is True
        assert req_bubble.expanded is True

        await pilot.press("h")
        await pilot.pause()
        assert req_bubble.headers_expanded is False
        assert req_bubble.expanded is False


async def test_tui_pretty_and_raw_output_toggle() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        status = app.query_one(StatusBar)
        assert app.pretty_output is True
        assert "pretty" in str(status.render())

        prompt.value = 'POST /echo {"name":"alice"}'
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        req_bubble = app.query_one(RequestBubble)
        req_body = req_bubble.query_one(f"#body-{req_bubble.req.id}", Static)
        req_rendered = req_body.render()
        assert isinstance(req_rendered, Content)
        assert len(req_rendered.spans) > 0
        assert req_rendered.plain == '{\n  "name": "alice"\n}'

        prompt.value = "GET /html"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        html_resp = list(app.query(ResponseBubble))[1]
        html_body = html_resp.query_one(f"#body-{html_resp.resp.id}", Static)
        html_hdr = html_resp.query_one(f"#hdr-{html_resp.resp.id}", Static)
        html_rendered = html_body.render()
        assert isinstance(html_rendered, Content)
        assert len(html_rendered.spans) > 0
        assert "  <body>\n    <h1>\n      Hello\n    </h1>" in html_rendered.plain
        assert "html" in str(html_hdr.render())

        # Per-bubble toggle via 'f' affects only the focused bubble
        html_resp.focus()
        await pilot.press("f")
        await pilot.pause()
        assert html_resp.pretty_output is False
        assert req_bubble.pretty_output is True
        raw_rendered = html_body.render()
        assert str(raw_rendered) == (
            "<!DOCTYPE html><html><body><h1>Hello</h1><p>World</p></body></html>"
        )
        assert "raw" in str(html_hdr.render())
        assert isinstance(req_body.render(), Content)

        # Toggle back to pretty
        await pilot.press("f")
        await pilot.pause()
        assert html_resp.pretty_output is True
        assert isinstance(html_body.render(), Content)

        # Global toggle via 'format raw' switches all bubbles and new bubbles
        prompt.focus()
        prompt.value = "format raw"
        await pilot.press("enter")
        await pilot.pause()
        assert app.pretty_output is False
        assert "raw" in str(status.render())
        assert req_bubble.pretty_output is False
        assert html_resp.pretty_output is False
        assert str(req_body.render()) == '{"name":"alice"}'

        prompt.value = "GET /html"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)
        new_html_resp = list(app.query(ResponseBubble))[2]
        assert new_html_resp.pretty_output is False
        new_html_body = new_html_resp.query_one(f"#body-{new_html_resp.resp.id}", Static)
        assert (
            str(new_html_body.render())
            == "<!DOCTYPE html><html><body><h1>Hello</h1><p>World</p></body></html>"
        )

        # Global toggle back to pretty
        prompt.value = "format pretty"
        await pilot.press("enter")
        await pilot.pause()
        assert app.pretty_output is True
        assert "pretty" in str(status.render())
        assert req_bubble.pretty_output is True
        assert html_resp.pretty_output is True
        assert new_html_resp.pretty_output is True
        assert isinstance(new_html_body.render(), Content)


async def test_tui_live_draft_curl_toggle_and_validation_errors() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        composer = app.query_one(Composer)
        prompt = app.query_one("#prompt-input", Input)

        prompt.value = 'POST /login {"broken": '
        await pilot.press("enter")
        await pilot.pause()

        draft_header = str(app.query_one("#draft-header", Static).render())
        assert "✗" in draft_header

        # Blocked send when JSON is invalid
        await pilot.press("ctrl+enter")
        await pilot.pause()
        assert len(app.messages) == 0

        # Fix JSON -> draft becomes valid & Ctrl+P toggles curl preview
        prompt.value = 'json {"ok": true}'
        await pilot.press("enter")
        await pilot.pause()
        assert "✓ valid" in str(app.query_one("#draft-header", Static).render())
        assert "POST /login HTTP/1.1" in str(app.query_one("#draft-preview-text", Static).render())

        assert composer.preview_curl_mode is False
        await pilot.press("ctrl+p")
        await pilot.pause()
        assert composer.preview_curl_mode is True
        assert "curl -X POST" in str(app.query_one("#draft-preview-text", Static).render())


async def test_tui_prompt_step_by_step_build_autocomplete_and_send() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        assert prompt.has_focus

        prompt.value = "POST /echo"
        await pilot.press("enter")
        await pilot.pause()
        assert "POST /echo HTTP/1.1" in str(app.query_one("#draft-preview-text", Static).render())

        await pilot.press("h")
        await pilot.pause()
        p_popup = app.query_one(PromptAutocompletePopup)
        assert p_popup.is_open is True
        await pilot.press("tab")
        await pilot.pause()
        assert prompt.value == "header "

        await pilot.press("c", "t", "y", "tab")
        await pilot.pause()
        assert prompt.value == "header Content-Type: "

        await pilot.press("j", "s", "o", "n", "tab")
        await pilot.pause()
        assert prompt.value == "header Content-Type: application/json"
        await pilot.press("enter")
        await pilot.pause()
        assert "Content-Type: application/json" in str(
            app.query_one("#draft-preview-text", Static).render()
        )

        prompt.value = 'json {"name":"alice"}'
        await pilot.press("enter")
        await pilot.pause()

        prompt.value = "send"
        await pilot.press("enter")
        await pilot.pause(0.1)

        assert len(app.messages) == 2
        assert isinstance(app.messages[1], ResponseMessage)
        assert app.messages[1].status_code == 201


async def test_tui_prompt_history_clear_and_body_editor() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        composer = app.query_one(Composer)
        prompt = app.query_one("#prompt-input", Input)

        prompt.value = "PUT /items/7"
        await pilot.press("enter")
        await pilot.pause()

        await pilot.press("up")
        await pilot.pause()
        assert prompt.value == "PUT /items/7"

        prompt.value = "body"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, BodyEditorModal)
        app.screen.query_one("#body-editor-area", TextArea).load_text('{"active": true}')
        await pilot.press("ctrl+enter")
        await pilot.pause()
        assert composer.draft.body.content == '{"active": true}'

        prompt.value = "clear"
        await pilot.press("enter")
        await pilot.pause()
        assert composer.draft.url == ""
        assert composer.draft.method == "GET"


async def test_tui_file_picker_attaches_multipart_file(tmp_path: Path) -> None:
    sample = tmp_path / "notes.txt"
    sample.write_text("hello multipart", encoding="utf-8")

    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
        await pilot.press("ctrl+o")
        await pilot.pause()
        assert isinstance(app.screen, FilePickerModal)

        app.screen.query_one("#file-path-input", Input).value = str(sample)
        await pilot.press("enter")
        await pilot.pause()

        _method, _url, _hdrs, body = app.query_one(Composer).current_payload()
        assert body.mode == BodyMode.MULTIPART
        assert len(body.parts) == 1
        assert body.parts[0].filename == "notes.txt"


async def test_tui_binary_response_save_and_discard(tmp_path: Path) -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "GET /report.pdf"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_id = app.messages[1].id
        assert resp_id in app.pending_downloads

        await pilot.click(f"#save-{resp_id}")
        await pilot.pause()
        assert isinstance(app.screen, FilePickerModal)

        save_dest = tmp_path / "saved-report.pdf"
        app.screen.query_one("#file-path-input", Input).value = str(save_dest)
        await pilot.press("enter")
        await pilot.pause()

        assert save_dest.read_bytes() == b"%PDF-1.4\nhello"
        assert resp_id not in app.pending_downloads
        resp_msg = app.messages[1]
        assert isinstance(resp_msg, ResponseMessage)
        assert resp_msg.file_info is not None
        assert resp_msg.file_info.status == "saved"

        # Second download -> Discard via keybinding
        prompt.focus()
        prompt.value = "GET /report.pdf"
        await pilot.press("enter")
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
        composer = app.query_one(Composer)
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "header Authorization: Bearer secret-123"
        await pilot.press("enter")
        prompt.value = "GET /v1"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        req_bubble = list(app.query(RequestBubble))[0]
        req_bubble.focus()
        await pilot.pause()

        await pilot.press("i")
        await pilot.pause()
        assert isinstance(app.screen, InspectModal)
        raw_masked = str(app.screen.query_one("#inspect-content-text", Static).render())
        assert "secret-123" not in raw_masked
        assert "Bearer ••••••••" in raw_masked

        await pilot.press("m")
        await pilot.pause()
        raw_unmasked = str(app.screen.query_one("#inspect-content-text", Static).render())
        assert "secret-123" in raw_unmasked
        await pilot.press("escape")
        await pilot.pause()

        req_bubble.focus()
        await pilot.press("r")
        await pilot.pause()
        assert composer.draft.url == "https://api.example.com/v1"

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
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "POST /login"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        resp_id = app.messages[1].id
        await pilot.click(f"#pin-{resp_id}")
        await pilot.pause()

        assert len(app.state.cookies) == 1
        assert app.state.cookies[0].name == "sid"
        assert app.state.persistent_headers["Authorization"].value == "Bearer jwt_demo_token"

        # Open StateDrawerModal (Ctrl+S), toggle cookie with 't', save snapshot on tab '3'
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert isinstance(app.screen, StateDrawerModal)

        await pilot.press("t")
        await pilot.pause()
        assert app.state.cookies[0].enabled is False

        await pilot.press("3")
        await pilot.pause()
        await pilot.press("a")
        await pilot.pause()
        app.screen.query_one("#snap-name", Input).value = "login_snap"
        await pilot.press("enter")
        await pilot.pause()
        assert "login_snap" in storage.list_snapshots()

        await pilot.press("escape")
        await pilot.pause()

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
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "GET /login"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        await pilot.press("ctrl+f")
        await pilot.pause()
        assert isinstance(app.screen, SearchModal)
        app.screen.query_one("#search-query-input", Input).value = "jwt_demo_token"
        await pilot.pause()
        assert app.screen.query_one("#search-results", OptionList).option_count == 1
        await pilot.press("enter")
        await pilot.pause()

        export_dest = tmp_path / "session.md"
        await pilot.press("ctrl+e")
        await pilot.pause()
        assert isinstance(app.screen, ExportModal)
        app.screen.query_one("#export-path-input", Input).value = str(export_dest)
        await pilot.press("enter")
        await pilot.pause()

        assert export_dest.exists()
        text = export_dest.read_text(encoding="utf-8")
        assert "phase3-search" in text
        assert "demo_sid" not in text


async def test_tui_minimal_welcome_and_placeholder(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="minimal-welcome",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        welcome = str(app.query_one("#empty-state", Static).render())
        assert "httpchat" in welcome
        assert "help" in welcome
        assert "/help" not in welcome
        assert "|__" not in welcome
        assert "▄▄▄▄▄▄▄" in welcome
        assert "▄ ▄" in welcome
        assert app.query_one("#prompt-input", Input).placeholder == "Type a command or help..."


async def test_tui_ping_mascot_blink_lifecycle(tmp_path: Path) -> None:
    for expr, frame_count in (("idle", 1), ("blink", 1), ("sending", 6), ("error", 4)):
        for frame in range(frame_count):
            lines = build_ping_text(expr, frame=frame).plain.splitlines()
            assert len(lines) == 4, (expr, frame, lines)
            assert {len(line) for line in lines} == {11}, (expr, frame, lines)

    storage = SessionStorage(config_dir=tmp_path)
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="ping-blink",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        banner = app.query_one("#empty-state", WelcomeBanner)
        assert banner._anim_timer is not None
        assert banner._expression == "idle"
        assert "▄ ▄" in str(banner.render())

        # Weighted random chooser hits all three animated expressions when visible
        banner._rng = random.Random(0)
        seen = {banner._choose_next_expression() for _ in range(80)}
        assert seen == {"blink", "sending", "error"}

        # Check each frame synchronously so real 0.12s–0.22s animation timers cannot race CI
        banner._start_expression("blink")
        assert "▁ ▁" in str(banner.render())
        banner._advance_animation()
        assert banner._expression == "idle"
        assert "▄ ▄" in str(banner.render())

        # Sending wave steps through all frames and returns to idle
        banner._start_expression("sending")
        assert "▀▄▄" in str(banner.render())
        banner._advance_animation()
        assert "▄▀▄" in str(banner.render())
        banner._advance_animation()
        assert "▄▄▀" in str(banner.render())
        for _ in range(4):
            banner._advance_animation()
        assert banner._expression == "idle"
        assert "▄ ▄" in str(banner.render())

        # Error expression shows alert eyes, wince, and returns to idle
        banner._start_expression("error")
        assert "× ×" in str(banner.render())
        banner._advance_animation()
        assert "▁ ▁" in str(banner.render())
        banner._advance_animation()
        assert "× ×" in str(banner.render())
        for _ in range(2):
            banner._advance_animation()
        assert banner._expression == "idle"
        assert "▄ ▄" in str(banner.render())

        # Adding a message mid-expression hides the banner, stops the timer, and resets to idle
        viewport = app.query_one(ChatViewport)
        banner._start_expression("error")
        viewport.add_message(
            RequestMessage(id="req-ping-1", method="GET", url="https://api.example.com/health"),
        )
        await pilot.pause()
        assert not banner.display
        assert banner._anim_timer is None
        assert banner._expression == "idle"

        # Clearing messages restores the banner open-eyed and restarts the timer
        viewport.clear_messages()
        await pilot.pause()
        assert banner.display
        assert "▄ ▄" in str(banner.render())
        assert banner._anim_timer is not None


async def test_tui_help_and_keys_modal(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="help-keys",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "help"
        await pilot.press("enter")
        await pilot.pause()

        assert isinstance(app.screen, HelpModal)
        assert app.screen.query_one("#help-tab-commands").has_class("active")
        content = str(app.screen.query_one("#help-content", Static).render())
        assert "state" in content
        assert "keys" in content
        assert "quit (exit)" in content
        assert "/state" not in content

        await pilot.press("2")
        await pilot.pause()
        assert app.screen.query_one("#help-tab-shortcuts").has_class("active")
        shortcuts_text = str(app.screen.query_one("#help-content", Static).render())
        assert "Ctrl+Enter" in shortcuts_text

        await pilot.press("tab")
        await pilot.pause()
        assert app.screen.query_one("#help-tab-commands").has_class("active")

        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, HelpModal)

        prompt.value = "keys"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, HelpModal)
        assert app.screen.query_one("#help-tab-shortcuts").has_class("active")
        await pilot.press("escape")
        await pilot.pause()


async def test_tui_quit_and_exit_commands() -> None:
    for cmd in ("quit", "exit"):
        app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
        async with app.run_test() as pilot:
            prompt = app.query_one("#prompt-input", Input)
            prompt.value = cmd
            await pilot.press("enter")
            await pilot.pause()
            assert app.is_running is False
            assert app.return_code == 0


async def test_tui_file_path_autocomplete_chaining(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    subdir = tmp_path / "payloads"
    subdir.mkdir()
    sample = subdir / "sample.json"
    sample.write_text('{"ok": true}', encoding="utf-8")

    storage = SessionStorage(config_dir=tmp_path / "cfg")
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="file-ac",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        prompt.focus()
        prompt.value = "file pay"
        await pilot.pause()

        popup = app.query_one("#prompt-autocomplete", PromptAutocompletePopup)
        assert popup.display is True

        await pilot.press("tab")
        await pilot.pause()
        assert prompt.value == "file payloads/"
        assert popup.display is True

        await pilot.press("tab")
        await pilot.pause()
        assert prompt.value == "file payloads/sample.json"


async def test_tui_autosave_pause_and_resume(tmp_path: Path) -> None:
    storage = SessionStorage(config_dir=tmp_path)
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="autosave-test",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        status = app.query_one(StatusBar)
        assert app.autosave is True
        initial_status = str(status.render())
        assert "auto-save" in initial_status
        assert "REC" not in initial_status

        prompt = app.query_one("#prompt-input", Input)
        prompt.value = "autosave pause"
        await pilot.press("enter")
        await pilot.pause()
        assert app.autosave is False
        assert "auto-save paused" in str(status.render())

        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)
        assert len(app.messages) == 2
        assert len(storage.load_session("autosave-test").messages) == 0

        prompt.value = "autosave resume"
        await pilot.press("enter")
        await pilot.pause()
        assert app.autosave is True
        assert "auto-save paused" not in str(status.render())

        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)
        assert len(app.messages) == 4
        assert len(storage.load_session("autosave-test").messages) == 2


async def test_tui_keyboard_navigation_and_context_keybar() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        key_bar = app.query_one(KeyBar)
        vp = app.query_one("#chat-viewport")
        await pilot.pause()
        assert key_bar.mode == "prompt"

        prompt.value = "GET /long"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        bubbles = list(app.query(ResponseBubble))
        reqs = list(app.query(RequestBubble))
        assert len(bubbles) == 2 and len(reqs) == 2

        # Ctrl+Up jumps straight from prompt to the newest bubble
        assert prompt.has_focus
        await pilot.press("ctrl+up")
        await pilot.pause()
        assert app.focused is bubbles[1]
        assert key_bar.mode == "bubble"
        assert "pretty/raw" in str(key_bar.render())

        # k steps up, j steps down (clamped at last bubble)
        await pilot.press("k")
        await pilot.pause()
        assert app.focused is reqs[1]

        await pilot.press("k")
        await pilot.pause()
        assert app.focused is bubbles[0]

        await pilot.press("j")
        await pilot.pause()
        assert app.focused is reqs[1]

        await pilot.press("ctrl+down")
        await pilot.pause()
        assert app.focused is bubbles[1]

        # Ctrl+Down past last bubble returns to prompt
        await pilot.press("ctrl+down")
        await pilot.pause()
        assert prompt.has_focus
        assert key_bar.mode == "prompt"

        # Esc from an older bubble jumps straight back to prompt
        bubbles[0].focus()
        await pilot.pause()
        assert key_bar.mode == "bubble"
        await pilot.press("escape")
        await pilot.pause()
        assert prompt.has_focus
        assert key_bar.mode == "prompt"

        # Expand long bubble so viewport scrolls, then PageUp/PageDown from prompt scroll viewport
        bubbles[0].focus()
        await pilot.press("b")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert prompt.has_focus
        assert vp.max_scroll_y > 0
        end_y = vp.scroll_y
        await pilot.press("pageup")
        await pilot.pause()
        assert vp.scroll_y < end_y
        await pilot.press("pagedown")
        await pilot.pause()
        assert vp.scroll_y >= end_y or vp.scroll_y > 0


async def test_tui_modal_keyboard_only_flows(tmp_path: Path) -> None:
    nested = tmp_path / "subdir"
    nested.mkdir()
    sample = nested / "payload.txt"
    sample.write_text("hello", encoding="utf-8")

    storage = SessionStorage(config_dir=tmp_path / "cfg")
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="kbd-modals",
        transport=_mock_transport(),
        storage=storage,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        composer = app.query_one(Composer)

        # 1. BodyEditorModal: Ctrl+T cycles mode, Ctrl+S applies (terminal-safe)
        prompt.value = "body"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, BodyEditorModal)
        assert app.screen._mode == BodyMode.JSON

        await pilot.press("ctrl+t")
        await pilot.pause()
        assert app.screen._mode == BodyMode.FORM

        app.screen.query_one("#body-editor-area", TextArea).load_text("a=1&b=2")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not isinstance(app.screen, BodyEditorModal)
        assert composer.draft.body.mode == BodyMode.FORM
        assert composer.draft.body.content == "a=1&b=2"

        # 2. ExportModal: Tab/Shift+Tab cycle formats, Ctrl+T toggles mask while input focused
        await pilot.press("ctrl+e")
        await pilot.pause()
        assert isinstance(app.screen, ExportModal)
        assert app.screen._mode == "md"
        assert app.screen._mask_secrets is True

        await pilot.press("tab")
        await pilot.pause()
        assert app.screen._mode == "http"

        await pilot.press("shift+tab")
        await pilot.pause()
        assert app.screen._mode == "md"

        await pilot.press("ctrl+t")
        await pilot.pause()
        assert app.screen._mask_secrets is False
        assert app.screen.query_one("#export-path-input", Input).has_focus
        await pilot.press("escape")
        await pilot.pause()

        # 3. StateDrawerModal: kv submit returns focus to table; Esc blurs input before closing
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert isinstance(app.screen, StateDrawerModal)
        await pilot.press("2")
        await pilot.pause()
        await pilot.press("a")
        await pilot.pause()
        kv_inp = app.screen.query_one("#state-kv-input", Input)
        assert kv_inp.has_focus

        # First Esc returns to table instead of closing modal
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, StateDrawerModal)
        assert app.screen.query_one("#headers-table", DataTable).has_focus

        # Submitting a variable focuses #vars-table
        await pilot.press("a")
        await pilot.pause()
        kv_inp.value = "token=abc123"
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen.query_one("#vars-table", DataTable).has_focus

        # Submitting a header focuses #headers-table
        await pilot.press("a")
        await pilot.pause()
        kv_inp.value = "X-Custom: yes"
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen.query_one("#headers-table", DataTable).has_focus

        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, StateDrawerModal)

        # 4. FilePickerModal: Ctrl+Up / Backspace go up to parent dir; FileSelected focuses input
        modal = FilePickerModal(mode="open", start_dir=nested)
        app.push_screen(modal)
        await pilot.pause()
        assert modal._current_dir == nested.resolve()

        tree = modal.query_one("#file-tree", DirectoryTree)
        tree.focus()
        await pilot.pause()
        await pilot.press("backspace")
        await pilot.pause()
        assert modal._current_dir == tmp_path.resolve()

        modal._on_file_selected(DirectoryTree.FileSelected(tree, sample))
        await pilot.pause()
        path_inp = modal.query_one("#file-path-input", Input)
        assert path_inp.has_focus
        assert path_inp.value == str(sample)
        await pilot.press("escape")
        await pilot.pause()


async def test_tui_scroll_to_bottom_button_and_shortcuts() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test(size=(120, 38)) as pilot:
        prompt = app.query_one("#prompt-input", Input)
        vp = app.query_one(ChatViewport)
        btn = app.query_one("#scroll-to-bottom", ScrollToBottomButton)

        # 1. Hidden on initial empty screen
        await pilot.pause()
        assert btn.display is False

        # 2. Send two requests and expand the long bubble so the viewport overflows
        prompt.value = "GET /long"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)

        bubbles = list(app.query(ResponseBubble))
        assert len(bubbles) == 2

        bubbles[0].focus()
        await pilot.press("b")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()

        assert vp.max_scroll_y > 0
        vp.scroll_end(animate=False)
        await pilot.pause()
        assert btn.display is False

        # 3. Scroll up from prompt -> button appears and does not block clicks to its left
        await pilot.press("pageup")
        await pilot.pause()
        assert vp.scroll_offset.y < vp.max_scroll_y
        assert btn.display is True
        assert btn.region.right < vp.vertical_scrollbar.region.x
        left_widget, _ = app.screen.get_widget_at(5, btn.region.y)
        assert left_widget is not btn

        # 4. Clicking button while prompt is focused scrolls to bottom & keeps prompt focus
        await pilot.click("#scroll-to-bottom")
        await pilot.pause()
        assert vp.is_vertical_scroll_end is True
        assert btn.display is False
        assert prompt.has_focus is True

        # 5. Clicking button while a bubble is focused scrolls to bottom & focuses latest bubble
        bubbles[0].scroll_visible(animate=False)
        bubbles[0].focus(scroll_visible=False)
        await pilot.pause()
        assert btn.display is True
        await pilot.click("#scroll-to-bottom")
        await pilot.pause()
        assert vp.is_vertical_scroll_end is True
        assert btn.display is False
        assert app.focused is bubbles[-1]

        # 6. Pressing 'G' and 'End' while browsing bubbles jumps to latest & hides button
        bubbles[0].scroll_visible(animate=False)
        bubbles[0].focus(scroll_visible=False)
        await pilot.pause()
        assert btn.display is True
        await pilot.press("G")
        await pilot.pause()
        assert vp.is_vertical_scroll_end is True
        assert app.focused is bubbles[-1]
        assert btn.display is False

        bubbles[0].scroll_visible(animate=False)
        bubbles[0].focus(scroll_visible=False)
        await pilot.pause()
        assert btn.display is True
        await pilot.press("end")
        await pilot.pause()
        assert vp.is_vertical_scroll_end is True
        assert app.focused is bubbles[-1]
        assert btn.display is False

        # 7. 'G' and 'End' in prompt behave normally (do not steal focus)
        await pilot.press("escape")
        await pilot.pause()
        assert prompt.has_focus is True
        await pilot.press("G")
        await pilot.pause()
        assert prompt.value == "G"
        await pilot.press("end")
        await pilot.pause()
        assert prompt.has_focus is True

        # 8. Clearing messages so content fits hides the button
        vp.clear_messages()
        await pilot.pause()
        assert vp.max_scroll_y == 0
        assert btn.display is False


async def test_tui_theme_picker_preview_cancel_apply_and_persistence(tmp_path: Path) -> None:
    from textual.widgets import OptionList

    from httpchat.config import AppConfig, ConfigStore, SessionConfig, UIConfig
    from httpchat.themes import THEMES
    from httpchat.ui.modals.theme_modal import ThemeModal
    from httpchat.ui.widgets.status_bar import KeyBar, StatusBar

    storage = SessionStorage(config_dir=tmp_path / "cfg")
    config_store = ConfigStore(config_dir=tmp_path / "cfg")
    app = HttpChatApp(
        base_url="https://api.example.com",
        session_id="theme-test",
        transport=_mock_transport(),
        storage=storage,
        config_store=config_store,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        assert app.color_scheme is THEMES["default"]
        assert app.theme == "httpchat-default"

        prompt = app.query_one("#prompt-input", Input)
        feedback = app.query_one("#prompt-feedback", Static)

        # Send a request so existing bubbles get re-rendered during live preview
        prompt.value = "GET /v2"
        await pilot.press("enter")
        await pilot.press("ctrl+enter")
        await pilot.pause(0.1)
        assert len(app.query(ResponseBubble)) == 1

        # Bare `theme` opens ThemeModal with palette preview & swatches
        prompt.value = "theme"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ThemeModal)
        preview_widget = app.screen.query_one("#theme-preview-content", Static)
        preview_text = str(preview_widget.render())
        assert "Default" in preview_text
        assert THEMES["default"].accent in preview_text

        # Navigating with `down` / `j` live-previews WITHOUT persisting to config.toml
        assert app.screen.query_one("#theme-list", OptionList).highlighted == 0
        await pilot.press("down")
        await pilot.pause()
        assert app.color_scheme is THEMES["catppuccin-mocha"]
        assert app.theme == "httpchat-catppuccin-mocha"
        assert "Catppuccin Mocha" in str(preview_widget.render())
        assert not config_store.config_path.exists()

        await pilot.press("j")
        await pilot.pause()
        assert app.color_scheme is THEMES["dracula"]
        assert app.theme == "httpchat-dracula"
        assert "Dracula" in str(preview_widget.render())
        assert not config_store.config_path.exists()

        # Pressing Esc cancels and reverts live preview cleanly
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ThemeModal)
        assert app.color_scheme is THEMES["default"]
        assert app.theme == "httpchat-default"
        assert not config_store.config_path.exists()

        # Invalid direct theme shows error feedback and keeps current theme
        prompt.focus()
        prompt.value = "theme bogus"
        await pilot.press("enter")
        await pilot.pause()
        assert app.color_scheme is THEMES["default"]
        assert "Unknown theme" in str(feedback.render())

        # Re-open ThemeModal, move to dracula, and press Enter to apply & persist
        prompt.value = "theme"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ThemeModal)
        await pilot.press("down", "down", "enter")
        await pilot.pause()
        assert not isinstance(app.screen, ThemeModal)
        assert app.color_scheme is THEMES["dracula"]
        assert app.theme == "httpchat-dracula"
        assert app.config_store.load().ui.theme == "dracula"
        assert str(app.query_one(StatusBar).styles.color.hex).lower() == THEMES["dracula"].text
        assert str(app.query_one(KeyBar).styles.color.hex).lower() == THEMES["dracula"].muted

        # Direct `theme nord` command still works and persists
        prompt.focus()
        prompt.value = "theme nord"
        await pilot.press("enter")
        await pilot.pause()
        assert app.color_scheme is THEMES["nord"]
        assert app.config_store.load().ui.theme == "nord"

        # Ensure other modals open cleanly under a non-default theme
        for trigger in ("help", "state", "inspect"):
            if trigger == "help":
                prompt.focus()
                prompt.value = "help"
                await pilot.press("enter")
            elif trigger == "state":
                await pilot.press("ctrl+s")
            else:
                app.query_one(ResponseBubble).focus()
                await pilot.press("i")
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()

    # Reopening against the same config_dir restores persisted theme and config defaults
    config_store.save(
        AppConfig(
            ui=UIConfig(theme="tokyo-night", pretty_output=False),
            session=SessionConfig(autosave=False),
        )
    )
    reopened = HttpChatApp(
        base_url="https://api.example.com",
        session_id="theme-reopen",
        transport=_mock_transport(),
        storage=storage,
    )
    async with reopened.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        assert reopened.color_scheme is THEMES["tokyo-night"]
        assert reopened.theme == "httpchat-tokyo-night"
        assert reopened.pretty_output is False
        assert reopened.autosave is False
        assert reopened.query_one("#empty-state", WelcomeBanner).display is True
