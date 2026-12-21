"""Unit tests for body format detection, pretty-printing, and syntax highlighting."""

from rich.style import Style
from rich.text import Text

from httpchat.models import BodyMode
from httpchat.ui.formatting import (
    detect_body_format,
    extract_raw_body_from_http,
    format_pretty_body,
    highlight_body,
)


def test_extract_raw_body_from_http() -> None:
    raw = 'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"a":1}'
    assert extract_raw_body_from_http(raw) == '{"a":1}'

    raw_lf = "HTTP/1.1 200 OK\nContent-Type: text/html\n\n<p>hi</p>"
    assert extract_raw_body_from_http(raw_lf) == "<p>hi</p>"

    assert extract_raw_body_from_http("") is None
    assert extract_raw_body_from_http("HTTP/1.1 204 No Content") is None


def test_detect_body_format() -> None:
    assert (
        detect_body_format('{"a":1}', {"Content-Type": "application/json; charset=utf-8"}) == "json"
    )
    assert detect_body_format("{}", {"content-type": "application/problem+json"}) == "json"
    assert detect_body_format('{"a":1}', {}) == "json"
    assert detect_body_format("not json", {}, body_mode=BodyMode.JSON) == "json"

    assert detect_body_format("<p>hi</p>", {"Content-Type": "text/html"}) == "html"
    assert detect_body_format("<!DOCTYPE html><html></html>", {}) == "html"
    assert (
        detect_body_format("<html><body></body></html>", {"Content-Type": "text/plain"}) == "html"
    )

    assert detect_body_format("<a/>", {"Content-Type": "application/xml"}) == "xml"
    assert detect_body_format("<svg/>", {"Content-Type": "image/svg+xml"}) == "xml"
    assert detect_body_format('<?xml version="1.0"?><root/>', {}) == "xml"

    assert (
        detect_body_format("a=1&b=2", {"Content-Type": "application/x-www-form-urlencoded"})
        == "form"
    )
    assert detect_body_format("a=1", {}, body_mode=BodyMode.FORM) == "form"

    assert (
        detect_body_format("const x = 1;", {"Content-Type": "application/javascript"})
        == "javascript"
    )
    assert detect_body_format("body { color: red; }", {"Content-Type": "text/css"}) == "css"
    assert detect_body_format("key: val", {"Content-Type": "application/x-yaml"}) == "yaml"
    assert detect_body_format("SELECT 1", {"Content-Type": "application/sql"}) == "sql"
    assert (
        detect_body_format("{ user { id } }", {"Content-Type": "application/graphql"}) == "graphql"
    )

    assert detect_body_format("hello world", {"Content-Type": "text/plain"}) == "text"
    assert detect_body_format("{broken", {}) == "text"


def test_format_pretty_body() -> None:
    assert format_pretty_body("", "json") == ""
    assert format_pretty_body('{"a":1,"b":[2,3]}', "json") == (
        '{\n  "a": 1,\n  "b": [\n    2,\n    3\n  ]\n}'
    )
    assert format_pretty_body("{broken", "json") == "{broken"

    html_in = (
        "<!DOCTYPE html><html><body><h1>Hi</h1><br><p>One</p><pre>a   b\n  c</pre></body></html>"
    )
    html_out = format_pretty_body(html_in, "html")
    assert "<!DOCTYPE html>" in html_out
    assert (
        "  <body>\n    <h1>\n      Hi\n    </h1>\n    <br>\n    <p>\n      One\n    </p>"
        in html_out
    )
    assert "a   b\n  c" in html_out

    xml_with_decl = '<?xml version="1.0"?><items><item id="1">Alpha</item></items>'
    xml_out = format_pretty_body(xml_with_decl, "xml")
    assert xml_out.startswith(
        '<?xml version="1.0"?>\n<items>\n  <item id="1">Alpha</item>\n</items>'
    )

    xml_no_decl = "<root><child>ok</child></root>"
    assert format_pretty_body(xml_no_decl, "xml") == "<root>\n  <child>ok</child>\n</root>"
    assert format_pretty_body("<unclosed>", "xml") == "<unclosed>"

    assert format_pretty_body("user=alice&role=admin+dev&empty=", "form") == (
        "user = alice\nrole = admin dev\nempty = "
    )
    assert format_pretty_body("plain text", "text") == "plain text"


def test_highlight_body_strips_bgcolor_and_preserves_plain_text() -> None:
    assert highlight_body("plain text", "text") == "plain text"

    json_sample = '{\n  "ok": true,\n  "label": "[bold red]x[/]"\n}'
    highlighted = highlight_body(json_sample, "json")
    assert isinstance(highlighted, Text)
    assert highlighted.plain == json_sample
    assert len(highlighted.spans) > 0
    assert highlighted.style == ""
    assert highlighted.end == ""
    for span in highlighted.spans:
        if isinstance(span.style, Style):
            assert span.style.bgcolor is None

    form_sample = "name = alice\nexpr = [bold]literal[/]"
    form_hl = highlight_body(form_sample, "form")
    assert isinstance(form_hl, Text)
    assert form_hl.plain == form_sample
    assert len(form_hl.spans) > 0

    huge = "x" * 100_001
    assert highlight_body(huge, "json") == huge


def test_highlight_body_respects_color_scheme() -> None:
    from httpchat.themes import get_scheme

    dracula = get_scheme("dracula")
    default = get_scheme("default")
    assert dracula is not None and default is not None

    form_sample = "user = alice"
    form_hl = highlight_body(form_sample, "form", scheme=dracula)
    assert isinstance(form_hl, Text)
    assert form_hl.plain == form_sample
    styles = [span.style for span in form_hl.spans]
    assert dracula.form_key in styles
    assert dracula.muted in styles
    assert dracula.form_value in styles

    json_sample = '{"key": "value", "num": 42}'
    hl_default = highlight_body(json_sample, "json", scheme=default)
    hl_dracula = highlight_body(json_sample, "json", scheme=dracula)
    assert isinstance(hl_default, Text) and isinstance(hl_dracula, Text)
    assert hl_dracula.plain == json_sample
    assert [(s.start, s.end, str(s.style)) for s in hl_default.spans] != [
        (s.start, s.end, str(s.style)) for s in hl_dracula.spans
    ]
    for span in hl_dracula.spans:
        if isinstance(span.style, Style):
            assert span.style.bgcolor is None
