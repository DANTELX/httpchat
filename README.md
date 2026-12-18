# `httpchat` — Conversational CLI HTTP Client

[![CI](https://github.com/DANTELX/httpchat/actions/workflows/ci.yml/badge.svg)](https://github.com/DANTELX/httpchat/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code style: Ruff](https://img.shields.io/badge/code%20style-ruff-261230.svg)](https://docs.astral.sh/ruff/)

**`httpchat`** is an interactive Terminal User Interface (TUI) for constructing, validating, sending, and recording raw HTTP requests using a **chat-style conversational workflow**—combining the speed of `curl` with the clarity of a guided inspector.

- **Right-aligned bubbles:** Outgoing HTTP requests (method, URL, headers, body size).
- **Left-aligned bubbles:** Status-color-coded server responses (`2xx`/`3xx`/`4xx`/`5xx`), latency, pretty-printed JSON, auto-collapsed long payloads, and interactive binary file cards.
- **Guided bottom composer:** Tab-navigable fields, fuzzy IANA header & value autocomplete, visual file picker, real-time pre-flight validation, and a live raw HTTP / `curl` split preview.
- **Session memory:** Automatic JSONL transcript recording, editable cookies/headers/variables, one-key auth carry-over, named `0600` snapshots, fuzzy search, masked exports, and replay.

---

## Screenshots

### Conversational Chat Viewport, Collapsible Payloads & Binary File Cards
![Conversational HTTP Chat Viewport](docs/screenshots/chat_main.svg)

### Guided Composer with Live Raw HTTP Preview (`Ctrl+P`)
![Live Raw HTTP Preview](docs/screenshots/raw_preview.svg)

### Session State, Cookie Jar & Snapshots Drawer (`Ctrl+S`)
![Session State and Cookie Drawer](docs/screenshots/state_drawer.svg)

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
| **Chat-Style HTTP Viewport** | Right-aligned requests, left-aligned status-colored responses, automatic collapsing (`>15` lines or `>2 KB`) with `Space`/`Enter` expand/collapse |
| **Guided Request Composer** | `GET`/`POST`/`PUT`/`PATCH`/`DELETE`/`HEAD`/`OPTIONS`, mode switcher (`None`, `JSON`, `Form`, `Multipart`, `Raw`, `Binary`), live raw HTTP/`curl` preview (`Ctrl+P`) |
| **Fuzzy Autocomplete** | 48+ standard IANA request headers with inline descriptions + context-aware value hints (`Content-Type`, `Accept`, `Authorization`, `Cache-Control`, etc.) |
| **Pre-Flight Validation** | Real-time checks before sending: URL scheme/host/port, RFC 7230 header names & CRLF injection guard, JSON line/column errors, protocol warnings, file readability |
| **File Uploads & Downloads** | Built-in `DirectoryTree` file picker (`Ctrl+O`) for multipart/binary uploads; binary/attachment responses render a safe File Card with `[s] Save to disk` and `[d] Discard` |
| **Bubble Inspection** | Inspect exact raw wire format & `curl` (`i` with secret-mask toggle), copy as `curl` (`c`), duplicate to composer (`r`), or unified diff two bubbles (`v`) |
| **Session State & Carry-Over** | Toggleable drawer (`Ctrl+S`) for Cookies, Persistent Headers, `{{variables}}`, and named Snapshots; one-key `[p]` pin for `Set-Cookie` and JSON auth tokens |
| **Recording, Search & Export** | Auto-saved JSONL transcripts, fuzzy in-session & cross-session search (`Ctrl+F`), masked Markdown / `.http` / JSONL exports (`Ctrl+E`), and sequential replay |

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
- `src/httpchat/validator/` — Real-time pre-flight validation engine.
- `src/httpchat/http_engine/` — Non-blocking `httpx.AsyncClient` wrapper, HTTP/1.1 wire serializer, multipart payload builder, and `curl` exporter.
- `src/httpchat/autocomplete/` — IANA header catalog, context-aware value hints, and subsequence fuzzy scorer.
- `src/httpchat/session/` — Session state manager, carry-over detector, `0600`-secured JSONL/snapshot persistence, search, exporters, and replay.
- `src/httpchat/ui/` — Textual TUI widgets and modal screens.
- `src/httpchat/demo/` — Pure-stdlib local `ThreadingHTTPServer` for offline demos.

---

## Keyboard Shortcuts

| Key | Context | Action |
| --- | --- | --- |
| `Ctrl+Enter` | Anywhere | Validate and send current request |
| `Ctrl+P` | Anywhere | Toggle Live Raw HTTP preview split |
| `Ctrl+S` | Anywhere | Open Session State, Cookie & Snapshots drawer |
| `Ctrl+F` | Anywhere | Search current or all saved sessions |
| `Ctrl+E` | Anywhere | Export (Markdown / `.http` / JSONL) or Replay session |
| `Ctrl+O` | Anywhere | Open built-in File Picker to attach a file |
| `Tab` / `Up` / `Down` | Header Input | Navigate and accept fuzzy header/value autocomplete |
| `Space` / `Enter` | Focused Bubble | Expand or collapse truncated headers/body |
| `i` | Focused Bubble | Inspect raw HTTP wire format and `curl` command |
| `c` | Focused Bubble | Copy request as masked `curl` command |
| `r` | Focused Bubble | Duplicate request back into Composer |
| `v` | Focused Bubble | Unified diff against another bubble |
| `p` | Response Bubble | Pin detected `Set-Cookie` / Bearer token to session state |
| `s` / `d` | Binary File Card | Save payload to disk or discard buffer |
| `Ctrl+Q` | Anywhere | Quit `httpchat` |

---

## CLI Usage

```bash
# Launch TUI against built-in local demo server
httpchat --demo

# Start or resume a named session
httpchat https://api.example.com --session auth-debug

# Export a recorded transcript non-interactively (secrets masked by default)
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

# Regenerate README SVG screenshots
python scripts/generate_screenshots.py
```

Licensed under the [MIT License](LICENSE).
