"""Scrollable conversational chat viewport holding request and response bubbles."""

from __future__ import annotations

from typing import Literal

from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Static

from httpchat.models import RequestMessage, ResponseMessage
from httpchat.session.state import CarryOverSuggestions
from httpchat.ui.widgets.bubble import MessageBubble, RequestBubble, ResponseBubble


class ChatViewport(VerticalScroll):
    """Scrollable viewport displaying request bubbles on the right and responses on the left."""

    def __init__(self) -> None:
        super().__init__(id="chat-viewport")
        self._empty_banner: Static | None = None
        self._default_pretty_output: bool = True

    def compose(self) -> ComposeResult:
        banner = Static(
            "[bold #58d1eb]httpchat[/]\n"
            "[#9ca3af]Conversational CLI HTTP Client[/]\n\n"
            "[#9ca3af]Try [bold #e6edf3]GET /users[/] or "
            '[bold #e6edf3]POST /login {"user":"alice"}[/], '
            "then [bold #e6edf3]send[/] ([bold #e6edf3]Ctrl+Enter[/]).[/]\n"
            "[#9ca3af]Type [bold #e6edf3]help[/] for commands · "
            "[bold #e6edf3]keys[/] for shortcuts · "
            "[bold #e6edf3]Ctrl+Up[/] to browse responses.[/]",
            id="empty-state",
        )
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
