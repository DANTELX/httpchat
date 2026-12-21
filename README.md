# `httpchat` — Conversational CLI HTTP Client

[![CI](https://github.com/DANTELX/httpchat/actions/workflows/ci.yml/badge.svg)](https://github.com/DANTELX/httpchat/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code style: Ruff](https://img.shields.io/badge/code%20style-ruff-261230.svg)](https://docs.astral.sh/ruff/)

**`httpchat`** is an interactive Terminal User Interface (TUI) for constructing, validating, sending, and recording raw HTTP requests using a **chat-style conversational workflow**—combining the speed of `curl` with the clarity of a guided inspector.

- **Right-side accent bar (`┃`):** Outgoing HTTP requests right-aligned flush against a cyan bar (method, URL, headers, body size).
- **Left-side status bar (`┃`):** Status-color-coded server responses (`2xx`/`3xx`/`4xx`/`5xx`), latency, formatted & syntax-highlighted JSON/HTML/XML/form bodies (toggleable pretty/raw per bubble with `f` or globally with `format`), auto-collapsed long payloads, and inline binary file actions (`s save  d discard`).
- **Terminal-native command prompt:** Clean **`>`** CLI prompt with a live Raw HTTP / `curl` draft strip above it, step-by-step commands (`header`, `json`, `file`, `state`, `help`, `keys`, `send`), command history (`Up`/`Down`), and column-aligned fuzzy autocomplete (`Tab`) including filesystem paths.
- **Keyboard-only workflow:** Context-aware bottom `KeyBar`, `Ctrl+Up`/`Ctrl+Down` and `j`/`k` bubble navigation, `Esc` straight back to the prompt, and terminal-safe modal shortcuts (`Ctrl+S`, `Ctrl+T`, `Backspace`).
- **Session auto-save & memory:** Automatic JSONL session saving (pause/resume with `autosave`), editable cookies/headers/variables, one-key auth carry-over (`p pin`), named `0600` snapshots, fuzzy search, masked exports, and replay.

---

## Screenshots

### Welcome Screen & Command Prompt
![Welcome Screen](docs/screenshots/welcome.svg)

### Conversational Viewport, Binary Actions & Live Draft Strip
![Conversational HTTP Chat Viewport](docs/screenshots/chat_main.svg)

### Fuzzy Prompt Autocomplete & Live `curl` Draft (`Ctrl+P`)
![Live curl Draft and Autocomplete](docs/screenshots/raw_preview.svg)

### Minimalist Session State & Cookie Manager (`Ctrl+S`)
![Session State and Cookie Drawer](docs/screenshots/state_drawer.svg)

### Interactive Reference & Shortcuts (`help`, `keys`)
![Help and Shortcuts Reference](docs/screenshots/help_modal.svg)

---

## Quickstart

### 1. Install
```bash
git clone https://github.com/DANTELX/httpchat.git
cd httpchat
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Try the Built-In Offline Demo
No external API required—`--demo` launches an embedded local HTTP server with login/cookies, protected routes, large JSON payloads, and binary PDF downloads:
```bash
httpchat --demo
```

### 3. Connect to Any Target API
```bash
httpchat https://httpbin.org --session debug-session
```

---

## Core Features

| Area | Capabilities |
| --- | --- |
| **Chat-Style HTTP Viewport** | Right-aligned requests, left-aligned status-colored responses, formatted & syntax-highlighted bodies (pretty/raw toggle via `f` or `format`), automatic collapsing (`>8` headers, `>15` lines, or `>2 KB`) with `h` (headers), `b` (body), or `Space`/`Enter` (both) expand/collapse, and a floating `↓` button to jump to the latest bubble when scrolled up |
| **Keyboard-Only Workflow** | Context-aware `KeyBar`, `Ctrl+Up`/`Ctrl+Down` and `j`/`k` bubble navigation, `Esc` back to prompt, `PageUp`/`PageDown` scrolling from prompt, and terminal-safe modal shortcuts (`Ctrl+S`, `Ctrl+T`, `Backspace`) |
| **Terminal Command Prompt** | Minimalist **`>`** prompt with step-by-step commands (`POST /login`, `header`, `json`, `file`, `send`), command history (`Up`/`Down`), and live Raw HTTP / `curl` draft strip |
| **Fuzzy Autocomplete** | 48+ standard IANA request headers with inline descriptions, context-aware value hints (`Content-Type`, `Accept`, `Authorization`, `Cache-Control`), recent URL suggestions, command & subcommand completion, and live filesystem path completion for `file` and `binary` |
| **Pre-Flight Validation** | Real-time checks before sending: URL scheme/host/port, RFC 7230 header names & CRLF injection guard, JSON line/column errors, protocol warnings, file readability |
| **File Uploads & Downloads** | Live filesystem path autocomplete for `file` and `binary`, built-in `DirectoryTree` file picker (`Ctrl+O`), and binary/attachment File Cards with `s save` and `d discard` |
| **Bubble Inspection** | Inspect exact raw wire format & `curl` (`i` with secret-mask toggle), copy as `curl` (`c`), duplicate to composer (`r`), or unified diff two bubbles (`v`) |
| **Session State & Carry-Over** | Toggleable drawer (`Ctrl+S`) for Cookies, Persistent Headers, `{{variables}}`, and named Snapshots; one-key `p pin` for `Set-Cookie` and JSON auth tokens |
| **Auto-Save, Search & Export** | Automatic JSONL session saving (pause/resume with `autosave`), fuzzy in-session & cross-session search (`Ctrl+F`), masked Markdown / `.http` / JSONL exports (`Ctrl+E`), and sequential replay |

---

## Architecture

```mermaid
flowchart LR
    CLI["cli.py (--demo / --export / --replay)"] --> UI["ui/ (Textual App, Bubbles, Composer, Modals)"]
    UI --> VAL["validator/ (URL, Headers, JSON, Protocol)"]
    UI --> AC["autocomplete/ (IANA Headers & Fuzzy Scorer)"]
    UI --> ENG["http_engine/ (Async httpx, Raw HTTP, Multipart, curl)"]
    UI --> SES["session/ (State, 0600 Storage, Search, Export, Replay)"]
    CLI --> DEMO["demo/ (Built-in Local Demo Server)"]
```

- `src/httpchat/models.py` — Pydantic v2 schemas for requests, responses, cookies, file metadata, transcripts, and snapshots.
- `src/httpchat/themes.py` — Centralized contrast-audited colorscheme registry (`default`, `catppuccin-mocha`, `dracula`, `gruvbox-dark`, `nord`, `tokyo-night`) driving Textual CSS variables, Rich markup, and Pygments syntax highlighting.
- `src/httpchat/config.py` — Persistent TOML configuration (`~/.config/httpchat/config.toml`), schema validation with forward compatibility, and dotted-key helpers.
- `src/httpchat/validator/` — Real-time pre-flight validation engine.
- `src/httpchat/http_engine/` — Non-blocking `httpx.AsyncClient` wrapper, HTTP/1.1 wire serializer, multipart payload builder, and `curl` exporter.
- `src/httpchat/autocomplete/` — IANA header catalog, context-aware value hints, and subsequence fuzzy scorer.
- `src/httpchat/session/` — Session state manager, carry-over detector, `0600`-secured JSONL/snapshot persistence, search, exporters, and replay.
- `src/httpchat/commands/` — Interactive prompt parser (`POST /path`, `header`, `json`, `file`, `send`), `RequestDraft`, and prompt autocomplete.
- `src/httpchat/ui/` — Minimalist Textual TUI widgets, stdlib body pretty-printing & Rich syntax highlighting (`formatting.py`), and keyboard-first modal screens (`HelpModal`, `BodyEditorModal`, `FilePickerModal`, `StateDrawerModal`, `SearchModal`, `ExportModal`, `InspectModal`, `DiffModal`).
- `src/httpchat/demo/` — Pure-stdlib local `ThreadingHTTPServer` for offline demos.

---

## Prompt Commands

Build requests incrementally from the **`>`** prompt while watching the **Live Raw HTTP Draft** update after each command:

| Command / Shorthand | Effect |
| --- | --- |
| `POST /login {"user":"alice"}` | Set HTTP method, URL/path, and optional inline JSON body |
| `https://host/path` or `/path` | Set target URL or relative path directly |
| `method <METHOD>` (`m`) | Set HTTP method (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, `OPTIONS`) |
| `url <URL>` (`u`) | Set target URL or relative path (autocompletes recent URLs) |
| `header <Name: Value>` (`h`) | Add or update a header (fuzzy IANA + value autocomplete via `Tab`) |
| `unheader <Name>` (`rmh`) | Remove a header from the draft |
| `json [payload]` | Set inline JSON body, or open multiline `BodyEditorModal` if omitted |
| `form [a=1&b=2]` / `raw [text]` | Set Form URL-Encoded or Raw Text body (or open multiline editor) |
| `body [edit\|clear]` | Open multiline body editor, or clear the current body |
| `file [path]` / `binary [path]` | Attach multipart or binary file (filesystem path autocomplete via `Tab`, or opens `FilePickerModal` if path omitted) |
| `curl` | Toggle the live draft preview between Raw HTTP/1.1 and `curl` |
| `format [pretty\|raw]` (`fmt`) | Toggle or set bubble body output between formatted/highlighted and raw |
| `send` (`go`) | Validate and send the current draft request |
| `clear` (`reset`) | Reset the current request draft |
| `state [cookies\|headers\|snapshots]` | Open State Drawer (`Ctrl+S`), optionally on a specific tab |
| `search` | Open fuzzy transcript search modal (`Ctrl+F`) |
| `export [md\|http\|jsonl\|replay]` | Open Export / Replay modal (`Ctrl+E`), optionally pre-selecting format |
| `autosave [pause\|resume]` (`save`) | Toggle, pause, or resume automatic session saving |
| `theme` (`colorscheme`) | Open interactive theme picker modal with live preview and color palette sample (or `theme <name>` to switch directly) |
| `help` (`?`) | Open interactive command reference modal |
| `keys` (`shortcuts`, `bindings`) | Open keyboard shortcuts reference modal |

---

## Keyboard Shortcuts

| Key | Context | Action |
| --- | --- | --- |
| `Ctrl+Enter` | Anywhere | Validate and send current request |
| `Ctrl+P` | Anywhere | Toggle live draft strip between Raw HTTP/1.1 and `curl` |
| `Ctrl+S` | Anywhere | Open Session State, Cookie & Snapshots drawer |
| `Ctrl+F` | Anywhere | Search current or all saved sessions |
| `Ctrl+E` | Anywhere | Export (Markdown / `.http` / JSONL) or Replay session |
| `Ctrl+O` | Anywhere | Open built-in File Picker to attach a file |
| `Tab` / `Up` / `Down` | Command Prompt | Navigate and accept command, header, value, URL, or file path autocomplete |
| `PageUp` / `PageDown` | Command Prompt | Scroll chat history while staying in the prompt |
| `Ctrl+Up` / `Ctrl+Down` | Anywhere | Jump to bubbles and step up/down (returns to prompt after last bubble) |
| `j` / `k` or `[` / `]` | Focused Bubble | Focus next / previous chat bubble |
| `G` / `End` | Focused Bubble / Viewport | Scroll to the latest bubble at the bottom |
| `h` / `b` | Focused Bubble | Expand or collapse truncated headers (`h`) or body (`b`) independently |
| `f` | Focused Bubble | Toggle pretty (formatted + syntax-highlighted) vs. raw body output |
| `Space` / `Enter` | Focused Bubble | Expand or collapse both truncated headers and body |
| `i` | Focused Bubble | Inspect raw HTTP wire format and `curl` command |
| `c` | Focused Bubble | Copy request as masked `curl` command |
| `r` | Focused Bubble | Duplicate request back into Composer |
| `v` | Focused Bubble | Unified diff against another bubble |
| `p` | Response Bubble | Pin detected `Set-Cookie` / Bearer token to session state |
| `s` / `d` | Binary File Card | Save payload to disk or discard buffer |
| `Esc` | Focused Bubble / State Drawer | Return to command prompt from bubbles, or from State Drawer add-input to table (then close) |
| `Tab` / `Shift+Tab` | Export Modal | Cycle export format (`md`, `http`, `jsonl`, `replay`) |
| `Ctrl+S` / `Ctrl+T` | Body Editor / Export | Apply Body Editor (`Ctrl+S` or `Ctrl+Enter`), cycle mode or toggle secret mask (`Ctrl+T`) |
| `Backspace` / `Ctrl+Up` | File Picker Tree | Navigate up to the parent directory |
| `Ctrl+Q` | Anywhere | Quit `httpchat` |

---

## CLI Usage

```bash
# Launch TUI against built-in local demo server
httpchat --demo

# Start or resume a named session
httpchat https://api.example.com --session auth-debug

# Export a recorded transcript non-interactively (secrets masked by default; pass --unmask to include them)
httpchat --export ~/.config/httpchat/sessions/auth-debug.jsonl --format md --out report.md
httpchat --export ~/.config/httpchat/sessions/auth-debug.jsonl --format http --out requests.http

# Replay a recorded session against a staging host
httpchat https://staging.example.com --replay ~/.config/httpchat/sessions/auth-debug.jsonl
```

---

## Configuration & Themes

`httpchat` persists preferences in `~/.config/httpchat/config.toml` (override directory via `HTTPCHAT_CONFIG_DIR`). Run `theme` (or `colorscheme`) to open the interactive **Theme Picker** popup with live preview and color palette samples (`Up`/`Down` or `j`/`k` to preview, `Enter` to apply & save, `Esc` to cancel), or switch directly with `theme <name>`:

```toml
# httpchat configuration
version = 1

[ui]
theme = "tokyo-night"   # default | catppuccin-mocha | dracula | gruvbox-dark | nord | tokyo-night
pretty_output = true

[session]
autosave = true
```

Aliases `catppuccin` (`catppuccin-mocha`), `gruvbox` (`gruvbox-dark`), and `tokyo` (`tokyo-night`) are also accepted.

---

## Security & Privacy

- **Restrictive local permissions:** Session transcripts (`~/.config/httpchat/sessions/*.jsonl`) and snapshots (`~/.config/httpchat/snapshots/*.json`) are stored inside `0700` directories with `0600` file permissions on POSIX systems.
- **Secret masking by default:** Sensitive headers (`Authorization`, `Cookie`, `Set-Cookie`, `Proxy-Authorization`, `X-Api-Key`, `X-Auth-Token`) are masked (`Bearer ••••••••`) by default in `curl` copies, Raw Inspection views, and Markdown / `.http` / JSONL exports unless explicitly unmasked.
- **Binary isolation:** Binary downloads are kept out of transcript files and freed immediately when saved or discarded.

---

## Development & Testing

```bash
pip install -e ".[dev]"

# Lint & formatting checks
ruff check .
ruff format --check .

# Run unit, storage-permission, demo-server, and headless Textual Pilot tests
pytest -v

# Regenerate README SVG screenshots
python scripts/generate_screenshots.py
```

Licensed under the [MIT License](LICENSE).
