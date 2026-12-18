"""Assign each scrubbed review to a taxonomy theme_id via lexicon scores."""

from __future__ import annotations

from dataclasses import dataclass

from src.models import Review
from src.theme.lexicon import score_text
from src.theme.taxonomy import (
    DEFAULT_TIE_BREAK_PRIORITY,
    OTHER_THEME_ID,
    TAXONOMY,
)


@dataclass(frozen=True)
class Assignment:
    review_id: str
    theme_id: str
    scores: dict[str, int]


def choose_theme_id(
    scores: dict[str, int],
    *,
    tie_break_priority: list[str] | tuple[str, ...] | None = None,
) -> str:
    """Pick max-score theme; ties broken by config priority (highest first)."""
    if not scores or max(scores.values()) <= 0:
        return OTHER_THEME_ID

    priority = list(tie_break_priority or DEFAULT_TIE_BREAK_PRIORITY)
    # Append any scored ids not in priority so they remain choosable.
    for theme_id in scores:
        if theme_id not in priority:
            priority.append(theme_id)

    best_score = max(scores.values())
    tied = [tid for tid, sc in scores.items() if sc == best_score]
    if len(tied) == 1:
        return tied[0]

    for tid in priority:
        if tid in tied:
            return tid
    return tied[0]


def assign_review(
    review: Review,
    *,
    tie_break_priority: list[str] | tuple[str, ...] | None = None,
) -> Assignment:
    text = f"{review.title} {review.text}".strip()
    scores = score_text(text)
    theme_id = choose_theme_id(scores, tie_break_priority=tie_break_priority)
    # Fold unknown custom ids that somehow appear into other.
    if theme_id not in TAXONOMY:
        theme_id = OTHER_THEME_ID
    return Assignment(
        review_id=review.review_id,
        theme_id=theme_id,
        scores=scores,
    )


def assign_reviews(
    reviews: list[Review],
    *,
    tie_break_priority: list[str] | tuple[str, ...] | None = None,
) -> list[Assignment]:
    return [
        assign_review(r, tie_break_priority=tie_break_priority) for r in reviews
    ]
