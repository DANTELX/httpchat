"""Generate reproducible Textual SVG screenshots for README.md."""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

from textual.widgets import Input

from httpchat.demo import DemoServer
from httpchat.session.storage import SessionStorage
from httpchat.ui.app import HttpChatApp

SCREENSHOT_DIR = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


async def generate_all() -> None:
    """Run headless HttpChatApp against DemoServer and capture SVG screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir, DemoServer(port=0) as server:
        prev_config_dir = os.environ.get("HTTPCHAT_CONFIG_DIR")
        os.environ["HTTPCHAT_CONFIG_DIR"] = tmpdir
        try:
            storage = SessionStorage(config_dir=Path(tmpdir))
            app = HttpChatApp(
                base_url=server.base_url,
                session_id="auth-debug",
                storage=storage,
            )

            async with app.run_test(size=(120, 38)) as pilot:
                # 0. Minimalist welcome screen + hairline header + draft strip + prompt
                await pilot.pause(0.15)
                app.save_screenshot(str(SCREENSHOT_DIR / "welcome.svg"))

                prompt = app.query_one("#prompt-input", Input)

                # 1. POST /login -> pin detected cookie + Bearer token
                prompt.focus()
                prompt.value = 'POST /login {"user": "alice"}'
                await pilot.press("enter")
                await pilot.pause(0.1)
                prompt.value = "send"
                await pilot.press("enter")
                await pilot.pause(0.25)

                login_resp_id = app.messages[1].id
                await pilot.click(f"#pin-{login_resp_id}")
                await pilot.pause(0.1)

                # 2. GET /large -> collapsed response bubble
                prompt.focus()
                prompt.value = "GET /large"
                await pilot.press("enter")
                await pilot.pause(0.1)
                prompt.value = "send"
                await pilot.press("enter")
                await pilot.pause(0.25)

                # 3. GET /report.pdf -> binary response card
                prompt.focus()
                prompt.value = "GET /report.pdf"
                await pilot.press("enter")
                await pilot.pause(0.1)
                prompt.value = "send"
                await pilot.press("enter")
                await pilot.pause(0.25)

                # Stage an incremental draft in Prompt Mode for chat_main.svg
                prompt.focus()
                prompt.value = "GET /profile"
                await pilot.press("enter")
                await pilot.pause(0.1)
                prompt.value = "header Accept: application/json"
                await pilot.press("enter")
                await pilot.pause(0.15)
                app.save_screenshot(str(SCREENSHOT_DIR / "chat_main.svg"))

                # 4. Toggle curl draft preview (Ctrl+P) + show fuzzy header autocomplete
                await pilot.press("ctrl+p")
                await pilot.pause(0.1)
                await pilot.press("h", "e", "a", "d", "e", "r", " ", "c", "t", "y")
                await pilot.pause(0.15)
                app.save_screenshot(str(SCREENSHOT_DIR / "raw_preview.svg"))

                # Clear partial prompt and open minimalist State & Cookie Drawer (Ctrl+S)
                await pilot.press("escape")
                prompt.value = ""
                await pilot.press("ctrl+p")
                await pilot.press("ctrl+s")
                await pilot.pause(0.2)
                app.save_screenshot(str(SCREENSHOT_DIR / "state_drawer.svg"))
                await pilot.press("escape")
                await pilot.pause(0.1)

                # 5. Open Help & Commands Modal (help)
                prompt.focus()
                prompt.value = "help"
                await pilot.press("enter")
                await pilot.pause(0.2)
                app.save_screenshot(str(SCREENSHOT_DIR / "help_modal.svg"))
                await pilot.press("escape")
                await pilot.pause(0.1)

                # 6. Open Theme Picker Modal (theme) and live-preview Tokyo Night
                prompt.focus()
                prompt.value = "theme"
                await pilot.press("enter")
                await pilot.pause(0.15)
                for _ in range(5):
                    await pilot.press("down")
                await pilot.pause(0.15)
                app.save_screenshot(str(SCREENSHOT_DIR / "theme_picker.svg"))
                await pilot.press("escape")
        finally:
            if prev_config_dir is None:
                os.environ.pop("HTTPCHAT_CONFIG_DIR", None)
            else:
                os.environ["HTTPCHAT_CONFIG_DIR"] = prev_config_dir


def main() -> None:
    asyncio.run(generate_all())


if __name__ == "__main__":
    main()
