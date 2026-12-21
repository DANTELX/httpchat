"""Centralized contrast-audited colorschemes and theme registry for httpchat."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from textual.theme import Theme


@dataclass(frozen=True)
class ColorScheme:
    """Semantic colorscheme driving Textual CSS variables, Rich markup, and syntax themes."""

    name: str
    display_name: str
    description: str
    # Surfaces & chrome
    background: str
    surface: str
    panel: str
    primary: str
    border: str
    modal_border: str
    selection_bg: str
    # Typography
    text: str
    highlight: str
    muted: str
    # Semantic accents
    accent: str
    accent_soft: str
    success: str
    warning: str
    error: str
    # Syntax highlighting
    syntax_theme: str
    form_key: str
    form_value: str
    dark: bool = True

    @property
    def textual_theme_name(self) -> str:
        """Namespaced Textual theme identifier (avoids colliding with built-in themes)."""
        return f"httpchat-{self.name}"

    def css_variables(self) -> dict[str, str]:
        """Return custom `$hc-*` CSS variables consumed by `app.tcss`."""
        return {
            "hc-border": self.border,
            "hc-modal-border": self.modal_border,
            "hc-selection-bg": self.selection_bg,
            "hc-text": self.text,
            "hc-highlight": self.highlight,
            "hc-muted": self.muted,
            "hc-accent": self.accent,
            "hc-accent-soft": self.accent_soft,
            "hc-success": self.success,
            "hc-warning": self.warning,
            "hc-error": self.error,
        }

    def to_textual_theme(self) -> Theme:
        """Convert this ColorScheme into a registerable Textual `Theme` instance."""
        from textual.theme import Theme

        return Theme(
            name=self.textual_theme_name,
            primary=self.primary,
            secondary=self.accent_soft,
            accent=self.accent,
            foreground=self.text,
            background=self.background,
            surface=self.surface,
            panel=self.panel,
            success=self.success,
            warning=self.warning,
            error=self.error,
            dark=self.dark,
            variables=self.css_variables(),
        )


THEMES: dict[str, ColorScheme] = {
    "default": ColorScheme(
        name="default",
        display_name="Default",
        description="Signature dark slate & cyan palette",
        background="#121212",
        surface="#1e1e1e",
        panel="#242f38",
        primary="#0178d4",
        border="#45505a",
        modal_border="#0065be",
        selection_bg="#0053aa",
        text="#e6edf3",
        highlight="#f8fafc",
        muted="#9ca3af",
        accent="#58d1eb",
        accent_soft="#7dd3fc",
        success="#4ade80",
        warning="#fbbf24",
        error="#f87171",
        syntax_theme="github-dark",
        form_key="#7ee787",
        form_value="#a5d6ff",
    ),
    "catppuccin-mocha": ColorScheme(
        name="catppuccin-mocha",
        display_name="Catppuccin Mocha",
        description="Soothing pastel dark theme",
        background="#1e1e2e",
        surface="#252537",
        panel="#313244",
        primary="#89b4fa",
        border="#45475a",
        modal_border="#89b4fa",
        selection_bg="#45475a",
        text="#cdd6f4",
        highlight="#f5e0dc",
        muted="#a6adc8",
        accent="#89dceb",
        accent_soft="#89b4fa",
        success="#a6e3a1",
        warning="#f9e2af",
        error="#f38ba8",
        syntax_theme="one-dark",
        form_key="#a6e3a1",
        form_value="#89b4fa",
    ),
    "dracula": ColorScheme(
        name="dracula",
        display_name="Dracula",
        description="Vibrant purple & cyan dark theme",
        background="#282a36",
        surface="#21222c",
        panel="#343746",
        primary="#bd93f9",
        border="#44475a",
        modal_border="#bd93f9",
        selection_bg="#44475a",
        text="#f8f8f2",
        highlight="#ffffff",
        muted="#9aa5ce",
        accent="#8be9fd",
        accent_soft="#bd93f9",
        success="#50fa7b",
        warning="#f1fa8c",
        error="#ff6e6e",
        syntax_theme="dracula",
        form_key="#50fa7b",
        form_value="#f1fa8c",
    ),
    "gruvbox-dark": ColorScheme(
        name="gruvbox-dark",
        display_name="Gruvbox Dark",
        description="Warm retro earthy dark theme",
        background="#282828",
        surface="#32302f",
        panel="#3c3836",
        primary="#83a598",
        border="#504945",
        modal_border="#83a598",
        selection_bg="#504945",
        text="#ebdbb2",
        highlight="#fbf1c7",
        muted="#bdae93",
        accent="#83a598",
        accent_soft="#8ec07c",
        success="#b8bb26",
        warning="#fabd2f",
        error="#fb5e49",
        syntax_theme="gruvbox-dark",
        form_key="#b8bb26",
        form_value="#83a598",
    ),
    "nord": ColorScheme(
        name="nord",
        display_name="Nord",
        description="Arctic bluish-gray dark theme",
        background="#2e3440",
        surface="#3b4252",
        panel="#434c5e",
        primary="#81a1c1",
        border="#4c566a",
        modal_border="#81a1c1",
        selection_bg="#4c566a",
        text="#eceff4",
        highlight="#ffffff",
        muted="#b8c2d4",
        accent="#88c0d0",
        accent_soft="#81a1c1",
        success="#a3be8c",
        warning="#ebcb8b",
        error="#e88388",
        syntax_theme="nord",
        form_key="#a3be8c",
        form_value="#88c0d0",
    ),
    "tokyo-night": ColorScheme(
        name="tokyo-night",
        display_name="Tokyo Night",
        description="Deep indigo & electric blue dark theme",
        background="#1a1b26",
        surface="#24283b",
        panel="#292e42",
        primary="#7aa2f7",
        border="#414868",
        modal_border="#7aa2f7",
        selection_bg="#364a82",
        text="#c0caf5",
        highlight="#e6edff",
        muted="#9aa5ce",
        accent="#7dcfff",
        accent_soft="#7aa2f7",
        success="#9ece6a",
        warning="#e0af68",
        error="#f7768e",
        syntax_theme="night-owl",
        form_key="#9ece6a",
        form_value="#7dcfff",
    ),
}

DEFAULT_THEME_NAME = "default"
DEFAULT_SCHEME: ColorScheme = THEMES[DEFAULT_THEME_NAME]
THEME_NAMES: tuple[str, ...] = tuple(THEMES.keys())
THEME_ALIASES: dict[str, str] = {
    "catppuccin": "catppuccin-mocha",
    "gruvbox": "gruvbox-dark",
    "tokyo": "tokyo-night",
}


def normalize_theme_name(name: str) -> str:
    """Normalize a theme identifier for case- and separator-insensitive lookup."""
    return name.strip().lower().replace("_", "-").replace(" ", "-")


def resolve_theme_name(name: str) -> str | None:
    """Resolve a theme name or alias to its canonical key, or None if unknown."""
    normalized = normalize_theme_name(name)
    if normalized in THEMES:
        return normalized
    return THEME_ALIASES.get(normalized)


def get_scheme(name: str) -> ColorScheme | None:
    """Look up a ColorScheme by name or alias, returning None if not found."""
    canonical = resolve_theme_name(name)
    return THEMES[canonical] if canonical is not None else None


def resolve_scheme(name: str | None) -> ColorScheme:
    """Resolve a theme name to a ColorScheme, falling back to DEFAULT_SCHEME."""
    if not name:
        return DEFAULT_SCHEME
    return get_scheme(name) or DEFAULT_SCHEME


def list_schemes() -> tuple[ColorScheme, ...]:
    """Return all registered ColorScheme instances in display order."""
    return tuple(THEMES.values())


def active_scheme(target: object | None = None) -> ColorScheme:
    """Return the active ColorScheme from an app or widget, defaulting to DEFAULT_SCHEME."""
    if target is None:
        return DEFAULT_SCHEME

    direct = getattr(target, "color_scheme", None)
    if isinstance(direct, ColorScheme):
        return direct

    try:
        app = getattr(target, "app", None)
    except Exception:
        return DEFAULT_SCHEME

    if app is not None:
        from_app = getattr(app, "color_scheme", None)
        if isinstance(from_app, ColorScheme):
            return from_app

    return DEFAULT_SCHEME
