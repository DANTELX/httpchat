# `AGENTS.md` — Repository Guide for `httpchat`

Guidance for AI coding agents and contributors working in `httpchat`.

---

## Overview & Stack

- **What it is:** A minimalist, terminal-native conversational CLI HTTP client (`httpchat`) where requests and responses appear as chat bubbles while a command prompt constructs raw HTTP requests step-by-step.
- **Language & packaging:** Python `>=3.11`, `setuptools` `src/` layout ([pyproject.toml](pyproject.toml)).
- **Core dependencies:** `textual>=1.0.0`, `httpx>=0.27.0`, `pydantic>=2.7.0`.
- **Dev tooling:** `pytest>=8.0.0`, `pytest-asyncio>=0.23.0` (`asyncio_mode = "auto"`), and `ruff>=0.6.0` (`line-length = 100`, `target-version = "py311"`, lint rules `E, F, I, UP, B, SIM`).

---

## Repository Map

```text
src/httpchat/
├── cli.py                   # Entry point (--demo, --session, --export, --replay)
├── config.py                # Scalable TOML config schema, dotted-key helpers & 0600 ConfigStore
├── models.py                # Pydantic v2 schemas (requests, responses, cookies, transcripts, snapshots)
├── themes.py                # Centralized contrast-audited ColorScheme registry & CSS variable tokens
├── commands/
│   └── parser.py            # Prompt command parser, RequestDraft model, COMMANDS & completions
├── autocomplete/
│   ├── headers_db.py        # 48+ IANA request headers and context-aware value suggestions
│   └── fuzzy.py             # Subsequence fuzzy matcher and ranking
├── validator/
│   └── engine.py            # Pre-flight validation (URL, RFC 7230 headers, CRLF guard, JSON, files)
├── http_engine/
│   ├── client.py            # Async httpx wrapper, response timing, binary/attachment detection
│   ├── raw_http.py          # HTTP/1.1 wire serializer, {{var}} interpolation, multipart builder
│   └── curl_export.py       # curl generator with secret masking by default
├── session/
│   ├── state.py             # Cookies, persistent headers, {{variables}}, auth carry-over detection
│   ├── storage.py           # 0700/0600 JSONL transcript & snapshot persistence
│   ├── search.py            # In-session and cross-session fuzzy transcript search
│   └── exporter.py          # Markdown / .http / JSONL exporters and sequential replay
├── demo/
│   └── server.py            # Stdlib ThreadingHTTPServer for offline walkthroughs (--demo)
└── ui/
    ├── app.py               # HttpChatApp (Screen orchestration, bindings, theme/config wiring, workers)
    ├── app.tcss             # Theme-variable-driven minimalist Textual stylesheet (no raw hexes)
    ├── formatting.py        # Stdlib body pretty-printing (JSON/HTML/XML/form) & Rich Syntax highlighting
    ├── widgets/
    │   ├── status_bar.py    # Top StatusBar (with auto-save indicator) & quiet 4-item KeyBar
    │   ├── chat_viewport.py # Minimal empty banner & scrollable ChatViewport
    │   ├── bubble.py        # RequestBubble (right-aligned) & ResponseBubble (left-aligned)
    │   ├── composer.py      # > command prompt, history, live Raw HTTP/curl draft preview strip
    │   └── autocomplete_popup.py # Column-aligned Tab/Up/Down autocomplete popup
    └── modals/
        ├── help_modal.py    # help (Commands) & keys (Shortcuts) tabbed modal
        ├── state_drawer.py  # Ctrl+S Cookies, Persistent Headers/Vars & Snapshots modal
        ├── body_editor.py   # Multiline JSON / Form / Raw body editor
        ├── file_picker.py   # Ctrl+O DirectoryTree modal for multipart/binary/save paths
        ├── search_modal.py  # Ctrl+F fuzzy session search modal
        ├── export_modal.py  # Ctrl+E Markdown/.http/JSONL export & Replay modal
        ├── inspect_modal.py # Wire/curl inspector (i) and bubble unified diff (v)
        └── theme_modal.py   # theme interactive picker with live preview & palette sample

tests/                       # Unit, storage-permission, demo-server, and headless Pilot TUI tests
scripts/generate_screenshots.py # Reproduces docs/screenshots/*.svg cleanly against DemoServer
docs/screenshots/            # welcome.svg, chat_main.svg, raw_preview.svg, state_drawer.svg, help_modal.svg
.github/workflows/ci.yml     # CI matrix (Python 3.11, 3.12, 3.13): ruff check, ruff format --check, pytest -v
```

---

## UI & Design Principles

- **Terminal-native minimalism:** Avoid heavy GUI chrome (oversized buttons, nested bordered boxes, ASCII art clutter, noisy keybind footers). Keep interfaces clean, quiet, and hairline-separated.
- **Prompt-first composer:** The bottom `>` prompt updates a live **Raw HTTP/1.1** (or `curl`) draft strip above it via prompt commands (`method`, `header`, `json`, `file`, `format`, `theme`, `send`, `help`, `keys`, `autosave`) or HTTP shorthands (`POST /login {"user":"alice"}`, `/path`).
- **Chat layout symmetry:**
  - Outgoing `RequestBubble`: right-aligned in the viewport, text right-aligned (`text-align: right`) flush against its right accent bar (`$hc-accent`).
  - Incoming `ResponseBubble`: left-aligned, status-color-coded left bar (`$hc-success` `2xx`, `$hc-accent` `3xx`, `$hc-warning` `4xx`, `$hc-error` `5xx`/error), auto-collapsed at `>15` lines or `>2 KB`.
- **Centralized, contrast-audited colorschemes:** Define all palettes in [themes.py](src/httpchat/themes.py) (WCAG AA >= 4.5:1) and reference only `$hc-*` / Textual theme variables in [app.tcss](src/httpchat/ui/app.tcss) and `active_scheme(self)` in Python widgets/modals. Avoid raw hex literals in `src/httpchat/ui/`, harsh ANSI defaults (`green`, `red`, `cyan`), or double-dimmed text.
- **Quiet context-aware bottom bar & reference modal:** Keep `KeyBar` minimal and context-aware (showing prompt hints, bubble shortcuts, or viewport scroll hints based on focus) and surface complete command/keybinding documentation in `HelpModal`.
- **Keyboard-only parity:** Avoid terminal-ambiguous bindings like `Ctrl+M` (collides with `Enter`) and always provide terminal-safe alternatives alongside `Ctrl+Enter` (e.g., `Ctrl+S` in `BodyEditorModal`, `Ctrl+T` for mode/mask toggles).
- **Transparent auto-save:** Top `StatusBar` shows `auto-save` / `auto-save paused` (enabled by default), controlled via `autosave [pause|resume]`.

---

## Common Extension Patterns

### Adding a Prompt Command
1. Add the `CommandKind` literal value, `CommandSpec` entry in `COMMANDS`, execution branch in `execute_prompt_command()`, and completions in `suggest_prompt_completions()` inside [src/httpchat/commands/parser.py](src/httpchat/commands/parser.py). (`HelpModal` renders `COMMANDS` dynamically.)
2. If the command triggers app/modal behavior (beyond updating `RequestDraft`), include its `CommandKind` in the delegated set in `Composer._on_prompt_submitted()` inside [src/httpchat/ui/widgets/composer.py](src/httpchat/ui/widgets/composer.py) and handle it in `HttpChatApp._on_command_action_requested()` inside [src/httpchat/ui/app.py](src/httpchat/ui/app.py).
3. Add parser tests in [tests/test_commands.py](tests/test_commands.py), TUI Pilot tests in [tests/test_tui.py](tests/test_tui.py), and document it in [README.md](README.md).

### Updating Visuals or Screenshots
- Run `.venv/bin/python scripts/generate_screenshots.py` after any TUI visual/layout/text change to keep `docs/screenshots/*.svg` synchronized with the live application.

---

## Important Invariants & Gotchas

- **Vertical stacking instead of sibling `dock: bottom`:** `Screen` uses `layout: vertical` (`StatusBar` `auto` → `#chat-viewport` `1fr` → `Composer` `auto` → `KeyBar` `auto`). Never `dock: bottom` sibling bars together or they will overlap.
- **Textual CSS border height:** Never combine `height: 1` with `border-top` or `border-bottom` in [app.tcss](src/httpchat/ui/app.tcss); borders consume row height and crush content to zero. Use `height: auto`.
- **Modal keybinding isolation:** `HttpChatApp.check_action()` disables app-level `priority=True` bindings (except `quit`) whenever a `ModalScreen` is active so modal `Esc`/`Tab`/digit shortcuts are never intercepted.
- **Rich markup safety:** Keep `markup=False` on widgets rendering untrusted HTTP headers, bodies, filenames, or command feedback. Always escape dynamic strings with `rich.markup.escape()` before inserting into markup-enabled `Static` widgets.
- **Security, masking & binary isolation:**
  - Mask sensitive headers (`Authorization`, `Cookie`, `Set-Cookie`, `Proxy-Authorization`, `X-Api-Key`, `X-Auth-Token`) by default in `curl` exports, raw inspection, and file exports.
  - Gate all automatic JSONL persistence calls (`append_state`, `append_message`, `update_file_info`) behind `HttpChatApp.autosave`.
  - Keep `0700` directory and `0600` file permissions on POSIX session/snapshot paths, and keep downloaded binary payloads out of JSONL transcripts.
- **Test config isolation:** [tests/conftest.py](tests/conftest.py) automatically redirects `HTTPCHAT_CONFIG_DIR` to `tmp_path` for every pytest test so developer `~/.config/httpchat` files are never touched.

---

## Development & Verification Commands

```bash
# Setup
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Launch interactive offline demo
httpchat --demo

# Quality checks (mirrors .github/workflows/ci.yml)
ruff check .
ruff format --check .
pytest -v

# Regenerate README SVG screenshots
python scripts/generate_screenshots.py
```

---

## Git Conventions

- Branch off `main` using descriptive names (`feat/...`, `fix/...`, `refactor/...`, `docs/...`).
- Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat(scope): ...`, `fix(scope): ...`, `refactor(scope): ...`, `test(scope): ...`, `docs: ...`).
- Keep commits atomic and ensure `ruff check .`, `ruff format --check .`, and `pytest -v` pass before committing or opening a PR. See also [CONTRIBUTING.md](CONTRIBUTING.md).
