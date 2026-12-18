"""Unit tests for the pre-flight HTTP request validator."""

from pathlib import Path

from httpchat.models import BodyMode, MultipartPart, RequestBody
from httpchat.validator import validate_request


def test_valid_get_request() -> None:
    res = validate_request(
        method="GET",
        url="/users",
        headers={"Accept": "application/json"},
        body=RequestBody(),
        base_url="https://api.example.com",
    )
    assert res.is_valid
    assert res.issues == []


def test_url_validation_errors() -> None:
    empty = validate_request("GET", "", {}, RequestBody())
    assert not empty.is_valid
    assert any("empty" in e.message.lower() for e in empty.errors)

    bad_scheme = validate_request("GET", "ftp://example.com/file", {}, RequestBody())
    assert not bad_scheme.is_valid
    assert any("scheme" in e.message.lower() for e in bad_scheme.errors)

    spaces = validate_request("GET", "https://example.com/a b", {}, RequestBody())
    assert not spaces.is_valid

    unresolved = validate_request(
        "GET",
        "https://example.com/users/{{missing_var}}",
        {},
        RequestBody(),
    )
    assert unresolved.is_valid
    assert any("missing_var" in w.message for w in unresolved.warnings)


def test_header_validation_crlf_and_duplicates() -> None:
    crlf = validate_request(
        "GET",
        "https://api.example.com",
        [("X-Test", "abc\r\nInjected: evil")],
        RequestBody(),
    )
    assert not crlf.is_valid
    assert any("cr/lf" in e.message.lower() for e in crlf.errors)

    bad_name = validate_request(
        "GET",
        "https://api.example.com",
        [("Bad Header Name", "123")],
        RequestBody(),
    )
    assert not bad_name.is_valid

    dups = validate_request(
        "GET",
        "https://api.example.com",
        [("Accept", "application/json"), ("accept", "text/plain")],
        RequestBody(),
    )
    assert dups.is_valid
    assert any("duplicate" in w.message.lower() for w in dups.warnings)


def test_json_syntax_line_and_column_errors() -> None:
    bad_json = '{\n  "user": "alice",\n  "bad": \n}'
    res = validate_request(
        "POST",
        "https://api.example.com/login",
        {"Content-Type": "application/json"},
        RequestBody(mode=BodyMode.JSON, content=bad_json),
    )
    assert not res.is_valid
    err = res.errors[0]
    assert err.line == 4
    assert err.column is not None


def test_protocol_warnings_get_body_and_content_type_mismatch() -> None:
    get_with_body = validate_request(
        "GET",
        "https://api.example.com/search",
        {},
        RequestBody(mode=BodyMode.JSON, content='{"q":"test"}'),
    )
    assert get_with_body.is_valid
    assert any("HTTP GET" in w.message for w in get_with_body.warnings)

    mismatch = validate_request(
        "POST",
        "https://api.example.com/items",
        {"Content-Type": "text/plain"},
        RequestBody(mode=BodyMode.JSON, content='{"ok": true}'),
    )
    assert any("Content-Type" in w.message for w in mismatch.warnings)


def test_binary_and_multipart_file_checks(tmp_path: Path) -> None:
    missing = validate_request(
        "POST",
        "https://api.example.com/upload",
        {},
        RequestBody(mode=BodyMode.BINARY, file_path=str(tmp_path / "nope.bin")),
    )
    assert not missing.is_valid

    real_file = tmp_path / "hello.txt"
    real_file.write_text("hello", encoding="utf-8")
    ok = validate_request(
        "POST",
        "https://api.example.com/upload",
        {},
        RequestBody(
            mode=BodyMode.MULTIPART,
            parts=[MultipartPart(field_name="doc", file_path=str(real_file))],
        ),
    )
    assert ok.is_valid
