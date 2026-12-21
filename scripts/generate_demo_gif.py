"""Generate the interactive httpchat --demo walkthrough GIF for README.md."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import tempfile
from pathlib import Path

from textual.widgets import Input

from httpchat.demo import DemoServer
from httpchat.session.storage import SessionStorage
from httpchat.ui.app import HttpChatApp

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "assets" / "demo.gif"
_TEXT_TAG_RE = re.compile(r'(<text [^>]*x=")([0-9.]+)("[^>]*>)(.*?)</text>', re.S)


def normalize_svg_for_magick(svg: str) -> str:
    """Adjust Rich/Textual SVG fonts and spacing for crisp librsvg/ImageMagick rasterization."""
    svg = svg.replace("<svg ", '<svg xml:space="preserve" ', 1)
    svg = svg.replace(
        "font-family: Fira Code, monospace;",
        'font-family: "Hack", "Noto Sans Mono", monospace;',
    )
    svg = svg.replace("font-size: 20px;", "font-size: 20.26px;")
    svg = svg.replace("font-variant-east-asian: full-width;", "")

    def _shift_text(match: re.Match[str]) -> str:
        tag_open, x_str, rest, content = match.groups()
        lead = 0
        while content.startswith("&#160;"):
            lead += 1
            content = content[6:]
        while content.endswith("&#160;"):
            content = content[:-6]
        if not content.strip():
            return ""
        new_x = float(x_str) + lead * 12.2
        return f"{tag_open}{new_x:.1f}{rest}{content}</text>"

    return _TEXT_TAG_RE.sub(_shift_text, svg)


async def _record_frames() -> list[tuple[str, int]]:
    """Run headless HttpChatApp against DemoServer and capture (svg, delay_cs) frames."""
    frames: list[tuple[str, int]] = []

    def capture(app: HttpChatApp, delay_cs: int) -> None:
        frames.append((app.export_screenshot(title="httpchat --demo"), delay_cs))

    with tempfile.TemporaryDirectory() as tmpdir, DemoServer(port=0) as server:
        prev_config_dir = os.environ.get("HTTPCHAT_CONFIG_DIR")
        os.environ["HTTPCHAT_CONFIG_DIR"] = tmpdir
        try:
            storage = SessionStorage(config_dir=Path(tmpdir))
            app = HttpChatApp(
                base_url=server.base_url,
                session_id="demo",
                storage=storage,
            )

            async with app.run_test(size=(120, 34)) as pilot:
                prompt = app.query_one("#prompt-input", Input)
                prompt.focus()
                await pilot.pause(0.15)

                # 1. Welcome screen with Ping
                capture(app, 120)

                # 2. Type POST /login {"user": "alice"} incrementally
                for partial in (
                    "POST ",
                    "POST /login ",
                    'POST /login {"user":',
                    'POST /login {"user": "alice"}',
                ):
                    prompt.value = partial
                    prompt.cursor_position = len(partial)
                    await pilot.pause(0.05)
                    capture(app, 18)

                # 3. Stage request — live Raw HTTP/1.1 draft updates
                await pilot.press("enter")
                await pilot.pause(0.1)
                capture(app, 80)

                # 4. Type send and execute POST /login
                for partial in ("se", "send"):
                    prompt.value = partial
                    prompt.cursor_position = len(partial)
                    await pilot.pause(0.05)
                    capture(app, 16)
                await pilot.press("enter")
                await pilot.pause(0.25)
                capture(app, 120)

                # 5. Focus response bubble and pin detected cookie + Bearer token
                await pilot.press("ctrl+up")
                await pilot.pause(0.08)
                capture(app, 45)
                await pilot.press("p")
                await pilot.pause(0.12)
                capture(app, 120)

                # 6. Return to prompt and stage GET /profile
                await pilot.press("escape")
                await pilot.pause(0.06)
                capture(app, 25)
                for partial in ("GET ", "GET /pro", "GET /profile"):
                    prompt.value = partial
                    prompt.cursor_position = len(partial)
                    await pilot.pause(0.05)
                    capture(app, 18)
                await pilot.press("enter")
                await pilot.pause(0.12)
                capture(app, 80)

                # 7. Toggle live draft to masked curl preview (Ctrl+P)
                await pilot.press("ctrl+p")
                await pilot.pause(0.12)
                capture(app, 110)
                await pilot.press("ctrl+p")
                await pilot.pause(0.08)
                capture(app, 35)

                # 8. Send authenticated GET /profile via Ctrl+Enter
                await pilot.press("ctrl+enter")
                await pilot.pause(0.25)
                capture(app, 120)

                # 9. Open Theme Picker and cycle live previews to Tokyo Night
                prompt.focus()
                prompt.value = "theme"
                prompt.cursor_position = len(prompt.value)
                await pilot.pause(0.05)
                capture(app, 20)
                await pilot.press("enter")
                await pilot.pause(0.15)
                capture(app, 65)

                for delay_cs in (50, 50, 40, 40, 110):
                    await pilot.press("down")
                    await pilot.pause(0.12)
                    capture(app, delay_cs)

                # Apply Tokyo Night for the final hold frame
                await pilot.press("enter")
                await pilot.pause(0.15)
                capture(app, 160)
        finally:
            if prev_config_dir is None:
                os.environ.pop("HTTPCHAT_CONFIG_DIR", None)
            else:
                os.environ["HTTPCHAT_CONFIG_DIR"] = prev_config_dir

    return frames


def generate_demo_gif(output_path: Path = OUTPUT_PATH) -> Path:
    """Record the demo walkthrough and assemble an optimized animated GIF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    frames = asyncio.run(_record_frames())

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cmd = ["magick", "-dispose", "Background", "-loop", "0"]
        for idx, (svg, delay_cs) in enumerate(frames):
            svg_path = tmp / f"frame_{idx:02d}.svg"
            png_path = tmp / f"frame_{idx:02d}.png"
            svg_path.write_text(normalize_svg_for_magick(svg), encoding="utf-8")
            subprocess.run(
                [
                    "magick",
                    "-background",
                    "#121212",
                    str(svg_path),
                    "-resize",
                    "920x",
                    str(png_path),
                ],
                check=True,
            )
            cmd.extend(["-delay", str(delay_cs), str(png_path)])
        cmd.extend(["-dither", "None", "-colors", "256", "-layers", "Optimize", str(output_path)])
        subprocess.run(cmd, check=True)

    return output_path


def main() -> None:
    path = generate_demo_gif()
    size_kb = path.stat().st_size / 1024
    print(f"Generated {path} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
