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
            prompt = app.query_one("#prompt-input", Input)

            # 1. POST /login via command prompt -> pin detected cookie + Bearer token
            prompt.value = 'POST /login {"user": "alice"}'
            await pilot.press("enter")
            await pilot.pause(0.1)
            prompt.value = "/send"
            await pilot.press("enter")
            await pilot.pause(0.25)

            login_resp_id = app.messages[1].id
            await pilot.click(f"#pin-{login_resp_id}")
            await pilot.pause(0.1)

            # 2. GET /large -> collapsed response bubble
            prompt.value = "GET /large"
            await pilot.press("enter")
            await pilot.pause(0.1)
            prompt.value = "/send"
            await pilot.press("enter")
            await pilot.pause(0.25)

            # 3. GET /report.pdf -> binary response file card
            prompt.value = "GET /report.pdf"
            await pilot.press("enter")
            await pilot.pause(0.1)
            prompt.value = "/send"
            await pilot.press("enter")
            await pilot.pause(0.25)

            # Stage an incremental draft in Prompt Mode for chat_main.svg
            prompt.value = "GET /profile"
            await pilot.press("enter")
            await pilot.pause(0.1)
            prompt.value = "/header Accept: application/json"
            await pilot.press("enter")
            await pilot.pause(0.15)

            app.save_screenshot(str(SCREENSHOT_DIR / "chat_main.svg"))

            # 4. Toggle to Form Mode (Ctrl+G) + Live Raw HTTP Preview (Ctrl+P)
            await pilot.press("ctrl+g")
            await pilot.pause(0.15)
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
            await pilot.press("ctrl+g")
            await pilot.press("ctrl+s")
            await pilot.pause(0.25)
            app.save_screenshot(str(SCREENSHOT_DIR / "state_drawer.svg"))
            await pilot.press("escape")


def main() -> None:
    asyncio.run(generate_all())


if __name__ == "__main__":
    main()
