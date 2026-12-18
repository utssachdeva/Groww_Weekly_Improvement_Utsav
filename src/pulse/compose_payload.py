"""Build the minimal, privacy-safe payload for the single P3.5 LLM compose call.

Contains ONLY:
- week_id
- window: start, end, n_reviews, avg_rating
- top_themes: theme_id, label, count, avg_rating, share_1_2_star, top_terms
- quotes: theme_id, rating, text (3 selected verbatim snippets)

No full review set, no review_ids, no reviewer fields, no extra review text.
"""

from __future__ import annotations

from collections import Counter

from src.models import Quote, Review, Theme
from src.theme.lexicon import find_hits


def compute_top_terms(
    theme: Theme,
    reviews_by_id: dict[str, Review],
    *,
    limit: int = 5,
) -> list[str]:
    """Most frequent lexicon phrases matched in this theme's reviews."""
    counts: Counter[str] = Counter()
    for rid in theme.review_ids:
        rev = reviews_by_id.get(rid)
        if rev is None or not rev.text:
            continue
        for hit in find_hits(rev.text):
            if hit.theme_id == theme.theme_id:
                counts[hit.phrase] += 1
    return [phrase for phrase, _ in counts.most_common(limit)]


def compute_share_1_2_star(
    theme: Theme,
    reviews_by_id: dict[str, Review],
) -> float:
    """Fraction of reviews in this theme rated 1★ or 2★, rounded to 2 decimals."""
    total = 0
    low = 0
    for rid in theme.review_ids:
        rev = reviews_by_id.get(rid)
        if rev is None:
            continue
        total += 1
        if rev.rating <= 2:
            low += 1
    if total == 0:
        return 0.0
    return round(low / total, 2)


def build_compose_payload(
    *,
    week_id: str,
    window_start: str,
    window_end: str,
    reviews: list[Review],
    top_themes: list[Theme],
    quotes: list[Quote],
    top_terms_limit: int = 5,
) -> dict:
    """Construct the tiny JSON payload sent to the P3.5 LLM compose call."""
    reviews_by_id = {r.review_id: r for r in reviews}
    n_reviews = len(reviews)
    avg_rating = (
        round(sum(r.rating for r in reviews) / n_reviews, 2) if n_reviews else 0.0
    )

    themes_payload = [
        {
            "theme_id": t.theme_id,
            "label": t.label,
            "count": int(t.count or 0),
            "avg_rating": round(float(t.avg_rating or 0.0), 1),
            "share_1_2_star": compute_share_1_2_star(t, reviews_by_id),
            "top_terms": compute_top_terms(
                t, reviews_by_id, limit=top_terms_limit
            ),
        }
        for t in top_themes
    ]

    quotes_payload = [
        {
            "theme_id": q.theme_id,
            "rating": int(q.rating),
            "text": q.text,
        }
        for q in quotes
    ]

    return {
        "week_id": week_id,
        "window": {
            "start": window_start,
            "end": window_end,
            "n_reviews": n_reviews,
            "avg_rating": avg_rating,
        },
        "top_themes": themes_payload,
        "quotes": quotes_payload,
    }
