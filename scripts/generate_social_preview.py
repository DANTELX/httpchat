"""Generate the 1280x640 GitHub repository social preview PNG."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from httpchat.themes import DEFAULT_SCHEME

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "assets" / "social_preview.png"


def _build_ping_badge_svg(x: int, y: int) -> str:
    """Render the crisp vector Ping mascot inside a 104x78 rounded dark badge."""
    s = DEFAULT_SCHEME
    # Visible ink spans x=7..70 (63px), y=7..56 (49px) at 7x14 cell size
    ox = x + 13.5
    oy = y + 7.5
    cw, ch = 7, 14

    def rect(col: float, row: float, w_cells: float, h_frac: float, fill: str) -> str:
        rx = ox + col * cw
        ry = oy + row * ch
        return (
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{w_cells * cw:.1f}" '
            f'height="{h_frac * ch:.1f}" fill="{fill}"/>'
        )

    parts = [
        f'<rect x="{x}" y="{y}" width="104" height="78" rx="12" '
        f'fill="{s.surface}" stroke="{s.border}" stroke-width="1.5"/>',
        # Row 0: "  ▄▄▄▄▄▄▄  "
        rect(2, 0.5, 7, 0.5, s.accent),
        # Row 1: " ██ ▄ ▄ ██ "
        rect(1, 1.0, 2, 1.0, s.accent),
        rect(4, 1.5, 1, 0.5, s.highlight),
        rect(6, 1.5, 1, 0.5, s.highlight),
        rect(8, 1.0, 2, 1.0, s.accent),
        # Row 2: " ██▄▄▄▄▄██ "
        rect(1, 2.0, 2, 1.0, s.accent),
        rect(3, 2.5, 5, 0.5, s.accent),
        rect(8, 2.0, 2, 1.0, s.accent),
        # Row 3: "   ▀█      "
        rect(3, 3.0, 1, 0.5, s.accent),
        rect(4, 3.0, 1, 1.0, s.accent),
    ]
    return "\n  ".join(parts)


def _tspan(text: str, fill: str, *, bold: bool = False, size: float | None = None) -> str:
    attrs = [f'fill="{fill}"']
    if bold:
        attrs.append('font-weight="700"')
    if size is not None:
        attrs.append(f'font-size="{size}"')
    return f"<tspan {' '.join(attrs)}>{text}</tspan>"


def build_social_preview_svg() -> str:
    """Build the 1280x640 social preview SVG using DEFAULT_SCHEME colors."""
    s = DEFAULT_SCHEME
    ping_svg = _build_ping_badge_svg(76, 108)
    hairline = "#2b333b"
    sans = "Adwaita Sans, Noto Sans, sans-serif"
    mono = "Hack, monospace"

    wordmark = _tspan("http", s.highlight) + _tspan("chat", s.accent)
    status_line = "".join(
        (
            _tspan("httpchat", s.accent, bold=True),
            _tspan("  demo", s.text, bold=True),
            _tspan("  ·  cookies:1  hdrs:1  ·  ", s.muted),
            _tspan("auto-save", s.success),
        )
    )
    resp_header = "".join(
        (
            _tspan("200 OK", s.success, bold=True),
            _tspan("  ·  12ms  ·  json", s.muted, size=12.5),
        )
    )
    resp_json = "".join(
        (
            _tspan("{", s.muted),
            _tspan('"token"', s.accent_soft),
            _tspan(": ", s.muted),
            _tspan('"eyJhbG..."', s.form_key),
            _tspan(", ", s.muted),
            _tspan('"ok"', s.accent_soft),
            _tspan(": ", s.muted),
            _tspan("true", s.warning),
            _tspan("}", s.muted),
        )
    )
    prompt_line = _tspan("&gt; ", s.accent, bold=True) + _tspan("send", s.highlight)
    keybar_line = "".join(
        (
            _tspan("Ctrl+Enter", s.highlight, bold=True),
            _tspan(" send   ", s.muted),
            _tspan("Ctrl+P", s.highlight, bold=True),
            _tspan(" curl   ", s.muted),
            _tspan("Ctrl+S", s.highlight, bold=True),
            _tspan(" state", s.muted),
        )
    )

    return "\n".join(
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="640"',
            '     viewBox="0 0 1280 640">',
            "  <defs>",
            '    <radialGradient id="glow" cx="72%" cy="46%" r="55%">',
            f'      <stop offset="0%" stop-color="{s.accent}" stop-opacity="0.14"/>',
            f'      <stop offset="55%" stop-color="{s.accent}" stop-opacity="0.04"/>',
            f'      <stop offset="100%" stop-color="{s.background}" stop-opacity="0"/>',
            "    </radialGradient>",
            '    <radialGradient id="glow-left" cx="16%" cy="22%" r="36%">',
            f'      <stop offset="0%" stop-color="{s.accent_soft}" stop-opacity="0.09"/>',
            f'      <stop offset="100%" stop-color="{s.background}" stop-opacity="0"/>',
            "    </radialGradient>",
            '    <clipPath id="win-clip">',
            '      <rect x="620" y="78" width="584" height="484" rx="14"/>',
            "    </clipPath>",
            "  </defs>",
            f'  <rect width="1280" height="640" fill="{s.background}"/>',
            '  <rect width="1280" height="640" fill="url(#glow)"/>',
            '  <rect width="1280" height="640" fill="url(#glow-left)"/>',
            f'  <rect x="24" y="24" width="1232" height="592" rx="20" fill="none"'
            f' stroke="{hairline}" stroke-width="1.5"/>',
            f"  {ping_svg}",
            f'  <text x="76" y="278" font-family="{mono}" font-size="66"'
            f' font-weight="700">{wordmark}</text>',
            f'  <text x="76" y="330" font-family="{sans}" font-size="25"'
            f' font-weight="600" fill="{s.text}">Conversational CLI HTTP Client</text>',
            f'  <text x="76" y="384" font-family="{sans}" font-size="18.5"'
            f' fill="{s.muted}">The speed of curl. The memory of chat.</text>',
            f'  <text x="76" y="414" font-family="{sans}" font-size="18.5"'
            f' fill="{s.muted}">Live Raw HTTP wire preview in your terminal.</text>',
            f'  <g font-family="{sans}" font-size="14" font-weight="600" fill="{s.text}">',
            f'    <rect x="76" y="492" width="160" height="36" rx="18"'
            f' fill="{s.surface}" stroke="{s.border}" stroke-width="1"/>',
            f'    <circle cx="98" cy="510" r="4.5" fill="{s.accent}"/>',
            '    <text x="112" y="515">Terminal-Native</text>',
            f'    <rect x="248" y="492" width="162" height="36" rx="18"'
            f' fill="{s.surface}" stroke="{s.border}" stroke-width="1"/>',
            f'    <circle cx="270" cy="510" r="4.5" fill="{s.success}"/>',
            '    <text x="284" y="515">Auth Carry-Over</text>',
            f'    <rect x="422" y="492" width="124" height="36" rx="18"'
            f' fill="{s.surface}" stroke="{s.border}" stroke-width="1"/>',
            f'    <circle cx="444" cy="510" r="4.5" fill="{s.accent_soft}"/>',
            '    <text x="458" y="515">6 Themes</text>',
            "  </g>",
            "  <g>",
            f'    <rect x="620" y="78" width="584" height="484" rx="14"'
            f' fill="#16181d" stroke="{s.border}" stroke-width="1.5"/>',
            '    <g clip-path="url(#win-clip)">',
            '      <rect x="620" y="78" width="584" height="38" fill="#1e2128"/>',
            '      <circle cx="644" cy="97" r="6" fill="#ff5f57"/>',
            '      <circle cx="664" cy="97" r="6" fill="#febc2e"/>',
            '      <circle cx="684" cy="97" r="6" fill="#28c840"/>',
            f'      <text x="912" y="102" text-anchor="middle" font-family="{mono}"'
            f' font-size="13" fill="{s.muted}">httpchat --demo</text>',
            f'      <text x="646" y="142" xml:space="preserve" font-family="{mono}"'
            f' font-size="13">{status_line}</text>',
            f'      <line x1="620" y1="158" x2="1204" y2="158"'
            f' stroke="{hairline}" stroke-width="1"/>',
            f'      <text x="1162" y="198" text-anchor="end" font-family="{mono}"'
            f' font-size="14" font-weight="700" fill="{s.accent}">POST /login</text>',
            f'      <text x="1162" y="220" text-anchor="end" font-family="{mono}"'
            f' font-size="13" fill="{s.text}">{{"user": "alice"}}</text>',
            f'      <rect x="1176" y="180" width="4" height="48" rx="2" fill="{s.accent}"/>',
            f'      <rect x="646" y="252" width="4" height="90" rx="2" fill="{s.success}"/>',
            f'      <text x="664" y="271" xml:space="preserve" font-family="{mono}"'
            f' font-size="14">{resp_header}</text>',
            f'      <text x="664" y="297" xml:space="preserve" font-family="{mono}"'
            f' font-size="13">{resp_json}</text>',
            f'      <rect x="664" y="312" width="182" height="24" rx="5" fill="{s.panel}"/>',
            f'      <text x="755" y="328.5" text-anchor="middle" font-family="{mono}"'
            f' font-size="11.5" font-weight="700" fill="{s.accent}">'
            "[p] pin token &amp; cookie</text>",
            f'      <text x="1162" y="388" text-anchor="end" font-family="{mono}"'
            f' font-size="14" font-weight="700" fill="{s.accent}">GET /profile</text>',
            f'      <text x="1162" y="410" text-anchor="end" font-family="{mono}"'
            f' font-size="12.5" fill="{s.muted}">Authorization: Bearer ••••••••</text>',
            f'      <rect x="1176" y="370" width="4" height="48" rx="2" fill="{s.accent}"/>',
            f'      <line x1="620" y1="474" x2="1204" y2="474"'
            f' stroke="{hairline}" stroke-width="1"/>',
            f'      <rect x="620" y="475" width="584" height="46" fill="{s.surface}"/>',
            f'      <text x="646" y="503" xml:space="preserve" font-family="{mono}"'
            f' font-size="15">{prompt_line}</text>',
            f'      <rect x="706" y="489" width="9" height="19" fill="{s.accent}"/>',
            f'      <rect x="620" y="521" width="584" height="41" fill="{s.panel}"/>',
            f'      <text x="646" y="546" xml:space="preserve" font-family="{mono}"'
            f' font-size="12.5">{keybar_line}</text>',
            "    </g>",
            "  </g>",
            "</svg>",
        )
    )


def generate_social_preview(output_path: Path = OUTPUT_PATH) -> Path:
    """Render the social preview SVG to an exact 1280x640 PNG via ImageMagick."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        svg_path = Path(tmpdir) / "social_preview.svg"
        svg_path.write_text(build_social_preview_svg(), encoding="utf-8")
        subprocess.run(
            [
                "magick",
                "-background",
                DEFAULT_SCHEME.background,
                str(svg_path),
                "-resize",
                "1280x640!",
                str(output_path),
            ],
            check=True,
        )
    return output_path


def main() -> None:
    path = generate_social_preview()
    size_kb = path.stat().st_size / 1024
    print(f"Generated {path} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
