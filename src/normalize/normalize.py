"""Normalize adapted raw rows into canonical Review models.

Drops empty text, emojis (strip), short (&lt; min_words), non-English, invalid
ratings, out-of-window dates, identity columns, and wrong-package rows.
Dedupes by review_id (or stable hash).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.models import IDENTITY_FIELDS, PipelineError, Review
from src.normalize.dates import parse_submitted_at, to_iso_utc, window_bounds
from src.normalize.text_quality import count_words, is_english, strip_emojis

# Extra identity-ish keys seen in messy Play exports (defense in depth before P2).
_EXTRA_IDENTITY = frozenset(
    {
        "userimage",
        "thumburl",
        "thumb_url",
        "replycontent",
        "reply_content",
        "repliername",
        "replier_name",
    }
)


@dataclass
class NormalizeStats:
    input_count: int = 0
    kept: int = 0
    dropped_empty_text: int = 0
    dropped_short: int = 0
    dropped_non_english: int = 0
    dropped_bad_rating: int = 0
    dropped_bad_date: int = 0
    dropped_out_of_window: int = 0
    dropped_wrong_package: int = 0
    dropped_duplicate: int = 0
    generated_ids: int = 0


@dataclass
class NormalizeResult:
    reviews: list[Review] = field(default_factory=list)
    stats: NormalizeStats = field(default_factory=NormalizeStats)
    window_start: str = ""
    window_end: str = ""


class VolumeGateError(Exception):
    """Raised when text-bearing reviews in window are below the configured minimum."""

    def __init__(self, code: str, message: str, details: dict | None = None) -> None:
        self.code = code
        self.details = details or {}
        super().__init__(message)


def coerce_rating(value: Any) -> int | None:
    """Return 1–5 int, or None if invalid. Never store 0 or 6."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 1 <= value <= 5 else None
    if isinstance(value, float):
        if value.is_integer() and 1 <= int(value) <= 5:
            return int(value)
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            as_float = float(text)
        except ValueError:
            return None
        if as_float.is_integer() and 1 <= int(as_float) <= 5:
            return int(as_float)
        return None
    return None


def stable_review_id(text: str, submitted_at: str, rating: int) -> str:
    payload = f"{text}|{submitted_at}|{rating}".encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()[:16]
    return f"hash-{digest}"


def strip_identity_keys(row: dict[str, Any]) -> dict[str, Any]:
    """Drop reviewer identity fields (EC-P1-13). Case-insensitive key match."""
    out: dict[str, Any] = {}
    for key, value in row.items():
        low = str(key).strip().lower().replace("-", "_")
        if key in IDENTITY_FIELDS or low in {f.lower() for f in IDENTITY_FIELDS}:
            continue
        if low in _EXTRA_IDENTITY:
            continue
        out[key] = value
    return out


def normalize_records(
    records: list[dict[str, Any]],
    *,
    package_id: str,
    locale: str,
    lookback_weeks: int,
    now: datetime | None = None,
    week_id: str | None = None,
    min_words: int = 8,
    english_only: bool = True,
) -> NormalizeResult:
    """Map adapted ingest rows → Review list with text-quality + window + dedupe."""
    start, end = window_bounds(lookback_weeks, now=now, week_id=week_id)
    stats = NormalizeStats(input_count=len(records))
    result = NormalizeResult(
        stats=stats,
        window_start=to_iso_utc(start),
        window_end=to_iso_utc(end),
    )

    seen_ids: set[str] = set()
    kept: list[Review] = []

    for raw in records:
        if not isinstance(raw, dict):
            continue

        row = strip_identity_keys(raw)

        text = row.get("text")
        if text is None:
            stats.dropped_empty_text += 1
            continue
        text_str = strip_emojis(str(text))
        if not text_str:
            stats.dropped_empty_text += 1
            continue

        if count_words(text_str) < min_words:
            stats.dropped_short += 1
            continue

        if english_only and not is_english(text_str):
            stats.dropped_non_english += 1
            continue

        rating = coerce_rating(row.get("rating"))
        if rating is None:
            stats.dropped_bad_rating += 1
            continue

        dt = parse_submitted_at(row.get("submitted_at"))
        if dt is None:
            stats.dropped_bad_date += 1
            continue
        if dt > end or dt < start:
            stats.dropped_out_of_window += 1
            continue

        row_package = row.get("package_id")
        if row_package not in (None, ""):
            if str(row_package).strip() != package_id:
                stats.dropped_wrong_package += 1
                continue

        submitted_at = to_iso_utc(dt)
        title_raw = "" if row.get("title") is None else str(row.get("title"))
        title = strip_emojis(title_raw)
        source = str(row.get("source") or "play_public_export")

        review_id_raw = row.get("review_id")
        if review_id_raw in (None, ""):
            review_id = stable_review_id(text_str, submitted_at, rating)
            stats.generated_ids += 1
        else:
            review_id = str(review_id_raw).strip()

        if review_id in seen_ids:
            stats.dropped_duplicate += 1
            continue
        seen_ids.add(review_id)

        kept.append(
            Review(
                review_id=review_id,
                package_id=package_id,
                rating=rating,
                title=title,
                text=text_str,
                submitted_at=submitted_at,
                locale=locale,
                source=source,
            )
        )

    stats.kept = len(kept)
    result.reviews = kept
    return result


def write_cleaned_reviews(reviews: list[Review], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [r.model_dump() for r in reviews]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def enforce_volume_gate(
    reviews: list[Review],
    *,
    min_reviews_with_text: int,
    week_id: str,
    lookback_weeks: int,
) -> None:
    """Raise VolumeGateError when count is below the configured minimum."""
    count = len(reviews)
    if count >= min_reviews_with_text:
        return
    raise VolumeGateError(
        "insufficient_volume",
        (
            f"Only {count} text-bearing reviews in window "
            f"(need ≥ {min_reviews_with_text}). "
            f"Operator may widen lookback within 8–12 weeks "
            f"(current lookback_weeks={lookback_weeks})."
        ),
        details={
            "week_id": week_id,
            "count": count,
            "min_reviews_with_text": min_reviews_with_text,
            "lookback_weeks": lookback_weeks,
            "hint": "Widen --lookback-weeks within 8–12 if more public reviews exist.",
        },
    )


def write_errors_json(
    week_id: str,
    code: str,
    message: str,
    *,
    runs_dir: Path | None = None,
    details: dict | None = None,
) -> Path:
    """Write data/runs/{week_id}/errors.json (fail-closed artifact)."""
    root = runs_dir if runs_dir is not None else Path("data/runs")
    out_dir = root / week_id
    out_dir.mkdir(parents=True, exist_ok=True)
    err = PipelineError(code=code, message=message, details=details)
    path = out_dir / "errors.json"
    path.write_text(err.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def assert_no_identity_fields(review_dict: dict[str, Any]) -> None:
    """Test/helper: cleaned review dict must not contain identity keys."""
    for key in review_dict:
        low = str(key).strip().lower().replace("-", "_")
        if key in IDENTITY_FIELDS or low in {f.lower() for f in IDENTITY_FIELDS}:
            raise AssertionError(f"Identity field present in cleaned review: {key!r}")
        if low in _EXTRA_IDENTITY:
            raise AssertionError(f"Identity-like field present in cleaned review: {key!r}")
