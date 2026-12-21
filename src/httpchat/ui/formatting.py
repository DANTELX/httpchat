"""Stdlib body pretty-printing and Rich syntax highlighting for chat bubbles."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from html import escape as html_escape
from html.parser import HTMLParser
from urllib.parse import parse_qsl

from rich.style import Style
from rich.syntax import Syntax
from rich.text import Text

from httpchat.models import BodyMode
from httpchat.themes import DEFAULT_SCHEME, ColorScheme

_HTML_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_HTML_VERBATIM_TAGS = frozenset({"pre", "script", "style"})
_MAX_HIGHLIGHT_LEN = 100_000
_XML_DECL_RE = re.compile(r"^\s*(<\?xml[^?]*\?>)\s*", re.IGNORECASE)


def extract_raw_body_from_http(raw_http: str) -> str | None:
    """Return the exact body substring following the header separator in raw HTTP wire text."""
    if not raw_http:
        return None
    if "\r\n\r\n" in raw_http:
        _, body = raw_http.split("\r\n\r\n", 1)
        return body
    if "\n\n" in raw_http:
        _, body = raw_http.split("\n\n", 1)
        return body
    return None


def _extract_mime(headers: Mapping[str, str]) -> str:
    raw = headers.get("Content-Type") or headers.get("content-type") or ""
    return raw.split(";", 1)[0].strip().lower()


def detect_body_format(
    body_text: str,
    headers: Mapping[str, str],
    body_mode: BodyMode | None = None,
) -> str:
    """Infer a formatting/highlighting language id from Content-Type, BodyMode, or content."""
    mime = _extract_mime(headers)

    if (
        body_mode == BodyMode.JSON
        or mime in {"application/json", "text/json"}
        or mime.endswith("+json")
    ):
        return "json"

    if mime in {"text/html", "application/xhtml+xml"}:
        return "html"

    if mime in {"application/xml", "text/xml", "image/svg+xml"} or mime.endswith("+xml"):
        return "xml"

    if body_mode == BodyMode.FORM or mime == "application/x-www-form-urlencoded":
        return "form"

    if "javascript" in mime or "ecmascript" in mime:
        return "javascript"

    if mime == "text/css":
        return "css"

    if "yaml" in mime:
        return "yaml"

    if mime == "application/sql":
        return "sql"

    if mime == "application/graphql":
        return "graphql"

    if not mime or mime == "text/plain":
        stripped = body_text.lstrip()
        if stripped.startswith(("{", "[")):
            try:
                json.loads(stripped)
                return "json"
            except json.JSONDecodeError:
                pass
        lower = stripped.lower()
        if lower.startswith(("<!doctype html", "<html")):
            return "html"
        if stripped.startswith("<?xml"):
            return "xml"

    return "text"


class _PrettyHTMLParser(HTMLParser):
    """Minimal stdlib HTML indenter preserving void tags and verbatim blocks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._lines: list[str] = []
        self._indent = 0
        self._verbatim_depth = 0
        self._verbatim_buf: list[str] = []

    def _pad(self) -> str:
        return "  " * self._indent

    def _flush_verbatim(self) -> None:
        if not self._verbatim_buf:
            return
        raw = "".join(self._verbatim_buf)
        self._verbatim_buf.clear()
        if raw.strip("\r\n"):
            self._lines.append(f"{self._pad()}{raw.strip(chr(10) + chr(13))}")

    @staticmethod
    def _format_attrs(attrs: list[tuple[str, str | None]]) -> str:
        parts: list[str] = []
        for name, value in attrs:
            if value is None:
                parts.append(name)
            else:
                parts.append(f'{name}="{html_escape(value, quote=True)}"')
        return f" {' '.join(parts)}" if parts else ""

    def handle_decl(self, decl: str) -> None:
        self._lines.append(f"{self._pad()}<!{decl}>")

    def handle_comment(self, data: str) -> None:
        self._lines.append(f"{self._pad()}<!--{data}-->")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if self._verbatim_depth > 0:
            self._verbatim_buf.append(self.get_starttag_text() or f"<{tag}>")
            if tag_lower in _HTML_VERBATIM_TAGS:
                self._verbatim_depth += 1
            return

        attr_str = self._format_attrs(attrs)
        self._lines.append(f"{self._pad()}<{tag}{attr_str}>")
        if tag_lower in _HTML_VOID_TAGS:
            return
        self._indent += 1
        if tag_lower in _HTML_VERBATIM_TAGS:
            self._verbatim_depth = 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._verbatim_depth > 0:
            self._verbatim_buf.append(self.get_starttag_text() or f"<{tag} />")
            return
        attr_str = self._format_attrs(attrs)
        self._lines.append(f"{self._pad()}<{tag}{attr_str} />")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if self._verbatim_depth > 0:
            if tag_lower in _HTML_VERBATIM_TAGS and self._verbatim_depth == 1:
                self._flush_verbatim()
                self._verbatim_depth = 0
                self._indent = max(0, self._indent - 1)
                self._lines.append(f"{self._pad()}</{tag}>")
            else:
                self._verbatim_buf.append(f"</{tag}>")
                if tag_lower in _HTML_VERBATIM_TAGS:
                    self._verbatim_depth -= 1
            return

        if tag_lower in _HTML_VOID_TAGS:
            return
        self._indent = max(0, self._indent - 1)
        self._lines.append(f"{self._pad()}</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._verbatim_depth > 0:
            self._verbatim_buf.append(data)
            return
        text = data.strip()
        if text:
            self._lines.append(f"{self._pad()}{text}")

    def handle_entityref(self, name: str) -> None:
        if self._verbatim_depth > 0:
            self._verbatim_buf.append(f"&{name};")
            return
        self._lines.append(f"{self._pad()}&{name};")

    def handle_charref(self, name: str) -> None:
        if self._verbatim_depth > 0:
            self._verbatim_buf.append(f"&#{name};")
            return
        self._lines.append(f"{self._pad()}&#{name};")

    def result(self) -> str:
        self._flush_verbatim()
        return "\n".join(self._lines)


def format_pretty_body(raw_text: str, fmt: str) -> str:
    """Pretty-print raw_text according to fmt, falling back to raw_text on parse errors."""
    if not raw_text:
        return ""

    if fmt == "json":
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            return raw_text
        return json.dumps(parsed, indent=2, ensure_ascii=False)

    if fmt == "xml":
        decl_match = _XML_DECL_RE.match(raw_text)
        decl = decl_match.group(1) if decl_match else ""
        body_part = raw_text[decl_match.end() :] if decl_match else raw_text
        try:
            root = ET.fromstring(body_part)
        except ET.ParseError:
            return raw_text
        ET.indent(root, space="  ")
        rendered = ET.tostring(root, encoding="unicode")
        return f"{decl}\n{rendered}" if decl else rendered

    if fmt == "html":
        try:
            parser = _PrettyHTMLParser()
            parser.feed(raw_text)
            parser.close()
            formatted = parser.result()
            return formatted or raw_text
        except Exception:
            return raw_text

    if fmt == "form":
        pairs = parse_qsl(raw_text, keep_blank_values=True)
        if not pairs:
            return raw_text
        return "\n".join(f"{key} = {value}" for key, value in pairs)

    return raw_text


def _highlight_form(text: str, *, scheme: ColorScheme = DEFAULT_SCHEME) -> Text:
    rich_text = Text()
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if idx > 0:
            rich_text.append("\n")
        if " = " in line:
            key, value = line.split(" = ", 1)
            rich_text.append(key, style=scheme.form_key)
            rich_text.append(" = ", style=scheme.muted)
            rich_text.append(value, style=scheme.form_value)
        else:
            rich_text.append(line)
    return rich_text


def highlight_body(text: str, fmt: str, *, scheme: ColorScheme = DEFAULT_SCHEME) -> Text | str:
    """Return a background-free Rich Text with syntax highlighting, or plain text."""
    if not text or fmt == "text" or len(text) > _MAX_HIGHLIGHT_LEN:
        return text

    if fmt == "form":
        return _highlight_form(text, scheme=scheme)

    try:
        syntax = Syntax(text, fmt, theme=scheme.syntax_theme, background_color="default")
        highlighted = syntax.highlight(text)
        highlighted.style = ""
        highlighted.end = ""
        if highlighted.plain.endswith("\n") and not text.endswith("\n"):
            highlighted.right_crop(1)
        for idx, span in enumerate(highlighted.spans):
            if isinstance(span.style, Style) and span.style.bgcolor is not None:
                clean = Style(
                    color=span.style.color,
                    bold=span.style.bold,
                    italic=span.style.italic,
                    underline=span.style.underline,
                )
                highlighted.spans[idx] = span._replace(style=clean)
        return highlighted
    except Exception:
        return text
