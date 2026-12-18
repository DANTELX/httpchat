"""Generate reproducible Textual SVG screenshots for README.md."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from textual.widgets import Input, Select, TextArea

from httpchat.demo import DemoServer
from httpchat.models import BodyMode
from httpchat.session.storage import SessionStorage
from httpchat.ui.app import HttpChatApp

SCREENSHOT_DIR = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


async def generate_all() -> None:
    """Run headless HttpChatApp against DemoServer and capture SVG screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir, DemoServer(port=0) as server:
        storage = SessionStorage(config_dir=Path(tmpdir))
        app = HttpChatApp(
            base_url=server.base_url,
            session_id="auth-debug",
            storage=storage,
        )

        async with app.run_test(size=(120, 38)) as pilot:
            # 1. POST /login -> pin detected cookie + Bearer token
            app.query_one("#method-select", Select).value = "POST"
            app.query_one("#url-input", Input).value = "/login"
            app.query_one("#body-mode-select", Select).value = BodyMode.JSON.value
            app.query_one("#body-area", TextArea).load_text('{"user": "alice"}')
            await pilot.press("ctrl+enter")
            await pilot.pause(0.25)

            login_resp_id = app.messages[1].id
            await pilot.click(f"#pin-{login_resp_id}")
            await pilot.pause(0.1)

            # 2. GET /large -> collapsed response bubble
            app.query_one("#method-select", Select).value = "GET"
            app.query_one("#url-input", Input).value = "/large"
            app.query_one("#body-mode-select", Select).value = BodyMode.NONE.value
            await pilot.press("ctrl+enter")
            await pilot.pause(0.25)

            # 3. GET /report.pdf -> binary response file card
            app.query_one("#url-input", Input).value = "/report.pdf"
            await pilot.press("ctrl+enter")
            await pilot.pause(0.25)

            app.save_screenshot(str(SCREENSHOT_DIR / "chat_main.svg"))

            # 4. Toggle Live Raw HTTP Preview (Ctrl+P) with a composed POST request
            app.query_one("#method-select", Select).value = "POST"
            app.query_one("#url-input", Input).value = "/upload"
            app.query_one("#body-mode-select", Select).value = BodyMode.JSON.value
            app.query_one("#body-area", TextArea).load_text(
                '{\n  "title": "Q4 Report",\n  "public": false\n}'
            )
            await pilot.press("ctrl+p")
            await pilot.pause(0.2)
            app.save_screenshot(str(SCREENSHOT_DIR / "raw_preview.svg"))

            # 5. Open Session State & Cookie Drawer (Ctrl+S)
            await pilot.press("ctrl+p")
            await pilot.press("ctrl+s")
            await pilot.pause(0.25)
            app.save_screenshot(str(SCREENSHOT_DIR / "state_drawer.svg"))
            await pilot.press("escape")


def main() -> None:
    asyncio.run(generate_all())


if __name__ == "__main__":
    main()
