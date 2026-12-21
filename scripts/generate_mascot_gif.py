"""Generate the animated Ping mascot GIF for README.md."""

from __future__ import annotations

import math
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from rich.text import Text

from httpchat.themes import DEFAULT_SCHEME
from httpchat.ui.widgets.mascot import MascotExpression, build_ping_text

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "assets" / "ping.gif"

WIDTH = 160
HEIGHT = 120
CORNER_RADIUS = 14.0
BORDER_WIDTH = 2.0

CELL_W = 10
CELL_H = 20
ORIGIN_X = 25
ORIGIN_Y = 15

# (expression, frame_index, delay_centiseconds)
SEQUENCE: tuple[tuple[MascotExpression, int, int], ...] = (
    ("idle", 0, 140),
    ("blink", 0, 16),
    ("idle", 0, 90),
    ("sending", 0, 16),
    ("sending", 1, 16),
    ("sending", 2, 16),
    ("sending", 3, 16),
    ("sending", 4, 16),
    ("sending", 5, 16),
    ("idle", 0, 120),
    ("blink", 0, 16),
    ("idle", 0, 80),
    ("error", 0, 22),
    ("error", 1, 12),
    ("error", 2, 42),
    ("error", 3, 14),
)

RGBA = tuple[int, int, int, int]


def _hex_to_rgba(value: str, alpha: int = 255) -> RGBA:
    raw = value.lstrip("#")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16), alpha)


def _extract_rgb(style: object, fallback: str) -> RGBA:
    tokens = str(style).split()
    for token in reversed(tokens):
        if len(token) == 7 and token.startswith("#"):
            return _hex_to_rgba(token)
    return _hex_to_rgba(fallback)


def _text_to_grid(text: Text) -> list[list[tuple[str, RGBA]]]:
    """Convert a Rich Text mascot sprite into rows of (char, rgba)."""
    plain = text.plain
    colors: list[RGBA] = [_hex_to_rgba(DEFAULT_SCHEME.accent)] * len(plain)
    for span in text.spans:
        rgba = _extract_rgb(span.style, DEFAULT_SCHEME.accent)
        for idx in range(span.start, min(span.end, len(plain))):
            colors[idx] = rgba

    rows: list[list[tuple[str, RGBA]]] = []
    current_row: list[tuple[str, RGBA]] = []
    for ch, rgba in zip(plain, colors, strict=True):
        if ch == "\n":
            rows.append(current_row)
            current_row = []
        else:
            current_row.append((ch, rgba))
    if current_row:
        rows.append(current_row)
    return rows


def _new_canvas() -> bytearray:
    """Create a 160x120 RGBA canvas with a crisp rounded dark badge."""
    bg = _hex_to_rgba(DEFAULT_SCHEME.background)
    border = _hex_to_rgba(DEFAULT_SCHEME.border)
    buf = bytearray(WIDTH * HEIGHT * 4)

    half_w = WIDTH / 2.0
    half_h = HEIGHT / 2.0
    inner_x = half_w - CORNER_RADIUS
    inner_y = half_h - CORNER_RADIUS

    for py in range(HEIGHT):
        dy = abs((py + 0.5) - half_h) - inner_y
        row_offset = py * WIDTH * 4
        for px in range(WIDTH):
            dx = abs((px + 0.5) - half_w) - inner_x
            outside = math.hypot(max(dx, 0.0), max(dy, 0.0))
            inside = min(max(dx, dy), 0.0)
            dist = outside + inside - CORNER_RADIUS
            if dist <= 0.0:
                color = border if dist > -BORDER_WIDTH else bg
                idx = row_offset + px * 4
                buf[idx : idx + 4] = bytes(color)
    return buf


def _fill_rect(buf: bytearray, x: int, y: int, w: int, h: int, color: RGBA) -> None:
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(WIDTH, x + w)
    y1 = min(HEIGHT, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    pixel_row = bytes(color) * (x1 - x0)
    for py in range(y0, y1):
        start = (py * WIDTH + x0) * 4
        buf[start : start + len(pixel_row)] = pixel_row


def _draw_char(buf: bytearray, char: str, cx: int, cy: int, color: RGBA) -> None:
    if char == " ":
        return
    if char == "█":
        _fill_rect(buf, cx, cy, CELL_W, CELL_H, color)
    elif char == "▀":
        _fill_rect(buf, cx, cy, CELL_W, 10, color)
    elif char == "▄":
        _fill_rect(buf, cx, cy + 10, CELL_W, 10, color)
    elif char == "▁":
        _fill_rect(buf, cx, cy + 16, CELL_W, 4, color)
    elif char == "×":
        for i in range(7):
            _fill_rect(buf, cx + 1 + i, cy + 10 + i, 2, 2, color)
            _fill_rect(buf, cx + 7 - i, cy + 10 + i, 2, 2, color)
    else:
        raise ValueError(f"Unsupported mascot glyph: {char!r}")


def _render_frame(expression: MascotExpression, frame: int) -> bytearray:
    buf = _new_canvas()
    text = build_ping_text(expression, frame=frame, scheme=DEFAULT_SCHEME)
    grid = _text_to_grid(text)
    for row_idx, row in enumerate(grid):
        cy = ORIGIN_Y + row_idx * CELL_H
        for col_idx, (char, color) in enumerate(row):
            cx = ORIGIN_X + col_idx * CELL_W
            _draw_char(buf, char, cx, cy, color)
    return buf


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _encode_png(buf: bytearray) -> bytes:
    """Encode an RGBA buffer as a PNG using only the Python standard library."""
    stride = WIDTH * 4
    raw = bytearray()
    for y in range(HEIGHT):
        raw.append(0)  # Filter type 0 (None)
        start = y * stride
        raw.extend(buf[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def generate_mascot_gif(output_path: Path = OUTPUT_PATH) -> Path:
    """Render all Ping animation frames and assemble them into an optimized GIF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cmd = ["magick", "-dispose", "Background", "-loop", "0"]
        for idx, (expression, frame_idx, delay_cs) in enumerate(SEQUENCE):
            frame_path = tmp / f"frame_{idx:02d}.png"
            frame_path.write_bytes(_encode_png(_render_frame(expression, frame_idx)))
            cmd.extend(["-delay", str(delay_cs), str(frame_path)])
        cmd.extend(["-layers", "Optimize", str(output_path)])
        subprocess.run(cmd, check=True)
    return output_path


def main() -> None:
    path = generate_mascot_gif()
    size_kb = path.stat().st_size / 1024
    print(f"Generated {path} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
