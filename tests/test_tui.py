"""Headless Textual Pilot tests for MVP httpchat TUI."""

import httpx
from textual.widgets import Input, Select, Static, TextArea

from httpchat.models import BodyMode, RequestMessage, ResponseMessage
from httpchat.ui.app import HttpChatApp
from httpchat.ui.widgets.bubble import RequestBubble, ResponseBubble
from httpchat.ui.widgets.composer import Composer


def _mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/long":
            lines = {f"key_{i}": f"value_{i}" for i in range(40)}
            return httpx.Response(200, json=lines)
        if request.url.path == "/echo":
            return httpx.Response(201, json={"received": request.content.decode("utf-8")})
        return httpx.Response(200, json={"hello": "world"})

    return httpx.MockTransport(handler)


async def test_tui_send_request_and_render_bubbles() -> None:
    app = HttpChatApp(base_url="https://api.example.com", transport=_mock_transport())
    async with app.run_test() as pilot:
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
