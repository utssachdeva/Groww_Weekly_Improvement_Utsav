"""Map messy store-export column names onto canonical review field names.

Public exports only — no login scrape, cookies-from-browser, or Play Console APIs.
"""

from __future__ import annotations

from typing import Any

# Canonical field → accepted aliases (case-insensitive match after normalize).
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "review_id": (
        "review_id",
        "reviewid",
        "reviewId",
        "id",
        "review_uuid",
        "reviewUuid",
    ),
    "text": (
        "text",
        "content",
        "body",
        "review",
        "reviewText",
        "review_text",
        "comment",
        "comments",
    ),
    "rating": (
        "rating",
        "score",
        "starRating",
        "star_rating",
        "stars",
        "star",
    ),
    "submitted_at": (
        "submitted_at",
        "submittedAt",
        "at",
        "date",
        "created_at",
        "createdAt",
        "review_date",
        "reviewDate",
        "timestamp",
        "time",
    ),
    "title": (
        "title",
        "reviewTitle",
        "review_title",
        "heading",
        "subject",
    ),
    "package_id": (
        "package_id",
        "packageId",
        "packageName",
        "package_name",
        "app_id",
        "appId",
    ),
    "locale": (
        "locale",
        "language",
        "lang",
        "hl",
    ),
}

SOURCE_PLAY_PUBLIC_EXPORT = "play_public_export"

# Lowercased alias → canonical name (first registration wins if collisions).
_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in COLUMN_ALIASES.items():
    for _alias in _aliases:
        key = _alias.lower()
        if key not in _ALIAS_TO_CANONICAL:
            _ALIAS_TO_CANONICAL[key] = _canonical


def _normalize_header(name: str) -> str:
    return str(name).strip().lower().replace("-", "_")


def map_row(row: dict[str, Any]) -> dict[str, Any]:
    """Adapt one raw export row to canonical keys; preserve unmapped extras."""
    adapted: dict[str, Any] = {}
    extras: dict[str, Any] = {}

    for key, value in row.items():
        if key is None:
            continue
        raw_key = str(key).strip()
        if not raw_key:
            continue
        canonical = _ALIAS_TO_CANONICAL.get(_normalize_header(raw_key))
        if canonical is None:
            extras[raw_key] = value
            continue
        # First non-empty wins if duplicate aliases appear in one row.
        if canonical in adapted and adapted[canonical] not in (None, ""):
            continue
        adapted[canonical] = value

    adapted.update(extras)
    adapted.setdefault("source", SOURCE_PLAY_PUBLIC_EXPORT)
    return adapted


def map_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [map_row(row) for row in rows]
