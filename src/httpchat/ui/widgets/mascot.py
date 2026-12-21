"""Animated Ping mascot and minimalist welcome banner for the empty chat viewport."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal

from rich.text import Text
from textual.timer import Timer
from textual.widgets import Static

MascotExpression = Literal["idle", "blink", "sending", "error"]
_AnimatedExpression = Literal["blink", "sending", "error"]

# Exact 11-column half-block sprites (no background fill required across terminal themes).
_PING_TOP = "  ▄▄▄▄▄▄▄  "
_PING_BOTTOM = " ██▄▄▄▄▄██ "
_PING_TAIL = "   ▀█      "
_PING_LEFT = " ██"
_PING_RIGHT = "██ "

_IDLE_MIN_SECONDS = 3.0
_IDLE_MAX_SECONDS = 4.8

_RANDOM_EXPRESSIONS: tuple[_AnimatedExpression, ...] = ("blink", "sending", "error")
_RANDOM_WEIGHTS: tuple[float, ...] = (0.60, 0.25, 0.15)


@dataclass(frozen=True)
class _SpriteFrame:
    body_style: str
    eye_segments: tuple[tuple[str, str], ...]
    duration: float


_SENDING_WAVE: tuple[_SpriteFrame, ...] = (
    _SpriteFrame(
        body_style="#58d1eb",
        eye_segments=((" ", "#58d1eb"), ("▀", "bold #f8fafc"), ("▄▄ ", "#7dd3fc")),
        duration=0.16,
    ),
    _SpriteFrame(
        body_style="#58d1eb",
        eye_segments=((" ▄", "#7dd3fc"), ("▀", "bold #f8fafc"), ("▄ ", "#7dd3fc")),
        duration=0.16,
    ),
    _SpriteFrame(
        body_style="#58d1eb",
        eye_segments=((" ▄▄", "#7dd3fc"), ("▀", "bold #f8fafc"), (" ", "#58d1eb")),
        duration=0.16,
    ),
)

_EXPRESSION_FRAMES: dict[MascotExpression, tuple[_SpriteFrame, ...]] = {
    "idle": (
        _SpriteFrame(
            body_style="#58d1eb",
            eye_segments=((" ▄ ▄ ", "bold #f8fafc"),),
            duration=0.0,
        ),
    ),
    "blink": (
        _SpriteFrame(
            body_style="#58d1eb",
            eye_segments=((" ▁ ▁ ", "#58d1eb"),),
            duration=0.16,
        ),
    ),
    "sending": _SENDING_WAVE * 2,
    "error": (
        _SpriteFrame(
            body_style="#f87171",
            eye_segments=((" × × ", "bold #f8fafc"),),
            duration=0.22,
        ),
        _SpriteFrame(
            body_style="#fbbf24",
            eye_segments=((" ▁ ▁ ", "bold #f8fafc"),),
            duration=0.12,
        ),
        _SpriteFrame(
            body_style="#f87171",
            eye_segments=((" × × ", "bold #f8fafc"),),
            duration=0.42,
        ),
        _SpriteFrame(
            body_style="#f87171",
            eye_segments=((" ▁ ▁ ", "#f87171"),),
            duration=0.14,
        ),
    ),
}


def build_ping_text(expression: MascotExpression = "idle", *, frame: int = 0) -> Text:
    """Build a Ping chat-bubble mascot frame as a styled Rich Text renderable."""
    frames = _EXPRESSION_FRAMES[expression]
    sprite = frames[frame % len(frames)]

    mascot = Text()
    mascot.append(f"{_PING_TOP}\n", style=sprite.body_style)
    mascot.append(_PING_LEFT, style=sprite.body_style)
    for segment, style in sprite.eye_segments:
        mascot.append(segment, style=style)
    mascot.append(f"{_PING_RIGHT}\n", style=sprite.body_style)
    mascot.append(f"{_PING_BOTTOM}\n", style=sprite.body_style)
    mascot.append(_PING_TAIL, style=sprite.body_style)
    return mascot


def build_welcome_text(expression: MascotExpression = "idle", *, frame: int = 0) -> Text:
    """Build the full empty-state welcome banner with the Ping mascot."""
    text = build_ping_text(expression, frame=frame)
    text.append("\n\n")
    text.append("httpchat", style="bold #58d1eb")
    text.append("\n")
    text.append("Conversational CLI HTTP Client", style="#9ca3af")
    text.append("\n\n")

    text.append("Try ", style="#9ca3af")
    text.append("GET /users", style="bold #e6edf3")
    text.append(" or ", style="#9ca3af")
    text.append('POST /login {"user":"alice"}', style="bold #e6edf3")
    text.append(", then ", style="#9ca3af")
    text.append("send", style="bold #e6edf3")
    text.append(" (", style="#9ca3af")
    text.append("Ctrl+Enter", style="bold #e6edf3")
    text.append(").\n", style="#9ca3af")

    text.append("Type ", style="#9ca3af")
    text.append("help", style="bold #e6edf3")
    text.append(" for commands · ", style="#9ca3af")
    text.append("keys", style="bold #e6edf3")
    text.append(" for shortcuts · ", style="#9ca3af")
    text.append("Ctrl+Up", style="bold #e6edf3")
    text.append(" to browse responses.", style="#9ca3af")
    return text


class WelcomeBanner(Static):
    """Empty-state welcome banner featuring Ping with random idle, sending, and error anims."""

    def __init__(self, *, id: str = "empty-state", rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self._expression: MascotExpression = "idle"
        self._frame_index = 0
        self._mounted = False
        self._anim_timer: Timer | None = None
        super().__init__(build_welcome_text("idle"), id=id)

    def on_mount(self) -> None:
        self._mounted = True
        self._schedule_idle()

    def on_unmount(self) -> None:
        self._mounted = False
        self._stop_timer()

    def on_show(self) -> None:
        self._schedule_idle()

    def on_hide(self) -> None:
        self._stop_timer()
        self._reset_to_idle()

    def _stop_timer(self) -> None:
        if self._anim_timer is not None:
            self._anim_timer.stop()
            self._anim_timer = None

    def _reset_to_idle(self) -> None:
        if self._expression != "idle" or self._frame_index != 0:
            self._expression = "idle"
            self._frame_index = 0
            self.update(build_welcome_text("idle"))

    def _schedule_idle(self) -> None:
        self._stop_timer()
        self._reset_to_idle()
        if self._mounted and self.display:
            delay = self._rng.uniform(_IDLE_MIN_SECONDS, _IDLE_MAX_SECONDS)
            self._anim_timer = self.set_timer(delay, self._play_random_expression)

    def _choose_next_expression(self) -> _AnimatedExpression:
        return self._rng.choices(_RANDOM_EXPRESSIONS, weights=_RANDOM_WEIGHTS, k=1)[0]

    def _play_random_expression(self) -> None:
        self._anim_timer = None
        if not self._mounted or not self.display:
            return
        self._start_expression(self._choose_next_expression())

    def _start_expression(self, expression: _AnimatedExpression) -> None:
        self._stop_timer()
        self._expression = expression
        self._frame_index = 0
        frames = _EXPRESSION_FRAMES[expression]
        self.update(build_welcome_text(expression, frame=0))
        if self._mounted and self.display:
            self._anim_timer = self.set_timer(frames[0].duration, self._advance_animation)

    def _advance_animation(self) -> None:
        self._anim_timer = None
        if not self._mounted or not self.display:
            return
        frames = _EXPRESSION_FRAMES[self._expression]
        next_index = self._frame_index + 1
        if next_index < len(frames):
            self._frame_index = next_index
            self.update(build_welcome_text(self._expression, frame=next_index))
            self._anim_timer = self.set_timer(
                frames[next_index].duration,
                self._advance_animation,
            )
            return
        self._schedule_idle()
