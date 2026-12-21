"""Unit tests for centralized colorschemes, contrast audits, and CSS variable usage."""

from __future__ import annotations

import re
from pathlib import Path

from pygments.styles import get_style_by_name

from httpchat.themes import (
    DEFAULT_SCHEME,
    DEFAULT_THEME_NAME,
    THEME_NAMES,
    THEMES,
    active_scheme,
    get_scheme,
    list_schemes,
    normalize_theme_name,
    resolve_scheme,
    resolve_theme_name,
)

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_COLOR_FIELDS = (
    "background",
    "surface",
    "panel",
    "primary",
    "border",
    "modal_border",
    "selection_bg",
    "text",
    "highlight",
    "muted",
    "accent",
    "accent_soft",
    "success",
    "warning",
    "error",
    "form_key",
    "form_value",
)


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def _linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4

    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def _contrast_ratio(c1: str, c2: str) -> float:
    l1, l2 = _rel_luminance(c1), _rel_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_registered_themes_and_aliases() -> None:
    expected = {
        "default",
        "catppuccin-mocha",
        "dracula",
        "gruvbox-dark",
        "nord",
        "tokyo-night",
    }
    assert set(THEME_NAMES) == expected
    assert DEFAULT_THEME_NAME == "default"
    assert DEFAULT_SCHEME is THEMES["default"]
    assert len(list_schemes()) == 6

    assert normalize_theme_name("  Tokyo_Night ") == "tokyo-night"
    assert resolve_theme_name("catppuccin") == "catppuccin-mocha"
    assert resolve_theme_name("GRUVBOX") == "gruvbox-dark"
    assert resolve_theme_name("tokyo") == "tokyo-night"
    assert resolve_theme_name("nonexistent") is None

    assert get_scheme("dracula") is THEMES["dracula"]
    assert get_scheme("missing") is None
    assert resolve_scheme(None) is DEFAULT_SCHEME
    assert resolve_scheme("missing") is DEFAULT_SCHEME
    assert resolve_scheme("nord") is THEMES["nord"]


def test_all_themes_have_valid_colors_pygments_and_wcag_aa_contrast() -> None:
    for scheme in list_schemes():
        for field_name in _COLOR_FIELDS:
            value = getattr(scheme, field_name)
            assert _HEX_COLOR_RE.match(value), f"{scheme.name}.{field_name}={value!r}"

        # Must resolve to a real Pygments style
        get_style_by_name(scheme.syntax_theme)

        # Must convert cleanly to a Textual Theme with namespaced id & all $hc-* vars
        textual_theme = scheme.to_textual_theme()
        assert textual_theme.name == f"httpchat-{scheme.name}"
        assert textual_theme.variables == scheme.css_variables()
        assert set(scheme.css_variables().keys()) == set(DEFAULT_SCHEME.css_variables().keys())

        # Audit WCAG AA contrast (>= 4.5:1) across key fg/bg pairs
        pairs = {
            "text/bg": (scheme.text, scheme.background),
            "highlight/bg": (scheme.highlight, scheme.background),
            "muted/bg": (scheme.muted, scheme.background),
            "muted/panel": (scheme.muted, scheme.panel),
            "accent/bg": (scheme.accent, scheme.background),
            "accent_soft/bg": (scheme.accent_soft, scheme.background),
            "success/bg": (scheme.success, scheme.background),
            "warning/bg": (scheme.warning, scheme.background),
            "error/bg": (scheme.error, scheme.background),
            "highlight/selection": (scheme.highlight, scheme.selection_bg),
        }
        for label, (fg, bg) in pairs.items():
            ratio = _contrast_ratio(fg, bg)
            assert ratio >= 4.5, f"{scheme.name} {label} contrast={ratio:.2f} < 4.5"


def test_active_scheme_lookup() -> None:
    assert active_scheme(None) is DEFAULT_SCHEME
    assert active_scheme(object()) is DEFAULT_SCHEME

    class _FakeApp:
        color_scheme = THEMES["dracula"]

    class _FakeWidget:
        app = _FakeApp()

    assert active_scheme(_FakeApp()) is THEMES["dracula"]
    assert active_scheme(_FakeWidget()) is THEMES["dracula"]

    class _BrokenWidget:
        @property
        def app(self) -> object:
            raise RuntimeError("no active app")

    assert active_scheme(_BrokenWidget()) is DEFAULT_SCHEME


def test_app_tcss_has_no_hardcoded_hex_colors() -> None:
    tcss_path = Path(__file__).resolve().parent.parent / "src" / "httpchat" / "ui" / "app.tcss"
    content = tcss_path.read_text(encoding="utf-8")
    matches = re.findall(r"#[0-9a-fA-F]{3,8}\b", content)
    assert matches == [], f"Unexpected hardcoded hex colors in app.tcss: {matches}"


def test_theme_modal_palette_preview_and_option_prompts() -> None:
    from httpchat.ui.modals.theme_modal import build_palette_preview, build_theme_option_prompt

    for scheme in list_schemes():
        option_active = build_theme_option_prompt(scheme, is_active=True)
        option_inactive = build_theme_option_prompt(scheme, is_active=False)
        assert scheme.display_name in option_active.plain
        assert "✓" in option_active.plain
        assert "✓" not in option_inactive.plain

        preview = build_palette_preview(scheme, is_active=True)
        plain = preview.plain
        assert scheme.display_name in plain
        assert scheme.name in plain
        assert "(active)" in plain
        assert scheme.syntax_theme in plain
        assert " bg " in plain and " surface " in plain and " panel " in plain
        assert " select " in plain
        for expected_hex in (
            scheme.accent,
            scheme.accent_soft,
            scheme.success,
            scheme.warning,
            scheme.error,
            scheme.text,
            scheme.muted,
            scheme.border,
        ):
            assert expected_hex in plain
        assert f'"theme": "{scheme.name}"' in plain
        assert len(plain.splitlines()) <= 13
