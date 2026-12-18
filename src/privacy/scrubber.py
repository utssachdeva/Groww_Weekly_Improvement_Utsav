"""Privacy scrubber: redact PII in review title/text after normalize.

Runs before any theme/LLM call. Identity fields should already be gone from
normalize; we assert/strip again as defense in depth.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.models import Review
from src.normalize import assert_no_identity_fields, strip_identity_keys
from src.privacy.patterns import (
    EMAIL_RE,
    LONG_ID_RE,
    PAN_RE,
    PHONE_RE,
    RULE_EMAIL,
    RULE_IDENTITY_KEY,
    RULE_LONG_ID,
    RULE_PAN,
    RULE_PHONE,
    RULE_URL,
    URL_RE,
    url_needs_redaction,
)

logger = logging.getLogger(__name__)

DEFAULT_REDACTION_TOKEN = "[redacted]"


@dataclass
class ScrubResult:
    """One scrubbed review plus which rules fired (not persisted in pulse)."""

    review: Review
    pii_flags: list[str] = field(default_factory=list)


@dataclass
class ScrubBatchStats:
    input_count: int = 0
    kept: int = 0
    scrubbed: int = 0
    dropped_empty_after_scrub: int = 0
    flags_histogram: dict[str, int] = field(default_factory=dict)


@dataclass
class ScrubBatchResult:
    results: list[ScrubResult] = field(default_factory=list)
    stats: ScrubBatchStats = field(default_factory=ScrubBatchStats)

    @property
    def reviews(self) -> list[Review]:
        return [r.review for r in self.results]


def _collapse_spaces(text: str) -> str:
    return " ".join(text.split())


def scrub_text(
    text: str,
    *,
    token: str = DEFAULT_REDACTION_TOKEN,
) -> tuple[str, list[str]]:
    """Apply PII regex pack to a single string. Returns (scrubbed, flags)."""
    if not text:
        return text, []

    flags: list[str] = []
    out = text

    def _sub(pattern, rule: str, current: str) -> str:
        nonlocal flags

        def repl(match: Any) -> str:
            if rule not in flags:
                flags.append(rule)
            return token

        return pattern.sub(repl, current)

    # URLs first so email-in-URL is handled as url_token, not a bare email hole.
    def _url_repl(match: Any) -> str:
        url = match.group(0)
        if url_needs_redaction(url):
            if RULE_URL not in flags:
                flags.append(RULE_URL)
            return token
        return url

    out = URL_RE.sub(_url_repl, out)
    out = _sub(EMAIL_RE, RULE_EMAIL, out)
    out = _sub(PHONE_RE, RULE_PHONE, out)
    out = _sub(PAN_RE, RULE_PAN, out)
    out = _sub(LONG_ID_RE, RULE_LONG_ID, out)

    if flags:
        out = _collapse_spaces(out).strip()
    return out, flags


def scrub_review(
    review: Review,
    *,
    token: str = DEFAULT_REDACTION_TOKEN,
) -> ScrubResult:
    """Scrub title + text; return wrapper with pii_flags."""
    title, title_flags = scrub_text(review.title, token=token)
    text, text_flags = scrub_text(review.text, token=token)
    flags = list(dict.fromkeys([*title_flags, *text_flags]))

    scrubbed = review.model_copy(update={"title": title, "text": text})
    # Defense in depth: serialized form must not grow identity keys.
    assert_no_identity_fields(scrubbed.model_dump())
    return ScrubResult(review=scrubbed, pii_flags=flags)


def scrub_review_dict(
    review_dict: dict[str, Any],
    *,
    token: str = DEFAULT_REDACTION_TOKEN,
) -> tuple[dict[str, Any], list[str]]:
    """Scrub a review-shaped dict; strip leftover identity keys (EC-P2-04)."""
    cleaned, had_identity = _apply_identity_strip(review_dict)
    review = Review.model_validate(cleaned)
    result = scrub_review(review, token=token)
    flags = list(result.pii_flags)
    if had_identity and RULE_IDENTITY_KEY not in flags:
        flags.append(RULE_IDENTITY_KEY)
    out = result.review.model_dump()
    assert_no_identity_fields(out)
    return out, flags


def _apply_identity_strip(data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    stripped = strip_identity_keys(data)
    return stripped, len(stripped) < len(data)


def scrub_reviews(
    reviews: list[Review],
    *,
    token: str = DEFAULT_REDACTION_TOKEN,
    drop_empty: bool = True,
) -> ScrubBatchResult:
    """Scrub a batch. Optionally drop reviews whose text is empty after scrub.

    EC-P2-12: text that was only an email → keep token or drop; never crash.
    Default keeps a lone ``[redacted]`` so grammar stays; empty string drops.
    """
    stats = ScrubBatchStats(input_count=len(reviews))
    kept: list[ScrubResult] = []

    for review in reviews:
        result = scrub_review(review, token=token)

        text = result.review.text.strip()
        if drop_empty and not text:
            stats.dropped_empty_after_scrub += 1
            continue

        if result.pii_flags:
            stats.scrubbed += 1
            for flag in result.pii_flags:
                stats.flags_histogram[flag] = stats.flags_histogram.get(flag, 0) + 1

        kept.append(result)

    stats.kept = len(kept)
    # Info: counts + flag histogram only — never full review bodies (EC-P2-13 / P2-M8).
    logger.info(
        "privacy scrubbed=%s kept=%s dropped_empty=%s flags=%s",
        stats.scrubbed,
        stats.kept,
        stats.dropped_empty_after_scrub,
        dict(stats.flags_histogram),
    )
    return ScrubBatchResult(results=kept, stats=stats)


def write_privacy_audit(
    batch: ScrubBatchResult,
    week_id: str,
    *,
    runs_dir: Path | str | None = None,
    redaction_token: str = DEFAULT_REDACTION_TOKEN,
) -> Path:
    """Persist P2 sidecar under data/runs/{week_id}/privacy.json (counts + flags only).

    Does not store review bodies — only review_ids that fired scrub rules (P2-S3).
    """
    root = Path(runs_dir) if runs_dir is not None else Path("data/runs")
    out_dir = root / week_id
    out_dir.mkdir(parents=True, exist_ok=True)
    flagged = [
        {"review_id": r.review.review_id, "pii_flags": list(r.pii_flags)}
        for r in batch.results
        if r.pii_flags
    ]
    payload = {
        "week_id": week_id,
        "redaction_token": redaction_token,
        "input_count": batch.stats.input_count,
        "kept": batch.stats.kept,
        "scrubbed": batch.stats.scrubbed,
        "dropped_empty_after_scrub": batch.stats.dropped_empty_after_scrub,
        "flags_histogram": dict(sorted(batch.stats.flags_histogram.items())),
        "flagged_reviews": flagged,
    }
    path = out_dir / "privacy.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
