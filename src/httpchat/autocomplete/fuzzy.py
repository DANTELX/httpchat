"""Fuzzy matching engine for HTTP header names and context-aware values."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from httpchat.autocomplete.headers_db import HEADER_CATALOG, HEADER_VALUE_HINTS, HeaderSpec


@dataclass(frozen=True)
class FuzzyMatch:
    """Single ranked autocomplete match."""

    text: str
    description: str
    score: int
    positions: tuple[int, ...]


def _score_candidate(query: str, target: str) -> tuple[int, tuple[int, ...]] | None:
    if not query:
        return 1, ()

    q_lower = query.lower()
    t_lower = target.lower()

    if t_lower == q_lower:
        return 1000, tuple(range(len(target)))

    # Prefix match gets high score
    if t_lower.startswith(q_lower):
        return 500 - (len(target) - len(query)), tuple(range(len(query)))

    # Substring match
    sub_idx = t_lower.find(q_lower)
    if sub_idx >= 0:
        boundary_bonus = 80 if sub_idx > 0 and target[sub_idx - 1] in "-_ /" else 0
        positions = tuple(range(sub_idx, sub_idx + len(query)))
        return 250 + boundary_bonus - sub_idx, positions

    # Ordered fuzzy character match
    positions_list: list[int] = []
    q_idx = 0
    for t_idx, ch in enumerate(t_lower):
        if ch == q_lower[q_idx]:
            positions_list.append(t_idx)
            q_idx += 1
            if q_idx == len(q_lower):
                break

    if q_idx < len(q_lower):
        return None

    score = 100
    for i, pos in enumerate(positions_list):
        if pos == 0 or target[pos - 1] in "-_ /":
            score += 20
        if i > 0 and pos == positions_list[i - 1] + 1:
            score += 15
    score -= positions_list[-1]
    return max(1, score), tuple(positions_list)


def fuzzy_search(
    query: str,
    items: Iterable[HeaderSpec],
    limit: int = 10,
) -> list[FuzzyMatch]:
    """Rank HeaderSpec candidates matching query using fuzzy subsequence scoring."""
    cleaned = query.strip()
    matches: list[FuzzyMatch] = []
    for item in items:
        scored = _score_candidate(cleaned, item.name)
        if scored is None:
            continue
        score, positions = scored
        matches.append(
            FuzzyMatch(
                text=item.name,
                description=item.description,
                score=score,
                positions=positions,
            )
        )

    matches.sort(key=lambda m: (-m.score, m.text.lower()))
    return matches[:limit]


def suggest_header_names(query: str, limit: int = 10) -> list[FuzzyMatch]:
    """Suggest standard HTTP header names matching the query."""
    return fuzzy_search(query, HEADER_CATALOG, limit=limit)


def suggest_header_values(header_name: str, query: str, limit: int = 10) -> list[FuzzyMatch]:
    """Suggest context-aware values for a given HTTP header name."""
    candidates = HEADER_VALUE_HINTS.get(header_name.strip().lower(), ())
    if not candidates:
        return []
    return fuzzy_search(query, candidates, limit=limit)
