"""Unit tests for the CLI command prompt parser, RequestDraft, and prompt autocomplete."""

from pathlib import Path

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


def test_slash_commands_step_by_step(tmp_path: Path) -> None:
    draft = RequestDraft()

    assert execute_prompt_command("/method put", draft).kind == "draft_updated"
    assert draft.method == "PUT"

    assert execute_prompt_command("/url /items/42", draft).kind == "draft_updated"
    assert draft.url == "/items/42"

    assert execute_prompt_command("/header Accept: application/json", draft).kind == "draft_updated"
    assert execute_prompt_command("/h Authorization: Bearer tok", draft).kind == "draft_updated"
    assert draft.headers_dict() == {
        "Accept": "application/json",
        "Authorization": "Bearer tok",
    }

    assert execute_prompt_command("/unheader accept", draft).kind == "draft_updated"
    assert "Accept" not in draft.headers_dict()

    assert execute_prompt_command('/json {"ok":true}', draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.JSON

    assert execute_prompt_command("/form a=1&b=2", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.FORM

    assert execute_prompt_command("/raw hello", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.RAW

    assert execute_prompt_command("/body clear", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.NONE

    sample = tmp_path / "doc.txt"
    sample.write_text("hi", encoding="utf-8")
    assert execute_prompt_command(f"/file {sample}", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.MULTIPART
    assert draft.body.parts[0].filename == "doc.txt"

    assert execute_prompt_command(f"/binary {sample}", draft).kind == "draft_updated"
    assert draft.body.mode == BodyMode.BINARY

    assert execute_prompt_command("/clear", draft).kind == "draft_updated"
    assert draft.method == "GET"
    assert draft.url == ""
    assert draft.headers == []


def test_slash_command_actions_and_errors() -> None:
    draft = RequestDraft()

    assert execute_prompt_command("/send", draft).kind == "send"
    assert execute_prompt_command("/go", draft).kind == "send"
    assert execute_prompt_command("/curl", draft).kind == "toggle_preview_format"
    assert execute_prompt_command("/gui", draft).kind == "toggle_gui"
    assert execute_prompt_command("/state", draft).kind == "open_state"
    assert execute_prompt_command("/search", draft).kind == "open_search"
    assert execute_prompt_command("/export", draft).kind == "open_export"
    assert execute_prompt_command("/help", draft).kind == "help"
    assert execute_prompt_command("", draft).kind == "noop"

    body_res = execute_prompt_command("/json", draft)
    assert body_res.kind == "open_body_editor"
    assert body_res.initial_body_mode == BodyMode.JSON

    file_res = execute_prompt_command("/file", draft)
    assert file_res.kind == "open_file_picker"
    assert file_res.file_mode == "multipart"

    bin_res = execute_prompt_command("/binary", draft)
    assert bin_res.kind == "open_file_picker"
    assert bin_res.file_mode == "binary"

    err_res = execute_prompt_command("/unknown", draft)
    assert err_res.kind == "error"
    assert "/help" in err_res.message


def test_prompt_autocomplete_suggestions() -> None:
    draft = RequestDraft()
    draft.set_header("X-Trace-Id", "abc")

    cmd_hits = suggest_prompt_completions("/he", draft)
    assert any(s.insert_text == "/header " for s in cmd_hits)

    hdr_hits = suggest_prompt_completions("/header cty", draft)
    assert hdr_hits
    assert hdr_hits[0].insert_text == "/header Content-Type: "

    val_hits = suggest_prompt_completions("/h Content-Type: json", draft)
    assert val_hits
    assert val_hits[0].insert_text == "/h Content-Type: application/json"

    method_hits = suggest_prompt_completions("/method po", draft)
    assert method_hits and method_hits[0].insert_text == "/method POST"

    unhdr_hits = suggest_prompt_completions("/unheader trace", draft)
    assert unhdr_hits and unhdr_hits[0].insert_text == "/unheader X-Trace-Id"
