"""Unit tests for the fuzzy HTTP header & value autocomplete engine."""

from httpchat.autocomplete import (
    HEADER_CATALOG,
    suggest_header_names,
    suggest_header_values,
)


def test_header_catalog_has_standard_iana_headers() -> None:
    names = {h.name for h in HEADER_CATALOG}
    assert len(HEADER_CATALOG) >= 40
    assert {"Authorization", "Content-Type", "Accept", "Cache-Control", "If-None-Match"} <= names


def test_fuzzy_header_name_ranking() -> None:
    matches = suggest_header_names("cty")
    assert matches
    assert matches[0].text == "Content-Type"

    auth_matches = suggest_header_names("auth")
    assert auth_matches[0].text == "Authorization"


def test_context_aware_header_value_suggestions() -> None:
    ctype_matches = suggest_header_values("Content-Type", "json")
    assert ctype_matches
    assert ctype_matches[0].text == "application/json"

    auth_matches = suggest_header_values("Authorization", "bea")
    assert auth_matches
    assert auth_matches[0].text == "Bearer "

    cache_matches = suggest_header_values("Cache-Control", "no")
    assert any(m.text == "no-cache" for m in cache_matches)
