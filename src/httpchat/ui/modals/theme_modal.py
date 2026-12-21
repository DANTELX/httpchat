"""Minimalist interactive theme picker modal with live preview and palette sample."""

from __future__ import annotations

from collections.abc import Callable

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from httpchat.themes import ColorScheme, list_schemes
from httpchat.ui.formatting import highlight_body


def build_theme_option_prompt(scheme: ColorScheme, *, is_active: bool = False) -> Text:
    """Build a compact swatch-dot option label for the theme list."""
    prompt = Text()
    prompt.append("●", style=scheme.accent)
    prompt.append("●", style=scheme.success)
    prompt.append("●", style=scheme.warning)
    prompt.append("●", style=scheme.error)
    prompt.append(" ")
    prompt.append(scheme.display_name, style=scheme.text)
    if is_active:
        prompt.append(" ✓", style=scheme.success)
    return prompt


def _append_swatch_pair(
    text: Text,
    left_label: str,
    left_hex: str,
    right_label: str,
    right_hex: str,
    muted: str,
    label_color: str,
) -> None:
    text.append("██", style=left_hex)
    text.append(f" {left_label:<9}", style=label_color)
    text.append(f"{left_hex:<10}", style=muted)
    text.append("  ")
    text.append("██", style=right_hex)
    text.append(f" {right_label:<9}", style=label_color)
    text.append(right_hex, style=muted)
    text.append("\n")


def build_palette_preview(scheme: ColorScheme, *, is_active: bool = False) -> Text:
    """Build a color palette swatch grid and mini HTTP/JSON sample for a ColorScheme."""
    text = Text()

    # Identity header
    text.append(scheme.display_name, style=f"bold {scheme.accent}")
    text.append(f"  {scheme.name}", style=scheme.muted)
    if is_active:
        text.append("  (active)", style=scheme.success)
    text.append("\n")
    text.append(scheme.description, style=scheme.text)
    text.append(f"  ·  syntax: {scheme.syntax_theme}\n\n", style=scheme.muted)

    # Surface contrast chips
    chips = (
        (" bg ", scheme.text, scheme.background),
        (" surface ", scheme.text, scheme.surface),
        (" panel ", scheme.text, scheme.panel),
        (" select ", scheme.highlight, scheme.selection_bg),
    )
    for idx, (label, fg, bg) in enumerate(chips):
        if idx > 0:
            text.append(" ")
        text.append(label, style=f"{fg} on {bg}")
    text.append("\n\n")

    # 2-column semantic color swatch grid
    _append_swatch_pair(
        text, "accent", scheme.accent, "soft", scheme.accent_soft, scheme.muted, scheme.text
    )
    _append_swatch_pair(
        text, "2xx ok", scheme.success, "4xx warn", scheme.warning, scheme.muted, scheme.text
    )
    _append_swatch_pair(
        text, "5xx err", scheme.error, "text", scheme.text, scheme.muted, scheme.text
    )
    _append_swatch_pair(
        text, "muted", scheme.muted, "border", scheme.border, scheme.muted, scheme.text
    )
    text.append("\n")

    # Mini HTTP bubble + highlighted JSON sample
    text.append("┃ ", style=scheme.accent)
    text.append("POST /login", style=f"bold {scheme.accent}")
    text.append("  ·  24 B\n", style=scheme.muted)
    text.append("┃ ", style=scheme.success)
    text.append("200 OK", style=f"bold {scheme.success}")
    text.append("  ·  14ms  ·  json\n", style=scheme.muted)
    text.append("┃ ", style=scheme.success)
    sample_json = f'{{"theme": "{scheme.name}", "ok": true}}'
    highlighted = highlight_body(sample_json, "json", scheme=scheme)
    if isinstance(highlighted, Text):
        text.append_text(highlighted)
    else:
        text.append(highlighted, style=scheme.text)

    return text


class ThemeModal(ModalScreen[ColorScheme | None]):
    """Keyboard-first popup for browsing, live-previewing, and applying colorschemes."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", priority=True),
        Binding("j", "cursor_down", "Next Theme", show=False),
        Binding("k", "cursor_up", "Prev Theme", show=False),
    ]

    def __init__(
        self,
        current_scheme: ColorScheme,
        on_preview: Callable[[ColorScheme], None] | None = None,
    ) -> None:
        super().__init__()
        self._schemes = list_schemes()
        self._scheme_by_name = {s.name: s for s in self._schemes}
        self._original = current_scheme
        self._previewed = current_scheme
        self._on_preview = on_preview

    def compose(self) -> ComposeResult:
        with Vertical(id="theme-dialog", classes="modal-dialog modal-wide"):
            yield Static("Colorscheme", classes="modal-title")
            yield Static("", id="theme-status-bar", classes="modal-bar")
            with Horizontal(id="theme-picker-body"):
                yield OptionList(id="theme-list")
                with VerticalScroll(id="theme-preview-pane"):
                    yield Static("", id="theme-preview-content")
            yield Static("", id="theme-footer", classes="modal-footer")

    def on_mount(self) -> None:
        opt_list = self.query_one("#theme-list", OptionList)
        active_idx = 0
        for idx, scheme in enumerate(self._schemes):
            is_active = scheme.name == self._original.name
            if is_active:
                active_idx = idx
            opt_list.add_option(
                Option(build_theme_option_prompt(scheme, is_active=is_active), id=scheme.name)
            )
        opt_list.highlighted = active_idx
        opt_list.focus()
        self._render_preview(self._original, apply_live=False)

    def _render_preview(self, scheme: ColorScheme, *, apply_live: bool) -> None:
        self._previewed = scheme
        if apply_live and self._on_preview is not None:
            self._on_preview(scheme)

        status = Text()
        status.append("active: ", style=scheme.muted)
        status.append(self._original.name, style=scheme.text)
        status.append("  ·  preview: ", style=scheme.muted)
        status.append(scheme.name, style=f"bold {scheme.accent}")
        self.query_one("#theme-status-bar", Static).update(status)

        self.query_one("#theme-preview-content", Static).update(
            build_palette_preview(scheme, is_active=(scheme.name == self._original.name))
        )
        self.query_one("#theme-footer", Static).update(
            f"[bold {scheme.text}]Enter[/] apply   "
            f"[bold {scheme.text}]Up/Down[/] or [bold {scheme.text}]j/k[/] preview   "
            f"[bold {scheme.text}]Esc[/] cancel"
        )

    @on(OptionList.OptionHighlighted, "#theme-list")
    def _on_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_id is None:
            return
        scheme = self._scheme_by_name.get(event.option_id)
        if scheme is None or scheme.name == self._previewed.name:
            return
        self._render_preview(scheme, apply_live=True)

    @on(OptionList.OptionSelected, "#theme-list")
    def _on_option_selected(self, event: OptionList.OptionSelected) -> None:
        chosen = (
            self._scheme_by_name.get(event.option_id) if event.option_id is not None else None
        ) or self._previewed
        self.dismiss(chosen)

    def action_cursor_down(self) -> None:
        self.query_one("#theme-list", OptionList).action_cursor_down()

    def action_cursor_up(self) -> None:
        self.query_one("#theme-list", OptionList).action_cursor_up()

    def action_cancel(self) -> None:
        if self._previewed.name != self._original.name and self._on_preview is not None:
            self._on_preview(self._original)
        self.dismiss(None)
