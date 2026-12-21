"""Command prompt parser, RequestDraft model, and context-aware completions."""

from __future__ import annotations

import mimetypes
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from httpchat.autocomplete import suggest_header_names, suggest_header_values
from httpchat.http_engine.raw_http import format_bytes
from httpchat.models import BodyMode, MultipartPart, RequestBody
from httpchat.themes import THEME_NAMES, resolve_theme_name

HTTP_METHOD_LIST: tuple[str, ...] = (
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "HEAD",
    "OPTIONS",
)

CommandKind = Literal[
    "draft_updated",
    "send",
    "open_body_editor",
    "open_file_picker",
    "open_state",
    "open_search",
    "open_export",
    "open_help",
    "toggle_preview_format",
    "toggle_output_format",
    "toggle_autosave",
    "set_theme",
    "quit",
    "noop",
    "error",
]


class RequestDraft(BaseModel):
    """Mutable HTTP request draft built incrementally from prompt commands."""

    method: str = "GET"
    url: str = ""
    headers: list[tuple[str, str]] = Field(default_factory=list)
    body: RequestBody = Field(default_factory=RequestBody)

    def headers_dict(self) -> dict[str, str]:
        """Return headers collapsed to a dict (last value wins)."""
        return dict(self.headers)

    def set_header(self, name: str, value: str) -> None:
        """Insert or update a header (case-insensitive match)."""
        cleaned = name.strip()
        val = value.strip()
        lower = cleaned.lower()
        for idx, (existing_name, _existing_val) in enumerate(self.headers):
            if existing_name.lower() == lower:
                self.headers[idx] = (cleaned, val)
                return
        self.headers.append((cleaned, val))

    def remove_header(self, name: str) -> bool:
        """Remove a header case-insensitively. Returns True if removed."""
        lower = name.strip().lower()
        kept = [(k, v) for k, v in self.headers if k.lower() != lower]
        removed = len(kept) != len(self.headers)
        self.headers = kept
        return removed

    def clear(self) -> None:
        """Reset the draft back to an empty GET request."""
        self.method = "GET"
        self.url = ""
        self.headers = []
        self.body = RequestBody()


@dataclass(frozen=True)
class CommandSpec:
    """Command specification for help and prompt autocomplete."""

    name: str
    aliases: tuple[str, ...]
    usage: str
    description: str


COMMANDS: tuple[CommandSpec, ...] = (
    CommandSpec("send", ("go",), "send", "Send the current draft request (or Ctrl+Enter)"),
    CommandSpec("method", ("m",), "method <METHOD>", "Set HTTP method (GET, POST, PUT, ...)"),
    CommandSpec("url", ("u",), "url <URL_OR_PATH>", "Set request URL or relative path"),
    CommandSpec(
        "header",
        ("h",),
        "header <Name: Value>",
        "Add or update a header (fuzzy IANA + value autocomplete)",
    ),
    CommandSpec("unheader", ("rmh",), "unheader <Name>", "Remove a header from the draft"),
    CommandSpec("json", (), "json [payload]", "Set JSON body inline or open multiline editor"),
    CommandSpec("form", (), "form [a=1&b=2]", "Set Form URL-Encoded body or open editor"),
    CommandSpec("raw", (), "raw [text]", "Set Raw Text body or open editor"),
    CommandSpec("body", (), "body [edit|clear]", "Open multiline body editor or clear body"),
    CommandSpec(
        "file",
        (),
        "file [path]",
        "Attach multipart file (Tab autocompletes paths; blank opens picker)",
    ),
    CommandSpec(
        "binary",
        (),
        "binary [path]",
        "Set binary payload (Tab autocompletes paths; blank opens picker)",
    ),
    CommandSpec("curl", (), "curl", "Toggle draft preview between Raw HTTP and curl"),
    CommandSpec(
        "format",
        ("fmt",),
        "format [pretty|raw]",
        "Toggle or set bubble output format (pretty/raw)",
    ),
    CommandSpec("clear", ("reset",), "clear", "Reset current request draft"),
    CommandSpec(
        "state",
        ("cookies",),
        "state [cookies|headers|snapshots]",
        "Open Session State, Cookies & Snapshots drawer (Ctrl+S)",
    ),
    CommandSpec("search", (), "search", "Search current or saved sessions (Ctrl+F)"),
    CommandSpec(
        "export",
        (),
        "export [md|http|jsonl|replay]",
        "Export session or replay requests (Ctrl+E)",
    ),
    CommandSpec(
        "autosave",
        ("save",),
        "autosave [pause|resume]",
        "Toggle, pause, or resume automatic session saving",
    ),
    CommandSpec(
        "theme",
        ("colorscheme",),
        "theme",
        "Open theme picker with live preview",
    ),
    CommandSpec("help", ("?",), "help", "Open command reference and shortcuts"),
    CommandSpec("keys", ("shortcuts", "bindings"), "keys", "Show all keyboard shortcuts"),
    CommandSpec("quit", ("exit",), "quit", "Quit httpchat (or Ctrl+Q)"),
)

_ALIAS_MAP: dict[str, str] = {}
for _spec in COMMANDS:
    _ALIAS_MAP[_spec.name] = _spec.name
    for _alias in _spec.aliases:
        _ALIAS_MAP[_alias] = _spec.name

_STATE_TARGETS: dict[str, str] = {
    "cookies": "cookies",
    "cookie": "cookies",
    "headers": "hdrs",
    "header": "hdrs",
    "vars": "hdrs",
    "snapshots": "snapshots",
    "snapshot": "snapshots",
}

_EXPORT_TARGETS: tuple[str, ...] = ("md", "http", "jsonl", "replay")

_AUTOSAVE_TARGETS: dict[str, str] = {
    "pause": "pause",
    "off": "pause",
    "stop": "pause",
    "resume": "resume",
    "on": "resume",
    "start": "resume",
}

_FORMAT_TARGETS: dict[str, str] = {
    "pretty": "pretty",
    "raw": "raw",
}


@dataclass(frozen=True)
class CommandResult:
    """Outcome of executing a single command prompt line."""

    kind: CommandKind
    message: str = ""
    file_mode: Literal["multipart", "binary"] = "multipart"
    initial_body_mode: BodyMode | None = None
    help_tab: Literal["commands", "shortcuts"] = "commands"
    subtarget: str = ""


@dataclass(frozen=True)
class PromptSuggestion:
    """Single autocomplete suggestion for the command prompt."""

    insert_text: str
    display: str
    description: str


def _parse_method_shorthand(line: str) -> tuple[str, str, str] | None:
    parts = line.split(None, 2)
    if len(parts) < 2:
        return None
    candidate_method = parts[0].upper()
    if candidate_method not in HTTP_METHOD_LIST:
        return None
    url = parts[1].strip()
    inline_body = parts[2].strip() if len(parts) == 3 else ""
    return candidate_method, url, inline_body


def execute_prompt_command(raw_line: str, draft: RequestDraft) -> CommandResult:
    """Parse and apply one prompt command or HTTP shorthand onto a RequestDraft."""
    line = raw_line.strip()
    if not line:
        return CommandResult(kind="noop", message="Type send or press Ctrl+Enter to send.")

    shorthand = _parse_method_shorthand(line)
    if shorthand is not None:
        method, url, inline_body = shorthand
        draft.method = method
        draft.url = url
        if inline_body:
            if inline_body.startswith(("{", "[")):
                draft.body = RequestBody(mode=BodyMode.JSON, content=inline_body)
            else:
                draft.body = RequestBody(mode=BodyMode.RAW, content=inline_body)
        elif method in {"GET", "HEAD"}:
            draft.body = RequestBody(mode=BodyMode.NONE)
        return CommandResult(
            kind="draft_updated",
            message=f"Draft set to {draft.method} {draft.url}",
        )

    if line.startswith(("http://", "https://", "/")) and not any(ch.isspace() for ch in line):
        draft.url = line
        return CommandResult(kind="draft_updated", message=f"URL set to {draft.url}")

    parts = line.split(None, 1)
    cmd_token = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    canonical = _ALIAS_MAP.get(cmd_token)

    if canonical is None:
        return CommandResult(
            kind="error",
            message=(
                f"Unknown command '{cmd_token}'. Type help for commands, "
                "or use `METHOD /path` shorthand."
            ),
        )

    if canonical == "send":
        return CommandResult(kind="send")

    if canonical == "method":
        if not arg:
            return CommandResult(kind="error", message="Usage: method GET|POST|PUT|PATCH|DELETE")
        method = arg.split()[0].upper()
        if method not in HTTP_METHOD_LIST:
            return CommandResult(
                kind="error",
                message=(
                    f"Unsupported method '{method}'. "
                    f"Expected one of: {', '.join(HTTP_METHOD_LIST)}."
                ),
            )
        draft.method = method
        return CommandResult(kind="draft_updated", message=f"Method set to {method}")

    if canonical == "url":
        if not arg:
            return CommandResult(kind="error", message="Usage: url https://api.example.com/path")
        draft.url = arg
        return CommandResult(kind="draft_updated", message=f"URL set to {arg}")

    if canonical == "header":
        if ":" not in arg:
            return CommandResult(kind="error", message="Usage: header Name: Value")
        name, val = arg.split(":", 1)
        if not name.strip():
            return CommandResult(kind="error", message="Header name cannot be empty.")
        draft.set_header(name, val)
        return CommandResult(kind="draft_updated", message=f"Set header {name.strip()}")

    if canonical == "unheader":
        if not arg:
            return CommandResult(kind="error", message="Usage: unheader Header-Name")
        if draft.remove_header(arg):
            return CommandResult(kind="draft_updated", message=f"Removed header {arg}")
        return CommandResult(kind="error", message=f"Header '{arg}' is not in the draft.")

    if canonical == "json":
        if not arg:
            return CommandResult(
                kind="open_body_editor",
                initial_body_mode=BodyMode.JSON,
            )
        draft.body = RequestBody(mode=BodyMode.JSON, content=arg)
        return CommandResult(kind="draft_updated", message="Updated JSON body")

    if canonical == "form":
        if not arg:
            return CommandResult(
                kind="open_body_editor",
                initial_body_mode=BodyMode.FORM,
            )
        draft.body = RequestBody(mode=BodyMode.FORM, content=arg)
        return CommandResult(kind="draft_updated", message="Updated Form URL-Encoded body")

    if canonical == "raw":
        if not arg:
            return CommandResult(
                kind="open_body_editor",
                initial_body_mode=BodyMode.RAW,
            )
        draft.body = RequestBody(mode=BodyMode.RAW, content=arg)
        return CommandResult(kind="draft_updated", message="Updated Raw body")

    if canonical == "body":
        if arg.lower() == "clear":
            draft.body = RequestBody(mode=BodyMode.NONE)
            return CommandResult(kind="draft_updated", message="Cleared request body")
        return CommandResult(kind="open_body_editor")

    if canonical == "file":
        if not arg:
            return CommandResult(
                kind="open_file_picker",
                file_mode="multipart",
            )
        path = Path(arg).expanduser()
        guessed, _ = mimetypes.guess_type(path.name)
        existing_parts = list(draft.body.parts) if draft.body.mode == BodyMode.MULTIPART else []
        existing_parts.append(
            MultipartPart(
                field_name="file",
                file_path=str(path),
                filename=path.name,
                content_type=guessed or "application/octet-stream",
            )
        )
        draft.body = RequestBody(mode=BodyMode.MULTIPART, parts=existing_parts)
        return CommandResult(kind="draft_updated", message=f"Attached multipart file: {path.name}")

    if canonical == "binary":
        if not arg:
            return CommandResult(
                kind="open_file_picker",
                file_mode="binary",
            )
        path = Path(arg).expanduser()
        draft.body = RequestBody(mode=BodyMode.BINARY, file_path=str(path))
        return CommandResult(kind="draft_updated", message=f"Set binary payload: {path.name}")

    if canonical == "clear":
        draft.clear()
        return CommandResult(kind="draft_updated", message="Cleared request draft")

    if canonical == "curl":
        return CommandResult(kind="toggle_preview_format")

    if canonical == "format":
        if not arg:
            return CommandResult(kind="toggle_output_format", subtarget="toggle")
        fmt_target = _FORMAT_TARGETS.get(arg.lower())
        if fmt_target is None:
            return CommandResult(kind="error", message="Usage: format [pretty|raw]")
        return CommandResult(kind="toggle_output_format", subtarget=fmt_target)

    if canonical == "state":
        sub = _STATE_TARGETS.get(arg.lower(), "cookies") if arg else "cookies"
        return CommandResult(kind="open_state", subtarget=sub)

    if canonical == "search":
        return CommandResult(kind="open_search")

    if canonical == "export":
        sub = arg.lower() if arg.lower() in _EXPORT_TARGETS else ""
        return CommandResult(kind="open_export", subtarget=sub)

    if canonical == "autosave":
        if not arg:
            return CommandResult(kind="toggle_autosave", subtarget="toggle")
        action_target = _AUTOSAVE_TARGETS.get(arg.lower())
        if action_target is None:
            return CommandResult(kind="error", message="Usage: autosave [pause|resume]")
        return CommandResult(kind="toggle_autosave", subtarget=action_target)

    if canonical == "theme":
        if not arg:
            return CommandResult(kind="set_theme", subtarget="")
        resolved = resolve_theme_name(arg)
        if resolved is None:
            return CommandResult(
                kind="error",
                message=f"Unknown theme '{arg}'. Available: {', '.join(THEME_NAMES)}",
            )
        return CommandResult(kind="set_theme", subtarget=resolved)

    if canonical == "help":
        return CommandResult(kind="open_help", help_tab="commands")

    if canonical == "keys":
        return CommandResult(kind="open_help", help_tab="shortcuts")

    if canonical == "quit":
        return CommandResult(kind="quit")

    return CommandResult(kind="error", message=f"Unhandled command: {canonical}")


def _suggest_paths(cmd_raw: str, arg_raw: str, limit: int = 8) -> list[PromptSuggestion]:
    """Suggest filesystem directories and files for file and binary."""
    typed = arg_raw.strip()
    if not typed:
        scan_dir = Path.cwd()
        dir_prefix = ""
        name_prefix = ""
    elif typed == "~":
        scan_dir = Path.home()
        dir_prefix = "~/"
        name_prefix = ""
    elif "/" in typed:
        idx = typed.rfind("/")
        dir_prefix = typed[: idx + 1]
        name_prefix = typed[idx + 1 :]
        scan_dir = Path(dir_prefix).expanduser()
    else:
        scan_dir = Path.cwd()
        dir_prefix = ""
        name_prefix = typed

    try:
        if not scan_dir.is_dir():
            return []
        entries = list(scan_dir.iterdir())
    except OSError:
        return []

    show_hidden = name_prefix.startswith(".")
    q_lower = name_prefix.lower()

    matched: list[tuple[int, bool, str, PromptSuggestion]] = []
    for entry in entries:
        name = entry.name
        if not show_hidden and name.startswith("."):
            continue
        n_lower = name.lower()
        if q_lower:
            if n_lower.startswith(q_lower):
                rank = 0
            elif q_lower in n_lower:
                rank = 1
            else:
                continue
        else:
            rank = 0

        try:
            is_dir = entry.is_dir()
        except OSError:
            continue

        if is_dir:
            display = f"{name}/"
            insert = f"{cmd_raw} {dir_prefix}{name}/"
            desc = "directory"
        else:
            display = name
            insert = f"{cmd_raw} {dir_prefix}{name}"
            try:
                size = entry.stat().st_size
                size_str = format_bytes(size)
            except OSError:
                size_str = "?"
            mime, _ = mimetypes.guess_type(name)
            desc = f"{size_str} · {mime or 'binary'}"

        matched.append(
            (
                rank,
                not is_dir,
                n_lower,
                PromptSuggestion(insert_text=insert, display=display, description=desc),
            )
        )

    matched.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in matched[:limit]]


def suggest_prompt_completions(
    raw_input: str,
    draft: RequestDraft,
    limit: int = 8,
    recent_urls: Sequence[str] | None = None,
) -> list[PromptSuggestion]:
    """Return context-aware autocomplete suggestions for the command prompt."""
    stripped = raw_input.lstrip()
    if not stripped or stripped.startswith(("http://", "https://", "/")):
        return []

    # 1. Typing the command name itself
    if " " not in stripped:
        q = stripped.lower()
        scored: list[tuple[int, PromptSuggestion]] = []
        for spec in COMMANDS:
            names = (spec.name, *spec.aliases)
            best = 0
            for candidate in names:
                if candidate == q:
                    best = max(best, 1000)
                elif candidate.startswith(q):
                    best = max(best, 500 - len(candidate))
                elif q in candidate:
                    best = max(best, 200)
            if best > 0:
                needs_arg = " " if spec.usage != spec.name else ""
                scored.append(
                    (
                        best,
                        PromptSuggestion(
                            insert_text=f"{spec.name}{needs_arg}",
                            display=spec.usage,
                            description=spec.description,
                        ),
                    )
                )
        scored.sort(key=lambda item: (-item[0], item[1].insert_text))
        return [s for _score, s in scored[:limit]]

    cmd_raw, arg_raw = stripped.split(" ", 1)
    canonical = _ALIAS_MAP.get(cmd_raw.lower())

    # 2. header <Name>: <Value>
    if canonical == "header":
        if ":" in arg_raw:
            hname, val_part = arg_raw.split(":", 1)
            hname_clean = hname.strip()
            matches = suggest_header_values(hname_clean, val_part.lstrip(), limit=limit)
            return [
                PromptSuggestion(
                    insert_text=f"{cmd_raw} {hname_clean}: {m.text}",
                    display=f"{hname_clean}: {m.text}",
                    description=m.description,
                )
                for m in matches
            ]
        matches = suggest_header_names(arg_raw.strip(), limit=limit)
        return [
            PromptSuggestion(
                insert_text=f"{cmd_raw} {m.text}: ",
                display=m.text,
                description=m.description,
            )
            for m in matches
        ]

    # 3. method <METHOD>
    if canonical == "method":
        q = arg_raw.strip().upper()
        return [
            PromptSuggestion(
                insert_text=f"{cmd_raw} {m}",
                display=m,
                description=f"Set HTTP method to {m}",
            )
            for m in HTTP_METHOD_LIST
            if not q or m.startswith(q)
        ][:limit]

    # 4. unheader <Header>
    if canonical == "unheader":
        q = arg_raw.strip().lower()
        return [
            PromptSuggestion(
                insert_text=f"{cmd_raw} {name}",
                display=name,
                description=f"Remove header ({val})",
            )
            for name, val in draft.headers
            if not q or q in name.lower()
        ][:limit]

    # 5. file & binary -> live filesystem path completion
    if canonical in {"file", "binary"}:
        return _suggest_paths(cmd_raw, arg_raw, limit=limit)

    # 6. body subcommands
    if canonical == "body":
        q = arg_raw.strip().lower()
        opts = (
            ("edit", "Open multiline body editor"),
            ("clear", "Clear current request body"),
        )
        return [
            PromptSuggestion(insert_text=f"{cmd_raw} {name}", display=name, description=desc)
            for name, desc in opts
            if not q or name.startswith(q)
        ]

    # 7. state tabs
    if canonical == "state":
        q = arg_raw.strip().lower()
        tabs = (
            ("cookies", "Manage session cookies"),
            ("headers", "Manage persistent headers & variables"),
            ("snapshots", "Save or restore named snapshots"),
        )
        return [
            PromptSuggestion(insert_text=f"{cmd_raw} {name}", display=name, description=desc)
            for name, desc in tabs
            if not q or name.startswith(q)
        ]

    # 8. export formats
    if canonical == "export":
        q = arg_raw.strip().lower()
        fmts = (
            ("md", "Export session as Markdown report"),
            ("http", "Export requests as .http file"),
            ("jsonl", "Export replayable JSONL transcript"),
            ("replay", "Replay recorded requests sequentially"),
        )
        return [
            PromptSuggestion(insert_text=f"{cmd_raw} {name}", display=name, description=desc)
            for name, desc in fmts
            if not q or name.startswith(q)
        ]

    # 9. autosave pause | resume
    if canonical == "autosave":
        q = arg_raw.strip().lower()
        actions = (
            ("pause", "Pause automatic session saving"),
            ("resume", "Resume automatic session saving"),
        )
        return [
            PromptSuggestion(insert_text=f"{cmd_raw} {name}", display=name, description=desc)
            for name, desc in actions
            if not q or name.startswith(q)
        ]

    # 10. format pretty | raw
    if canonical == "format":
        q = arg_raw.strip().lower()
        modes = (
            ("pretty", "Format and syntax-highlight bubble bodies"),
            ("raw", "Show exact unformatted wire bodies"),
        )
        return [
            PromptSuggestion(insert_text=f"{cmd_raw} {name}", display=name, description=desc)
            for name, desc in modes
            if not q or name.startswith(q)
        ]

    # 11. url recent session URLs
    if canonical == "url" and recent_urls:
        q = arg_raw.strip().lower()
        seen: list[str] = []
        for u in reversed(recent_urls):
            if u not in seen and (not q or q in u.lower()):
                seen.append(u)
        return [
            PromptSuggestion(
                insert_text=f"{cmd_raw} {u}",
                display=u,
                description="Recent URL from this session",
            )
            for u in seen[:limit]
        ]

    return []
