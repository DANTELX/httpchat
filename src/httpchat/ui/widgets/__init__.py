"""Reusable Textual widgets for httpchat."""

from httpchat.ui.widgets.autocomplete_popup import PromptAutocompletePopup
from httpchat.ui.widgets.bubble import (
    MessageBubble,
    RequestBubble,
    ResponseBubble,
    compute_collapsed_preview,
)
from httpchat.ui.widgets.chat_viewport import ChatArea, ChatViewport, ScrollToBottomButton
from httpchat.ui.widgets.composer import Composer
from httpchat.ui.widgets.mascot import WelcomeBanner
from httpchat.ui.widgets.status_bar import KeyBar, StatusBar

__all__ = [
    "ChatArea",
    "ChatViewport",
    "Composer",
    "KeyBar",
    "MessageBubble",
    "PromptAutocompletePopup",
    "RequestBubble",
    "ResponseBubble",
    "ScrollToBottomButton",
    "StatusBar",
    "WelcomeBanner",
    "compute_collapsed_preview",
]
