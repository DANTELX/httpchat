"""Scrollable conversational chat viewport holding request and response bubbles."""

from __future__ import annotations

from typing import Literal

from textual import events, on
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.geometry import Size
from textual.message import Message
from textual.widgets import Static

from httpchat.models import RequestMessage, ResponseMessage
from httpchat.session.state import CarryOverSuggestions
from httpchat.ui.widgets.bubble import MessageBubble, RequestBubble, ResponseBubble
from httpchat.ui.widgets.mascot import WelcomeBanner


class ScrollToBottomButton(Static):
    """Floating arrow-down button overlaid in the bottom-right corner of the chat viewport."""

    can_focus = False

    class Pressed(Message):
        """Emitted when the user clicks the scroll-to-bottom button."""

    def __init__(self) -> None:
        super().__init__("↓", id="scroll-to-bottom", markup=False)
        self.tooltip = "Scroll to latest bubble"
        self.display = False

    def on_click(self, event: events.Click) -> None:
        event.stop()
        self.post_message(self.Pressed())


class ChatViewport(VerticalScroll):
    """Scrollable viewport displaying request bubbles on the right and responses on the left."""

    class ScrollStateChanged(Message):
        """Emitted when the scroll-to-bottom button visibility should change."""

        def __init__(self, show_scroll_to_bottom: bool) -> None:
            super().__init__()
            self.show_scroll_to_bottom = show_scroll_to_bottom

    def __init__(self, *, pretty_output: bool = True) -> None:
        super().__init__(id="chat-viewport")
        self._empty_banner: Static | None = None
        self._default_pretty_output: bool = pretty_output
        self._show_scroll_to_bottom: bool = False

    def _sync_scroll_indicator(self) -> None:
        should_show = (
            bool(self.size)
            and bool(self.bubbles())
            and self.max_scroll_y > 0
            and self.scroll_offset.y < self.max_scroll_y
        )
        if should_show != self._show_scroll_to_bottom:
            self._show_scroll_to_bottom = should_show
            self.post_message(self.ScrollStateChanged(should_show))

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        super().watch_scroll_y(old_value, new_value)
        self._sync_scroll_indicator()

    def watch_virtual_size(self, old_value: Size, new_value: Size) -> None:
        self._sync_scroll_indicator()

    def on_resize(self, event: events.Resize) -> None:
        self._sync_scroll_indicator()

    def scroll_to_latest(self, *, focus_latest: bool = False) -> None:
        """Scroll to the bottom of the chat viewport, optionally focusing the latest bubble."""
        if focus_latest:
            items = self.bubbles()
            if items:
                items[-1].focus(scroll_visible=False)
        self.scroll_end(animate=False)
        self._sync_scroll_indicator()

    def action_scroll_end(self) -> None:
        """Jump to the bottom of the viewport, focusing the latest bubble if browsing bubbles."""
        self.scroll_to_latest(focus_latest=isinstance(self.app.focused, MessageBubble))

    def compose(self) -> ComposeResult:
        banner = WelcomeBanner(id="empty-state")
        self._empty_banner = banner
        yield banner

    def add_message(
        self,
        message: RequestMessage | ResponseMessage,
        carryover: CarryOverSuggestions | None = None,
    ) -> MessageBubble:
        """Append a request or response bubble and scroll to the bottom."""
        if self._empty_banner is not None and self._empty_banner.display:
            self._empty_banner.display = False

        if isinstance(message, RequestMessage):
            bubble: MessageBubble = RequestBubble(
                message,
                pretty_output=self._default_pretty_output,
            )
            row = Horizontal(bubble, classes="bubble-row bubble-row-request")
        else:
            bubble = ResponseBubble(
                message,
                carryover=carryover,
                pretty_output=self._default_pretty_output,
            )
            row = Horizontal(bubble, classes="bubble-row bubble-row-response")

        self.mount(row)
        self.call_after_refresh(self.scroll_end, animate=False)
        return bubble

    def set_all_pretty_output(self, pretty: bool) -> None:
        """Set default output format for future bubbles and update all existing ones."""
        self._default_pretty_output = pretty
        for bubble in self.query(MessageBubble):
            bubble.set_pretty_output(pretty)

    def refresh_theme(self) -> None:
        """Re-render the welcome banner and all mounted bubbles for the active theme."""
        if isinstance(self._empty_banner, WelcomeBanner):
            self._empty_banner.refresh_theme()
        for bubble in self.query(MessageBubble):
            bubble.refresh_theme()

    def bubbles(self) -> list[MessageBubble]:
        """Return all rendered message bubbles in transcript order."""
        return list(self.query(MessageBubble))

    def focus_last_bubble(self) -> bool:
        """Focus and reveal the most recent message bubble."""
        items = self.bubbles()
        if not items:
            return False
        target = items[-1]
        target.scroll_visible(animate=False)
        target.focus()
        return True

    def focus_adjacent_bubble(
        self,
        current: MessageBubble | None,
        delta: int,
    ) -> Literal["moved", "to_prompt", "none"]:
        """Step focus to an adjacent bubble; signal 'to_prompt' when moving past the last."""
        items = self.bubbles()
        if not items:
            return "none"
        if current is None:
            target = items[-1] if delta < 0 else items[0]
            target.scroll_visible(animate=False)
            target.focus()
            return "moved"
        try:
            idx = items.index(current)
        except ValueError:
            return self.focus_adjacent_bubble(None, delta)
        next_idx = idx + delta
        if next_idx >= len(items):
            return "to_prompt"
        target_idx = max(0, next_idx)
        target = items[target_idx]
        target.scroll_visible(animate=False)
        target.focus()
        return "moved"

    def focus_message(self, message_id: str) -> bool:
        """Scroll to and focus a bubble by its message ID."""
        for bubble in self.query(MessageBubble):
            if bubble.message.id == message_id:
                bubble.scroll_visible(animate=False)
                bubble.focus()
                return True
        return False

    def clear_messages(self) -> None:
        """Remove all bubbles and restore the welcome banner."""
        for row in list(self.query(".bubble-row")):
            row.remove()
        if self._empty_banner is not None:
            self._empty_banner.display = True
        self._sync_scroll_indicator()


class ChatArea(Container):
    """Layered container overlaying the scroll-to-bottom button over ChatViewport."""

    def __init__(self, *, pretty_output: bool = True) -> None:
        super().__init__(id="chat-area")
        self._default_pretty_output = pretty_output

    def compose(self) -> ComposeResult:
        yield ChatViewport(pretty_output=self._default_pretty_output)
        yield ScrollToBottomButton()

    @on(ChatViewport.ScrollStateChanged)
    def _on_viewport_scroll_state_changed(self, event: ChatViewport.ScrollStateChanged) -> None:
        event.stop()
        self.query_one(ScrollToBottomButton).display = event.show_scroll_to_bottom

    @on(ScrollToBottomButton.Pressed)
    def _on_scroll_to_bottom_pressed(self, event: ScrollToBottomButton.Pressed) -> None:
        event.stop()
        viewport = self.query_one(ChatViewport)
        viewport.scroll_to_latest(focus_latest=isinstance(self.app.focused, MessageBubble))
