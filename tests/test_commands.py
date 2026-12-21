"""Unit tests for the CLI command prompt parser, RequestDraft, and prompt autocomplete."""

from pathlib import Path

import pytest

from httpchat.commands import (
    RequestDraft,
    execute_prompt_command,
    suggest_prompt_completions,
)
from httpchat.models import BodyMode


def test_http_shorthand_and_direct_url() -> None:
    draft = RequestDraft()

    res = execute_prompt_command('post /login {"user":"alice"}', draft)
    assert res.kind == "draft_updated"
    assert draft.method == "POST"
    assert draft.url == "/login"
    assert draft.body.mode == BodyMode.JSON
    assert draft.body.content == '{"user":"alice"}'

    res_url = execute_prompt_command("https://api.example.com/v2/users", draft)
    assert res_url.kind == "draft_updated"
    assert draft.url == "https://api.example.com/v2/users"

    res_rel = execute_prompt_command("/users", draft)
    assert res_rel.kind == "draft_updated"
    assert draft.url == "/users"

    res_rel_cmd_name = execute_prompt_command("/search", draft)
    assert res_rel_cmd_name.kind == "draft_updated"
    assert draft.url == "/search"


def test_commands_step_by_step(tmp_path: Path) -> None:
    draft = RequestDraft()

    assert execute_prompt_command("method put", draft).kind == "draft_updated"
    assert draft.method == "PUT"

    assert execute_prompt_command("url /items/42", draft).kind == "draft_updated"
    assert draft.url == "/items/42"

    assert execute_prompt_command("header Accept: application/json", draft).kind == "draft_updated"
    assert execute_prompt_command("h Authorization: Bearer tok", draft).kind == "draft_updated"
    assert draft.headers_dict() == {
        "Accept": "application/json",
        "Authorization": "Bearer tok",
    }

    assert execute_prompt_command("unheader accept", draft).kind == "draft_updated"
    assert "Accept" not in draft.headers_dict()

    assert execute_prompt_command('json {"ok":true}', draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.JSON

    assert execute_prompt_command("form a=1&b=2", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.FORM

    assert execute_prompt_command("raw hello", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.RAW

    assert execute_prompt_command("body clear", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.NONE

    sample = tmp_path / "doc.txt"
    sample.write_text("hi", encoding="utf-8")
    assert execute_prompt_command(f"file {sample}", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.MULTIPART
    assert draft.body.parts[0].filename == "doc.txt"

    assert execute_prompt_command(f"binary {sample}", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.BINARY

    assert execute_prompt_command("clear", draft).kind == "draft_updated"
    assert draft.method == "GET"
    assert draft.url == ""
    assert draft.headers == []


def test_command_actions_and_errors() -> None:
    draft = RequestDraft()

    assert execute_prompt_command("send", draft).kind == "send"
    assert execute_prompt_command("go", draft).kind == "send"
    assert execute_prompt_command("curl", draft).kind == "toggle_preview_format"
    assert execute_prompt_command("state", draft).kind == "open_state"
    state_snap = execute_prompt_command("state snapshots", draft)
    assert state_snap.kind == "open_state"
    assert state_snap.subtarget == "snapshots"

    assert execute_prompt_command("search", draft).kind == "open_search"
    assert execute_prompt_command("export", draft).kind == "open_export"
    export_http = execute_prompt_command("export http", draft)
    assert export_http.kind == "open_export"
    assert export_http.subtarget == "http"

    help_res = execute_prompt_command("help", draft)
    assert help_res.kind == "open_help"
    assert help_res.help_tab == "commands"

    for shortcut_cmd in ("keys", "shortcuts"):
        keys_res = execute_prompt_command(shortcut_cmd, draft)
        assert keys_res.kind == "open_help"
        assert keys_res.help_tab == "shortcuts"

    assert execute_prompt_command("quit", draft).kind == "quit"
    assert execute_prompt_command("exit", draft).kind == "quit"

    assert execute_prompt_command("body edit", draft).kind == "open_body_editor"
    assert execute_prompt_command("", draft).kind == "noop"

    as_toggle = execute_prompt_command("autosave", draft)
    assert as_toggle.kind == "toggle_autosave"
    assert as_toggle.subtarget == "toggle"

    for pause_cmd in ("autosave pause", "save off"):
        as_pause = execute_prompt_command(pause_cmd, draft)
        assert as_pause.kind == "toggle_autosave"
        assert as_pause.subtarget == "pause"

    for resume_cmd in ("autosave resume", "autosave on"):
        as_resume = execute_prompt_command(resume_cmd, draft)
        assert as_resume.kind == "toggle_autosave"
        assert as_resume.subtarget == "resume"

    assert execute_prompt_command("autosave invalid", draft).kind == "error"

    fmt_toggle = execute_prompt_command("format", draft)
    assert fmt_toggle.kind == "toggle_output_format"
    assert fmt_toggle.subtarget == "toggle"

    fmt_pretty = execute_prompt_command("fmt pretty", draft)
    assert fmt_pretty.kind == "toggle_output_format"
    assert fmt_pretty.subtarget == "pretty"

    fmt_raw = execute_prompt_command("format raw", draft)
    assert fmt_raw.kind == "toggle_output_format"
    assert fmt_raw.subtarget == "raw"

    assert execute_prompt_command("format invalid", draft).kind == "error"

    body_res = execute_prompt_command("json", draft)
    assert body_res.kind == "open_body_editor"
    assert body_res.initial_body_mode == BodyMode.JSON

    file_res = execute_prompt_command("file", draft)
    assert file_res.kind == "open_file_picker"
    assert file_res.file_mode == "multipart"

    bin_res = execute_prompt_command("binary", draft)
    assert bin_res.kind == "open_file_picker"
    assert bin_res.file_mode == "binary"

    err_res = execute_prompt_command("unknown", draft)
    assert err_res.kind == "error"
    assert "help" in err_res.message
    assert "/help" not in err_res.message

    theme_list = execute_prompt_command("theme", draft)
    assert theme_list.kind == "set_theme"
    assert theme_list.subtarget == ""

    theme_dracula = execute_prompt_command("theme dracula", draft)
    assert theme_dracula.kind == "set_theme"
    assert theme_dracula.subtarget == "dracula"

    theme_alias = execute_prompt_command("theme gruvbox", draft)
    assert theme_alias.kind == "set_theme"
    assert theme_alias.subtarget == "gruvbox-dark"

    colorscheme_nord = execute_prompt_command("colorscheme nord", draft)
    assert colorscheme_nord.kind == "set_theme"
    assert colorscheme_nord.subtarget == "nord"

    theme_bad = execute_prompt_command("theme nonexistent", draft)
    assert theme_bad.kind == "error"
    assert "Available:" in theme_bad.message


def test_prompt_autocomplete_suggestions() -> None:
    draft = RequestDraft()
    draft.set_header("X-Trace-Id", "abc")

    assert suggest_prompt_completions("", draft) == []
    assert suggest_prompt_completions("/users", draft) == []
    assert suggest_prompt_completions("https://api.example.com", draft) == []

    cmd_hits = suggest_prompt_completions("he", draft)
    assert any(s.insert_text == "header " for s in cmd_hits)

    h_hits = suggest_prompt_completions("h", draft)
    assert h_hits and h_hits[0].insert_text == "header "

    hdr_hits = suggest_prompt_completions("header cty", draft)
    assert hdr_hits
    assert hdr_hits[0].insert_text == "header Content-Type: "

    val_hits = suggest_prompt_completions("h Content-Type: json", draft)
    assert val_hits
    assert val_hits[0].insert_text == "h Content-Type: application/json"

    method_hits = suggest_prompt_completions("method po", draft)
    assert method_hits and method_hits[0].insert_text == "method POST"

    unhdr_hits = suggest_prompt_completions("unheader trace", draft)
    assert unhdr_hits and unhdr_hits[0].insert_text == "unheader X-Trace-Id"

    state_hits = suggest_prompt_completions("state s", draft)
    assert [s.insert_text for s in state_hits] == ["state snapshots"]

    export_hits = suggest_prompt_completions("export h", draft)
    assert [s.insert_text for s in export_hits] == ["export http"]

    body_hits = suggest_prompt_completions("body e", draft)
    assert [s.insert_text for s in body_hits] == ["body edit"]

    autosave_hits = suggest_prompt_completions("autosave p", draft)
    assert [s.insert_text for s in autosave_hits] == ["autosave pause"]

    fmt_hits = suggest_prompt_completions("format p", draft)
    assert [s.insert_text for s in fmt_hits] == ["format pretty"]

    fmt_raw_hits = suggest_prompt_completions("format r", draft)
    assert [s.insert_text for s in fmt_raw_hits] == ["format raw"]

    theme_cmd_hits = suggest_prompt_completions("the", draft)
    assert theme_cmd_hits and theme_cmd_hits[0].insert_text == "theme"

    assert suggest_prompt_completions("theme ", draft) == []

    quit_hits = suggest_prompt_completions("qu", draft)
    assert quit_hits and quit_hits[0].insert_text == "quit"

    exit_hits = suggest_prompt_completions("exit", draft)
    assert exit_hits and exit_hits[0].insert_text == "quit"

    assert suggest_prompt_completions("quit ", draft) == []

    url_hits = suggest_prompt_completions(
        "url /us",
        draft,
        recent_urls=["https://api.example.com/users", "/health"],
    )
    assert any(s.insert_text == "url https://api.example.com/users" for s in url_hits)


def test_file_and_binary_path_autocomplete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    subdir = tmp_path / "assets"
    subdir.mkdir()
    (subdir / "avatar.png").write_bytes(b"\x89PNG\r\n")
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    (tmp_path / ".secret").write_text("hidden", encoding="utf-8")

    draft = RequestDraft()

    top_hits = suggest_prompt_completions("file ", draft)
    displays = [s.display for s in top_hits]
    assert displays == ["assets/", "notes.txt"]
    assert top_hits[0].insert_text == "file assets/"
    assert "5 B" in top_hits[1].description

    nested_hits = suggest_prompt_completions("binary assets/av", draft)
    assert len(nested_hits) == 1
    assert nested_hits[0].display == "avatar.png"
    assert nested_hits[0].insert_text == "binary assets/avatar.png"

    hidden_hits = suggest_prompt_completions("file .se", draft)
    assert [s.display for s in hidden_hits] == [".secret"]
