"""Unit tests for SessionStateManager and smart cookie/token carry-over."""

from httpchat.models import CookieEntry, ResponseMessage, SessionState
from httpchat.session.state import (
    SessionStateManager,
    apply_carryover,
    detect_carryover,
    parse_set_cookie,
)


def test_session_state_manager_crud_and_toggles() -> None:
    mgr = SessionStateManager()
    mgr.add_or_update_cookie(
        CookieEntry(domain="api.example.com", name="sid", value="v1", http_only=True)
    )
    mgr.add_or_update_cookie(
        CookieEntry(domain="api.example.com", name="sid", value="v2", http_only=True)
    )
    assert len(mgr.state.cookies) == 1
    assert mgr.state.cookies[0].value == "v2"

    assert mgr.toggle_cookie(0) is False
    assert mgr.state.cookies[0].enabled is False
    mgr.delete_cookie(0)
    assert mgr.state.cookies == []

    mgr.set_header("Authorization", "Bearer abc")
    assert mgr.toggle_header("Authorization") is False
    mgr.delete_header("Authorization")
    assert mgr.state.persistent_headers == {}

    mgr.set_variable("user_id", "42")
    assert mgr.state.variables["user_id"] == "42"
    mgr.delete_variable("user_id")
    assert "user_id" not in mgr.state.variables

    mgr.replace_state(SessionState(variables={"env": "staging"}))
    assert mgr.state.variables == {"env": "staging"}


def test_parse_set_cookie_flags() -> None:
    cookie = parse_set_cookie(
        "sid=abc123; Domain=.api.example.com; Path=/v1; "
        "HttpOnly; Secure; Expires=Wed, 01 Jan 2030 00:00:00 GMT",
        "https://api.example.com/login",
    )
    assert cookie is not None
    assert cookie.name == "sid"
    assert cookie.value == "abc123"
    assert cookie.domain == "api.example.com"
    assert cookie.path == "/v1"
    assert cookie.http_only is True
    assert cookie.secure is True
    assert cookie.expires is not None


def test_detect_and_apply_carryover() -> None:
    resp = ResponseMessage(
        id="msg_02",
        reply_to="msg_01",
        status_code=200,
        reason="OK",
        headers={"Set-Cookie": "sid=s123; HttpOnly\ncsrf=c456; Secure"},
        body='{"data": {"access_token": "jwt-xyz", "csrf_token": "csrf-99"}}',
    )
    suggestions = detect_carryover(resp, "https://api.example.com/login")
    assert not suggestions.is_empty
    assert len(suggestions.cookies) == 2
    assert suggestions.bearer_token == "jwt-xyz"
    assert suggestions.variables["csrf_token"] == "csrf-99"

    mgr = SessionStateManager()
    applied = apply_carryover(mgr, suggestions)
    assert "Authorization: Bearer" in applied
    assert len(mgr.state.cookies) == 2
    assert mgr.state.persistent_headers["Authorization"].value == "Bearer jwt-xyz"
    assert mgr.state.variables["csrf_token"] == "csrf-99"
