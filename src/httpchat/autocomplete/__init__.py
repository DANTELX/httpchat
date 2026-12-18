"""HTTP header & value catalog with fuzzy autocomplete matching."""

from httpchat.autocomplete.fuzzy import (
    FuzzyMatch,
    fuzzy_search,
    suggest_header_names,
    suggest_header_values,
)
from httpchat.autocomplete.headers_db import HEADER_CATALOG, HEADER_VALUE_HINTS, HeaderSpec

__all__ = [
    "FuzzyMatch",
    "HEADER_CATALOG",
    "HEADER_VALUE_HINTS",
    "HeaderSpec",
    "fuzzy_search",
    "suggest_header_names",
    "suggest_header_values",
]
