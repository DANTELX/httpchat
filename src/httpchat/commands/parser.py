"""Command prompt parser, RequestDraft model, and context-aware completions."""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from httpchat.autocomplete import suggest_header_names, suggest_header_values
from httpchat.models import BodyMode, MultipartPart, RequestBody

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
    "toggle_gui",
    "toggle_preview_format",
    "help",
    "noop",
    "error",
]


class RequestDraft(BaseModel):
    """Mutable HTTP request draft built incrementally from prompt commands or form inputs."""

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
    """Slash-command specification for help and prompt autocomplete."""

    name: str
    aliases: tuple[str, ...]
    usage: str
    description: str


SLASH_COMMANDS: tuple[CommandSpec, ...] = (
    CommandSpec("/send", ("/go",), "/send", "Send the current draft request (or Ctrl+Enter)"),
    CommandSpec("/method", ("/m",), "/method <METHOD>", "Set HTTP method (GET, POST, PUT, ...)"),
    CommandSpec("/url", ("/u",), "/url <URL_OR_PATH>", "Set request URL or relative path"),
    CommandSpec(
        "/header",
        ("/h",),
        "/header <Name: Value>",
        "Add or update a header (fuzzy IANA + value autocomplete)",
    ),
    CommandSpec("/unheader", ("/rmh",), "/unheader <Name>", "Remove a header from the draft"),
    CommandSpec("/json", (), "/json [payload]", "Set JSON body inline or open multiline editor"),
    CommandSpec("/form", (), "/form [a=1&b=2]", "Set Form URL-Encoded body"),
    CommandSpec("/raw", (), "/raw [text]", "Set Raw Text body"),
    CommandSpec("/body", (), "/body [clear]", "Open multiline body editor or clear body"),
    CommandSpec(
        "/file",
        (),
        "/file [path]",
        "Attach a file for multipart upload (opens picker if omitted)",
    ),
    CommandSpec(
        "/binary",
        (),
        "/binary [path]",
        "Set binary file payload (opens picker if omitted)",
    ),
    CommandSpec("/curl", (), "/curl", "Toggle draft preview between Raw HTTP and curl"),
    CommandSpec("/clear", ("/reset",), "/clear", "Reset current request draft"),
    CommandSpec("/gui", ("/composer",), "/gui", "Toggle between Command Prompt and Form Composer"),
    CommandSpec("/state", ("/cookies",), "/state", "Open Session State & Cookie drawer (Ctrl+S)"),
    CommandSpec("/search", (), "/search", "Search session history (Ctrl+F)"),
    CommandSpec("/export", (), "/export", "Export or replay session (Ctrl+E)"),
    CommandSpec("/help", ("/?",), "/help", "Show available prompt commands"),
)

_ALIAS_MAP: dict[str, str] = {}
for _spec in SLASH_COMMANDS:
    _ALIAS_MAP[_spec.name] = _spec.name
    for _alias in _spec.aliases:
        _ALIAS_MAP[_alias] = _spec.name


@dataclass(frozen=True)
class CommandResult:
    """Outcome of executing a single command prompt line."""

    kind: CommandKind
    message: str = ""
    file_mode: Literal["multipart", "binary"] = "multipart"
    initial_body_mode: BodyMode | None = None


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
        return CommandResult(kind="noop", message="Type /send or press Ctrl+Enter to send.")

    # Direct HTTP shorthand: e.g. `POST /login {"user":"alice"}` or `GET /users`
    if not line.startswith("/"):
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
            return CommandResult(
                kind="draft_updated",
                message=f"Draft set to {draft.method} {draft.url}",
            )

        if line.startswith(("http://", "https://")) and not any(ch.isspace() for ch in line):
            draft.url = line
            return CommandResult(kind="draft_updated", message=f"URL set to {draft.url}")

        return CommandResult(
            kind="error",
            message=(
                "Expected a /command (e.g. /header, /json, /send) or "
                "`METHOD /path` shorthand. Try /help."
            ),
        )

    parts = line.split(None, 1)
    cmd_token = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    canonical = _ALIAS_MAP.get(cmd_token)

    if canonical is None:
        return CommandResult(
            kind="error",
            message=(
                f"Unknown command '{cmd_token}'. Type /help for commands, "
                f"or use `/url {line}` to set a path."
            ),
        )

    if canonical == "/send":
        return CommandResult(kind="send")

    if canonical == "/method":
        if not arg:
            return CommandResult(kind="error", message="Usage: /method GET|POST|PUT|PATCH|DELETE")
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

    if canonical == "/url":
        if not arg:
            return CommandResult(kind="error", message="Usage: /url https://api.example.com/path")
        draft.url = arg
        return CommandResult(kind="draft_updated", message=f"URL set to {arg}")

    if canonical == "/header":
        if ":" not in arg:
            return CommandResult(kind="error", message="Usage: /header Name: Value")
        name, val = arg.split(":", 1)
        if not name.strip():
            return CommandResult(kind="error", message="Header name cannot be empty.")
        draft.set_header(name, val)
        return CommandResult(kind="draft_updated", message=f"Set header {name.strip()}")

    if canonical == "/unheader":
        if not arg:
            return CommandResult(kind="error", message="Usage: /unheader Header-Name")
        if draft.remove_header(arg):
            return CommandResult(kind="draft_updated", message=f"Removed header {arg}")
        return CommandResult(kind="error", message=f"Header '{arg}' is not in the draft.")

    if canonical == "/json":
        if not arg:
            return CommandResult(
                kind="open_body_editor",
                initial_body_mode=BodyMode.JSON,
                message="Opened multiline JSON body editor",
            )
        draft.body = RequestBody(mode=BodyMode.JSON, content=arg)
        return CommandResult(kind="draft_updated", message="Updated JSON body")

    if canonical == "/form":
        if not arg:
            return CommandResult(
                kind="open_body_editor",
                initial_body_mode=BodyMode.FORM,
                message="Opened multiline Form body editor",
            )
        draft.body = RequestBody(mode=BodyMode.FORM, content=arg)
        return CommandResult(kind="draft_updated", message="Updated Form URL-Encoded body")

    if canonical == "/raw":
        if not arg:
            return CommandResult(
                kind="open_body_editor",
                initial_body_mode=BodyMode.RAW,
                message="Opened multiline Raw body editor",
            )
        draft.body = RequestBody(mode=BodyMode.RAW, content=arg)
        return CommandResult(kind="draft_updated", message="Updated Raw body")

    if canonical == "/body":
        if arg.lower() == "clear":
            draft.body = RequestBody(mode=BodyMode.NONE)
            return CommandResult(kind="draft_updated", message="Cleared request body")
        return CommandResult(kind="open_body_editor", message="Opened multiline body editor")

    if canonical == "/file":
        if not arg:
            return CommandResult(
                kind="open_file_picker",
                file_mode="multipart",
                message="Select file to attach to multipart body",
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

    if canonical == "/binary":
        if not arg:
            return CommandResult(
                kind="open_file_picker",
                file_mode="binary",
                message="Select binary file payload",
            )
        path = Path(arg).expanduser()
        draft.body = RequestBody(mode=BodyMode.BINARY, file_path=str(path))
        return CommandResult(kind="draft_updated", message=f"Set binary payload: {path.name}")

    if canonical == "/clear":
        draft.clear()
        return CommandResult(kind="draft_updated", message="Cleared request draft")

    if canonical == "/curl":
        return CommandResult(kind="toggle_preview_format")

    if canonical == "/gui":
        return CommandResult(kind="toggle_gui")

    if canonical == "/state":
        return CommandResult(kind="open_state")

    if canonical == "/search":
        return CommandResult(kind="open_search")

    if canonical == "/export":
        return CommandResult(kind="open_export")

    if canonical == "/help":
        summary = "Commands: " + "  ".join(spec.usage for spec in SLASH_COMMANDS[:10])
        return CommandResult(kind="help", message=summary)

    return CommandResult(kind="error", message=f"Unhandled command: {canonical}")


def suggest_prompt_completions(
    raw_input: str,
    draft: RequestDraft,
    limit: int = 6,
) -> list[PromptSuggestion]:
    """Return context-aware autocomplete suggestions for the command prompt."""
    if not raw_input.startswith("/"):
        return []

    # 1. Still typing the command name itself
    if " " not in raw_input:
        q = raw_input.lower()
        scored: list[tuple[int, PromptSuggestion]] = []
        for spec in SLASH_COMMANDS:
            names = (spec.name, *spec.aliases)
            best = 0
            for candidate in names:
                if candidate == q:
                    best = max(best, 1000)
                elif candidate.startswith(q):
                    best = max(best, 500 - len(candidate))
                elif q.lstrip("/") in candidate:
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

    cmd_raw, arg_raw = raw_input.split(" ", 1)
    canonical = _ALIAS_MAP.get(cmd_raw.lower())

    # 2. /header <Name>: <Value>
    if canonical == "/header":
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

    # 3. /method <METHOD>
    if canonical == "/method":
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

    # 4. /unheader <Header>
    if canonical == "/unheader":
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

    return []
