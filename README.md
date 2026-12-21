<div align="center">

<img src="https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/assets/ping.gif" alt="Ping — animated httpchat mascot" width="160" height="120" />

# httpchat

**Talk to your APIs like a conversation — the speed of `curl`, the memory of a chat log, and the clarity of a guided HTTP inspector, all inside your terminal.**

[![PyPI](https://img.shields.io/pypi/v/httpchat.svg)](https://pypi.org/project/httpchat/)
[![CI](https://github.com/DANTELX/httpchat/actions/workflows/ci.yml/badge.svg)](https://github.com/DANTELX/httpchat/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/DANTELX/httpchat/blob/main/LICENSE)
[![Code style: Ruff](https://img.shields.io/badge/code%20style-ruff-261230.svg)](https://docs.astral.sh/ruff/)

[Why httpchat?](#why-httpchat) · [Quickstart](#try-it-in-30-seconds) · [Screenshots](#see-it-in-action) · [Themes](#themes--configuration) · [Reference](#command--shortcut-reference) · [CLI](#cli-automation) · [PyPI](https://pypi.org/project/httpchat/)

</div>

---

## Why httpchat?

When debugging HTTP APIs, developers usually get stuck choosing between two frustrating extremes:

- **Stateless CLIs (`curl`, `httpie`)** are blazing fast, but every exchange vanishes into scrollback. You end up juggling shell escaping for nested JSON, copy-pasting JWTs and cookies between commands, and scrolling upward to reconstruct what happened three requests ago.
- **Heavy GUI clients (Postman, Insomnia)** burn RAM on Electron, push cloud accounts and workspaces, pull you out of your terminal/SSH session, and hide the actual HTTP wire format behind layers of tabs and forms.

**`httpchat` gives you the middle ground that should have existed all along** — a lightweight, keyboard-first terminal UI where every request and response reads like a chat thread, and every draft shows the real HTTP wire format before you hit send.

### What makes `httpchat` different

- **Conversational API Memory** — Outgoing requests align right against an accent bar (`┃`); server responses align left with status-color-coded bars (`2xx`/`3xx`/`4xx`/`5xx`), latency, formatted syntax-highlighted bodies, and smart auto-collapsing for noisy payloads (`>8` headers, `>15` lines, or `>2 KB`).
- **Zero-Friction Auth Carry-Over** — Press `p` on any login response to pin detected `Set-Cookie` headers and JSON Bearer tokens straight into persistent session state. No manual copy-paste, no stale tokens.
- **Live Wire & `curl` Preview as You Type** — Build requests step-by-step from the `>` prompt while watching exact **Raw HTTP/1.1** or **`curl`** update live, backed by 48+ IANA header completions, live filesystem path autocomplete, and pre-flight validation (URL, RFC 7230 headers, CRLF guard, JSON line/column errors).
- **Private, Reproducible & 100% Keyboard-First** — Auto-saved local JSONL transcripts (`0700`/`0600` permissions), secret-masked Markdown/`.http`/`curl` exports, sequential replay against staging, 6 contrast-audited themes, zero cloud sync, and zero mouse required.

### How `httpchat` Compares

| Capability | `httpchat` | `curl` | `HTTPie` / `xh` | `Postman` / `Insomnia` |
| --- | :---: | :---: | :---: | :---: |
| Terminal-native & SSH-friendly | ✅ | ✅ | ✅ | ❌ |
| Conversational request/response history | ✅ | ❌ | ❌ | ⚠️ Tabbed |
| Live Raw HTTP / `curl` draft preview | ✅ | ❌ | ❌ | ⚠️ Separate pane |
| Interactive fuzzy header & file autocomplete | ✅ | ❌ | ❌ | ⚠️ Limited |
| One-key auth token & cookie carry-over | ✅ (`p pin`) | ❌ | ⚠️ Session file | ⚠️ Scripting |
| Secret-masked exports & session replay | ✅ | ❌ | ❌ | ⚠️ Workspace export |
| Zero account / zero Electron overhead | ✅ | ✅ | ✅ | ❌ |

---

## Try It in 30 Seconds

### 1. Install
```bash
# Try instantly without installing (uv)
uvx httpchat --demo

# Or install globally as a CLI tool (recommended)
pipx install httpchat

# Or with pip
pip install httpchat
```

<details>
<summary>Install from source</summary>

```bash
git clone https://github.com/DANTELX/httpchat.git
cd httpchat
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

</details>

### 2. Launch the Built-In Offline Demo
No external API or internet connection required — `--demo` spins up an embedded local HTTP server with login/cookies, protected routes, large JSON payloads, and binary PDF downloads:
```bash
httpchat --demo
```

### 3. A Typical 4-Step Workflow
```text
> POST /login {"user": "alice"}   # Stage method, path, and inline JSON (live preview updates)
> send                            # Validate & send (or press Ctrl+Enter) -> press p to pin token
> GET /profile                    # Next request automatically carries pinned cookie/Bearer auth
> send                            # Inspect pretty/raw response (f), diff (v), or export (Ctrl+E)
```

### 4. Point at Any Live API
```bash
httpchat https://httpbin.org --session debug-session
```

---

## See It in Action

### Interactive Walkthrough (`httpchat --demo`)
Watch a complete session from start to finish: staging `POST /login`, pinning the returned cookie & Bearer token with `p`, toggling the live `curl` draft (`Ctrl+P`), sending an authenticated `GET /profile`, and live-previewing colorschemes.
![httpchat interactive demo](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/assets/demo.gif)

### Conversational Viewport, Binary Actions & Live Draft Strip
Requests on the right, status-coded responses on the left, inline binary download cards (`s save  d discard`), and a live HTTP/1.1 draft strip right above the `>` prompt.
![Conversational HTTP Chat Viewport](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/screenshots/chat_main.svg)

### Welcome Screen with Ping
![Welcome Screen](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/screenshots/welcome.svg)

### Fuzzy Prompt Autocomplete & Live `curl` Draft (`Ctrl+P`)
Toggle the draft strip between Raw HTTP/1.1 and `curl`, with column-aligned fuzzy completions for commands, 48+ IANA headers, values, URLs, and file paths.
![Live curl Draft and Autocomplete](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/screenshots/raw_preview.svg)

### Minimalist Session State & Cookie Manager (`Ctrl+S`)
Edit cookies, persistent headers, `{{variables}}`, and named `0600` snapshots without leaving your keyboard.
![Session State and Cookie Drawer](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/screenshots/state_drawer.svg)

### Interactive Reference & Shortcuts (`help`, `keys`)
![Help and Shortcuts Reference](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/screenshots/help_modal.svg)

---

## Core Capabilities

| Area | Capabilities |
| --- | --- |
| **Chat-Style HTTP Viewport** | Right-aligned requests, left-aligned status-colored responses, formatted & syntax-highlighted bodies (pretty/raw toggle via `f` or `format`), automatic collapsing (`>8` headers, `>15` lines, or `>2 KB`) with `h` (headers), `b` (body), or `Space`/`Enter` (both) expand/collapse, and a floating `↓` button to jump to the latest bubble when scrolled up |
| **Keyboard-Only Workflow** | Context-aware `KeyBar`, `Ctrl+Up`/`Ctrl+Down` and `j`/`k` bubble navigation, `Esc` back to prompt, `PageUp`/`PageDown` scrolling from prompt, and terminal-safe modal shortcuts (`Ctrl+S`, `Ctrl+T`, `Backspace`) |
| **Terminal Command Prompt** | Minimalist **`>`** prompt with step-by-step commands (`POST /login`, `header`, `json`, `file`, `send`), command history (`Up`/`Down`), and live Raw HTTP / `curl` draft strip |
| **Fuzzy Autocomplete** | 48+ standard IANA request headers with inline descriptions, context-aware value hints (`Content-Type`, `Accept`, `Authorization`, `Cache-Control`), recent URL suggestions, command & subcommand completion, and live filesystem path completion for `file` and `binary` |
| **Pre-Flight Validation** | Real-time checks before sending: URL scheme/host/port, RFC 7230 header names & CRLF injection guard, JSON line/column errors, protocol warnings, and file readability |
| **File Uploads & Downloads** | Live filesystem path autocomplete for `file` and `binary`, built-in `DirectoryTree` file picker (`Ctrl+O`), and binary/attachment File Cards with `s save` and `d discard` |
| **Bubble Inspection** | Inspect exact raw wire format & `curl` (`i` with secret-mask toggle), copy as `curl` (`c`), duplicate to composer (`r`), or unified diff two bubbles (`v`) |
| **Session State & Carry-Over** | Toggleable drawer (`Ctrl+S`) for Cookies, Persistent Headers, `{{variables}}`, and named Snapshots; one-key `p pin` for `Set-Cookie` and JSON auth tokens |
| **Auto-Save, Search & Export** | Automatic JSONL session saving (pause/resume with `autosave`), fuzzy in-session & cross-session search (`Ctrl+F`), masked Markdown / `.http` / JSONL exports (`Ctrl+E`), and sequential replay |

---

## Themes & Configuration

`httpchat` ships with **6 contrast-audited colorschemes** (WCAG AA >= 4.5:1) persisted in `~/.config/httpchat/config.toml` (override directory via `HTTPCHAT_CONFIG_DIR`). Run `theme` (or `colorscheme`) to open the interactive **Theme Picker** with live preview and palette samples (`Up`/`Down` or `j`/`k` to preview, `Enter` to save, `Esc` to cancel), or switch directly with `theme <name>`.

| Theme | Alias | Description |
| --- | --- | --- |
| `default` | — | Signature dark slate & cyan palette |
| `catppuccin-mocha` | `catppuccin` | Soothing pastel dark theme |
| `dracula` | — | Vibrant purple & cyan dark theme |
| `gruvbox-dark` | `gruvbox` | Warm retro earthy dark theme |
| `nord` | — | Arctic bluish-gray dark theme |
| `tokyo-night` | `tokyo` | Deep indigo & electric blue dark theme |

```toml
# ~/.config/httpchat/config.toml
version = 1

[ui]
theme = "tokyo-night"
pretty_output = true

[session]
autosave = true
```

### Interactive Theme Picker (`theme`)
![Interactive Theme Picker](https://raw.githubusercontent.com/DANTELX/httpchat/main/docs/screenshots/theme_picker.svg)

---

## Command & Shortcut Reference

### Everyday Cheat Sheet

| Action | Prompt / Key |
| --- | --- |
| Stage a request with inline JSON | `POST /login {"user":"alice"}` |
| Add a header with fuzzy autocomplete | `header <Name: Value>` + `Tab` |
| Validate & send the current draft | `send` or `Ctrl+Enter` |
| Toggle live draft between Raw HTTP & `curl` | `curl` or `Ctrl+P` |
| Pin `Set-Cookie` / Bearer token from response | Focus response + `p` |
| Jump between bubbles / return to prompt | `Ctrl+Up` / `Ctrl+Down` · `Esc` |
| Toggle pretty vs. raw body formatting | Focus bubble + `f` (or `format`) |
| Open State Drawer / Search / Export | `Ctrl+S` · `Ctrl+F` · `Ctrl+E` |

<details>
<summary><strong>All Prompt Commands (22)</strong></summary>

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
| `quit` (`exit`) | Quit `httpchat` (or `Ctrl+Q`) |

</details>

<details>
<summary><strong>All Keyboard Shortcuts (25)</strong></summary>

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

</details>

<details>
<summary><strong>Architecture & Module Map</strong></summary>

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
- `src/httpchat/ui/` — Minimalist Textual TUI widgets (including the animated Ping mascot in `widgets/mascot.py`), stdlib body pretty-printing & Rich syntax highlighting (`formatting.py`), and keyboard-first modal screens (`HelpModal`, `BodyEditorModal`, `FilePickerModal`, `StateDrawerModal`, `SearchModal`, `ExportModal`, `InspectModal`, `DiffModal`, `ThemeModal`).
- `src/httpchat/demo/` — Pure-stdlib local `ThreadingHTTPServer` for offline demos.

</details>

---

## CLI Automation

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

# Regenerate README screenshots, animated GIFs, and GitHub social preview
python scripts/generate_screenshots.py
python scripts/generate_mascot_gif.py
python scripts/generate_demo_gif.py
python scripts/generate_social_preview.py
```

---

## Contributing & License

Contributions, bug reports, and ideas are welcome — see [CONTRIBUTING.md](https://github.com/DANTELX/httpchat/blob/main/CONTRIBUTING.md) for setup, conventions, and PR checks.

Licensed under the [MIT License](https://github.com/DANTELX/httpchat/blob/main/LICENSE).
