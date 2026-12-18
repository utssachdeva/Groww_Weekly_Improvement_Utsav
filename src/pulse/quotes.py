"""Select exactly 3 verbatim quote substrings from scrubbed reviews (no LLM)."""

from __future__ import annotations

import re

from src.models import Quote, Review, Theme
from src.theme.lexicon import score_text

# Generic praise/complaint with no product detail — skip when alternatives exist.
_GENERIC_RE = re.compile(
    r"^\s*(worst\s+app|best\s+app|good\s+app|bad\s+app|nice\s+app|"
    r"very\s+good|very\s+bad|awesome|useless|waste)\s*[.!]*\s*$",
    re.IGNORECASE,
)

_MAX_QUOTE_CHARS = 200


class QuoteSelectionError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict | None = None,
    ) -> None:
        self.code = code
        self.details = details or {}
        super().__init__(message)


def _snippet(text: str, *, max_chars: int = _MAX_QUOTE_CHARS) -> str:
    """Contiguous trimmed snippet that remains a substring of ``text``."""
    if not text:
        return ""
    # Trim only edges so the result stays a contiguous substring.
    start = 0
    end = len(text)
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    span = text[start:end]
    if len(span) <= max_chars:
        return span
    cut = span[:max_chars]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0].rstrip()
    # Guaranteed prefix of ``span``, hence substring of ``text``.
    return cut if cut else span[:max_chars]


def _is_generic(text: str) -> bool:
    return bool(_GENERIC_RE.match(text.strip()))


def _candidate_score(review: Review, theme_id: str) -> tuple:
    """Prefer 1–2★, short, vivid, lexicon-aligned; demote generics."""
    text = review.text
    snippet = _snippet(text)
    scores = score_text(text)
    theme_hits = scores.get(theme_id, 0)
    generic_penalty = 100 if _is_generic(snippet) else 0
    # Lower is better for sorting key? Use higher-is-better then negate in sort.
    rating_pref = 0
    if review.rating <= 2:
        rating_pref = 30
    elif review.rating == 3:
        rating_pref = 10
    length_pref = max(0, 40 - len(snippet.split()))  # prefer shorter
    return (
        rating_pref + theme_hits * 5 + length_pref - generic_penalty,
        -review.rating,
        -len(snippet),
        review.review_id,
    )


def select_quotes(
    top_themes: list[Theme],
    reviews_by_id: dict[str, Review],
    *,
    n: int = 3,
    max_chars: int = _MAX_QUOTE_CHARS,
    tight: bool = False,
) -> list[Quote]:
    """Pick ``n`` quotes, ideally one per top theme (diversity)."""
    if tight:
        max_chars = min(max_chars, 120)

    quotes: list[Quote] = []
    used_ids: set[str] = set()

    # Pass 1: one quote per top theme when possible.
    for theme in top_themes:
        if len(quotes) >= n:
            break
        candidates: list[Review] = []
        for rid in theme.review_ids:
            review = reviews_by_id.get(rid)
            if review is None or rid in used_ids:
                continue
            if not review.text or not review.text.strip():
                continue
            candidates.append(review)
        if not candidates:
            continue
        # Prefer reviews that still lexicon-match this theme (skip folded-other praise).
        themed = [
            r
            for r in candidates
            if score_text(f"{r.title} {r.text}").get(theme.theme_id, 0) > 0
        ]
        pool = themed or candidates
        pool.sort(
            key=lambda r: _candidate_score(r, theme.theme_id),
            reverse=True,
        )
        candidates = pool
        # Prefer non-generic if available
        chosen = None
        for review in candidates:
            snip = _snippet(review.text, max_chars=max_chars)
            if snip and snip in review.text and not _is_generic(snip):
                chosen = (review, snip)
                break
        if chosen is None:
            for review in candidates:
                snip = _snippet(review.text, max_chars=max_chars)
                if snip and snip in review.text:
                    chosen = (review, snip)
                    break
        if chosen is None:
            continue
        review, snip = chosen
        quotes.append(
            Quote(
                text=snip,
                theme_id=theme.theme_id,
                rating=review.rating,
                review_id=review.review_id,
            )
        )
        used_ids.add(review.review_id)

    # Pass 2: fill remaining from any top-theme reviews.
    if len(quotes) < n:
        pool: list[tuple[Theme, Review]] = []
        for theme in top_themes:
            for rid in theme.review_ids:
                if rid in used_ids:
                    continue
                review = reviews_by_id.get(rid)
                if review is None or not review.text.strip():
                    continue
                pool.append((theme, review))
        pool.sort(
            key=lambda pair: _candidate_score(pair[1], pair[0].theme_id),
            reverse=True,
        )
        for theme, review in pool:
            if len(quotes) >= n:
                break
            snip = _snippet(review.text, max_chars=max_chars)
            if not snip or snip not in review.text:
                continue
            quotes.append(
                Quote(
                    text=snip,
                    theme_id=theme.theme_id,
                    rating=review.rating,
                    review_id=review.review_id,
                )
            )
            used_ids.add(review.review_id)

    if len(quotes) < n:
        raise QuoteSelectionError(
            "insufficient_quotes",
            f"Could only select {len(quotes)} verbatim quotes; need {n}.",
            details={"got": len(quotes), "need": n},
        )
    return quotes[:n]
