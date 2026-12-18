"""Read-only data access, multi-week theme trends, and theme drill-down analytics.

All functions read strictly from local PII-scrubbed artifacts:
- data/runs/{week_id}/pulse.json
- data/runs/{week_id}/themes.json
- data/runs/{week_id}/manifest.json
- data/cleaned/{week_id}.json
"""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.theme.lexicon import find_hits
from src.theme.taxonomy import DEFAULT_TIE_BREAK_PRIORITY, OTHER_THEME_ID, label_for

logger = logging.getLogger(__name__)

ISO_WEEK_RE = re.compile(r"^\d{4}-W(0[1-9]|[1-4]\d|5[0-3])$")
THEME_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
MAX_WEEK_FILTER = 60


class NotFoundError(LookupError):
    """Requested week or theme artifact does not exist."""


class InvalidFilterError(ValueError):
    """A client-supplied filter value is malformed."""


class ArtifactError(RuntimeError):
    """A local artifact exists but cannot be read or parsed."""


def is_valid_week_id(week_id: str) -> bool:
    return bool(ISO_WEEK_RE.match(week_id or ""))


def is_valid_theme_id(theme_id: str) -> bool:
    return bool(THEME_ID_RE.match(theme_id or ""))


def _require_week_id(week_id: str) -> None:
    if not is_valid_week_id(week_id):
        raise NotFoundError(f"Week '{week_id[:40]}' not found.")


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        logger.warning("Unreadable artifact %s: %s", path, exc)
        raise ArtifactError(f"Artifact '{path.name}' is unreadable.") from exc


def _rating(r: dict[str, Any]) -> int | None:
    value = r.get("rating")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    star = int(value)
    return star if 1 <= star <= 5 else None


def _text(r: dict[str, Any], key: str = "text") -> str:
    value = r.get(key)
    return value.strip() if isinstance(value, str) else ""


def _safe_url(*candidates: Any) -> str | None:
    for url in candidates:
        if isinstance(url, str) and url.lower().startswith("https://"):
            return url
    return None


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return f"{cut or text[:limit]}…"


def _iso_week_from_timestamp(ts: Any) -> str | None:
    if not ts or not isinstance(ts, str):
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        iso = dt.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    except ValueError:
        return None


def _date_only(ts: Any) -> str:
    return ts[:10] if isinstance(ts, str) and ts else ""


def _review_items(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        raw = raw.get("reviews")
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def _theme_list(themes_raw: Any) -> list[dict[str, Any]]:
    themes = themes_raw.get("themes") if isinstance(themes_raw, dict) else None
    if not isinstance(themes, list):
        return []
    return [t for t in themes if isinstance(t, dict) and isinstance(t.get("theme_id"), str)]


def _review_ids(theme: dict[str, Any]) -> list[str]:
    ids = theme.get("review_ids")
    if not isinstance(ids, list):
        return []
    return [rid for rid in ids if isinstance(rid, str)]


def _load_cleaned_reviews(data_dir: Path, week_id: str) -> list[dict[str, Any]]:
    cleaned_path = data_dir / "cleaned" / f"{week_id}.json"
    if not cleaned_path.exists():
        return []
    return _review_items(_read_json(cleaned_path))


def list_weeks(data_dir: Path) -> list[dict[str, Any]]:
    """Return available weekly runs sorted newest-first."""
    runs_dir = data_dir / "runs"
    if not runs_dir.exists():
        return []

    weeks: list[dict[str, Any]] = []
    for entry in sorted(runs_dir.iterdir(), key=lambda p: p.name, reverse=True):
        if not entry.is_dir() or not is_valid_week_id(entry.name):
            continue
        pulse_path = entry / "pulse.json"
        if not pulse_path.exists():
            continue
        try:
            pulse = _read_json(pulse_path)
            manifest_path = entry / "manifest.json"
            manifest = _read_json(manifest_path) if manifest_path.exists() else {}
            reviews = _load_cleaned_reviews(data_dir, entry.name)
        except ArtifactError:
            continue
        if not isinstance(pulse, dict):
            continue
        if not isinstance(manifest, dict):
            manifest = {}

        dates = sorted(d for d in (_date_only(r.get("submitted_at", "")) for r in reviews) if d)
        ratings = [s for s in (_rating(r) for r in reviews) if s is not None]
        avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None

        weeks.append(
            {
                "week_id": entry.name,
                "title": pulse.get("title", f"Groww Weekly Review Pulse — {entry.name}"),
                "headline": pulse.get("headline", ""),
                "compose_mode": pulse.get("compose_mode", "template_fallback"),
                "total_reviews": len(reviews),
                "avg_rating": avg_rating,
                "window_start": dates[0] if dates else None,
                "window_end": dates[-1] if dates else None,
                "doc_url": _safe_url(manifest.get("doc_url"), pulse.get("doc_url")),
                "email_sent_at": manifest.get("email_sent_at"),
            }
        )
    return weeks


def _parse_week_filter(selected_weeks: list[str] | None) -> set[str] | None:
    if not selected_weeks:
        return None
    cleaned = {w.strip() for w in selected_weeks if w and w.strip()}
    if len(cleaned) > MAX_WEEK_FILTER:
        raise InvalidFilterError(f"At most {MAX_WEEK_FILTER} weeks can be selected.")
    bad = sorted(w for w in cleaned if not is_valid_week_id(w))
    if bad:
        raise InvalidFilterError(f"Invalid ISO week '{bad[0][:20]}'; expected YYYY-Www.")
    return cleaned or None


def get_week_detail(
    data_dir: Path,
    week_id: str,
    *,
    selected_weeks: list[str] | None = None,
) -> dict[str, Any]:
    """Return full pulse, all <=5 theme summaries, and delivery manifest for one week.

    When `selected_weeks` is provided, filters reviews, window stats, theme metrics,
    and quotes to only those ISO weeks.
    """
    _require_week_id(week_id)
    week_filter = _parse_week_filter(selected_weeks)
    run_dir = data_dir / "runs" / week_id
    pulse_path = run_dir / "pulse.json"
    themes_path = run_dir / "themes.json"
    if not pulse_path.exists():
        raise NotFoundError(f"Week '{week_id}' not found.")

    pulse = _read_json(pulse_path)
    if not isinstance(pulse, dict):
        raise ArtifactError("Artifact 'pulse.json' is malformed.")
    pulse = {
        **pulse,
        "top_themes": [t for t in pulse.get("top_themes") or [] if isinstance(t, dict)],
        "quotes": [q for q in pulse.get("quotes") or [] if isinstance(q, dict)],
        "actions": [a for a in pulse.get("actions") or [] if isinstance(a, dict)],
        "headline": pulse.get("headline") or "",
    }
    manifest_path = run_dir / "manifest.json"
    manifest = _read_json(manifest_path) if manifest_path.exists() else {}
    if not isinstance(manifest, dict):
        manifest = {}

    all_reviews = _load_cleaned_reviews(data_dir, week_id)
    available_iso_weeks = sorted(
        {
            wk
            for wk in (_iso_week_from_timestamp(r.get("submitted_at", "")) for r in all_reviews)
            if wk
        }
    )

    if week_filter and available_iso_weeks:
        # Weeks outside this run's window contribute nothing; drop them so labels and
        # subset detection reflect only weeks that actually exist.
        week_filter = (week_filter & set(available_iso_weeks)) or week_filter
    is_subset = bool(week_filter) and week_filter != set(available_iso_weeks)

    reviews = (
        [
            r
            for r in all_reviews
            if _iso_week_from_timestamp(r.get("submitted_at", "")) in week_filter
        ]
        if week_filter
        else all_reviews
    )

    all_themes: list[dict[str, Any]] = []
    review_theme_map: dict[str, str] = {}
    if themes_path.exists():
        themes_raw = _read_json(themes_path)
        if not is_subset:
            for t in _theme_list(themes_raw):
                all_themes.append(
                    {
                        "theme_id": t["theme_id"],
                        "label": t.get("label") or label_for(t["theme_id"]),
                        "count": t.get("count", len(_review_ids(t))),
                        "avg_rating": t.get("avg_rating"),
                        "severity_score": t.get("severity_score"),
                    }
                )
        else:
            for t in _theme_list(themes_raw):
                for rid in _review_ids(t):
                    review_theme_map[rid] = t["theme_id"]

            theme_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in reviews:
                tid = review_theme_map.get(r.get("review_id", ""))
                if tid:
                    theme_buckets[tid].append(r)

            for t in _theme_list(themes_raw):
                tid = t["theme_id"]
                t_revs = theme_buckets.get(tid, [])
                cnt = len(t_revs)
                t_ratings = [s for s in (_rating(r) for r in t_revs) if s is not None]
                avg_r = round(sum(t_ratings) / len(t_ratings), 4) if t_ratings else None
                sev = round(cnt * (5.0 - avg_r), 2) if (cnt > 0 and avg_r is not None) else 0.0
                all_themes.append(
                    {
                        "theme_id": tid,
                        "label": t.get("label") or label_for(tid),
                        "count": cnt,
                        "avg_rating": avg_r,
                        "severity_score": sev,
                    }
                )
            all_themes.sort(key=lambda x: (-(x["severity_score"] or 0.0), -x["count"]))

    dates = sorted(d for d in (_date_only(r.get("submitted_at", "")) for r in reviews) if d)
    ratings = [s for s in (_rating(r) for r in reviews) if s is not None]

    # When filtered to a subset of ISO weeks, recompute top_themes, quotes, and headline
    # so every card on the page reflects the selected weeks.
    if is_subset:
        non_empty_themes = [t for t in all_themes if t["count"] > 0]
        top3 = non_empty_themes[:3]
        filtered_top_themes: list[dict[str, Any]] = []
        filtered_quotes: list[dict[str, Any]] = []

        for t in top3:
            tid = t["theme_id"]
            t_revs = [r for r in reviews if review_theme_map.get(r.get("review_id", "")) == tid]
            low_cnt = sum(1 for r in t_revs if (_rating(r) or 0) in (1, 2))
            low_pct = round((low_cnt / len(t_revs)) * 100) if t_revs else 0
            avg_display = f"{t['avg_rating']:.1f}" if t["avg_rating"] is not None else "—"
            filtered_top_themes.append(
                {
                    "theme_id": tid,
                    "label": t["label"],
                    "summary": (
                        f"{t['count']} reviews in the selected window, averaging {avg_display}★ "
                        f"with {low_pct}% 1–2 star feedback."
                    ),
                    "count": t["count"],
                    "avg_rating": t["avg_rating"] or 0.0,
                    "severity_score": t["severity_score"] or 0.0,
                }
            )
            # Pick a representative low-star quote with substantial text
            candidates = sorted(
                (
                    r
                    for r in t_revs
                    if _rating(r) is not None and len(_text(r)) >= 20
                ),
                key=lambda r: (_rating(r), -len(_text(r))),
            )
            if candidates:
                best = candidates[0]
                filtered_quotes.append(
                    {
                        "text": _truncate(_text(best), 220),
                        "theme_id": tid,
                        "rating": _rating(best),
                        "review_id": best.get("review_id"),
                    }
                )

        sorted_sel = sorted(week_filter) if week_filter else []
        scope_label = (
            sorted_sel[0]
            if len(sorted_sel) == 1
            else f"{len(sorted_sel)} selected weeks ({sorted_sel[0]} – {sorted_sel[-1]})"
        )
        if top3:
            top_names = ", ".join(t["label"] for t in top3)
            headline = (
                f"Across {scope_label}, {len(reviews):,} reviews were analyzed — "
                f"led by {top_names}."
            )
        else:
            headline = f"No reviews found for {scope_label}."

        pulse = {
            **pulse,
            "headline": headline,
            "top_themes": filtered_top_themes,
            "quotes": filtered_quotes,
        }

    return {
        "week_id": week_id,
        "available_iso_weeks": available_iso_weeks,
        "selected_iso_weeks": sorted(week_filter) if week_filter else available_iso_weeks,
        "window": {
            "start": dates[0] if dates else None,
            "end": dates[-1] if dates else None,
            "total_reviews": len(reviews),
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        },
        "pulse": pulse,
        "themes": all_themes,
        "delivery": {
            "doc_url": _safe_url(manifest.get("doc_url"), pulse.get("doc_url")),
            "doc_appended_at": manifest.get("doc_appended_at"),
            "email_subject": manifest.get("email_subject"),
            "email_sent_at": manifest.get("email_sent_at"),
            "email_dry_run": manifest.get("email_dry_run"),
            "mcp_server": manifest.get("mcp_server"),
        },
    }


def get_theme_trends(
    data_dir: Path,
    *,
    weeks: int = 8,
    selected_weeks: list[str] | None = None,
) -> dict[str, Any]:
    """Compute per-ISO-week frequency and avg rating for each fixed theme over the last X weeks.

    Joins review_id -> theme_id across saved runs with each review's submitted_at ISO week
    from data/cleaned/*.json so true weekly trends work immediately even with 1 saved run.
    """
    week_filter = _parse_week_filter(selected_weeks)
    runs_dir = data_dir / "runs"
    cleaned_dir = data_dir / "cleaned"
    if not runs_dir.exists() or not cleaned_dir.exists():
        return {"requested_weeks": weeks, "available_weeks": 0, "weeks": [], "series": []}

    # Map review_id -> theme_id (newest run wins if a review appears in multiple windows).
    review_theme: dict[str, str] = {}
    for entry in sorted(runs_dir.iterdir(), key=lambda p: p.name):
        themes_path = entry / "themes.json"
        if not entry.is_dir() or not is_valid_week_id(entry.name) or not themes_path.exists():
            continue
        try:
            themes_raw = _read_json(themes_path)
        except ArtifactError:
            continue
        for t in _theme_list(themes_raw):
            tid = t["theme_id"]
            for rid in _review_ids(t):
                review_theme[rid] = tid

    # Collect unique cleaned reviews with their ISO week & rating.
    reviews_by_id: dict[str, dict[str, Any]] = {}
    for cleaned_file in sorted(cleaned_dir.glob("*.json"), key=lambda p: p.name):
        if not is_valid_week_id(cleaned_file.stem):
            continue
        try:
            items = _review_items(_read_json(cleaned_file))
        except ArtifactError:
            continue
        for r in items:
            rid = r.get("review_id")
            if isinstance(rid, str) and rid:
                reviews_by_id[rid] = r

    # Bucket: iso_week -> theme_id -> list[rating]
    buckets: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    seen_themes: set[str] = set()
    for rid, r in reviews_by_id.items():
        tid = review_theme.get(rid)
        if not tid:
            continue
        iso_week = _iso_week_from_timestamp(r.get("submitted_at", ""))
        rating = _rating(r)
        if not iso_week or rating is None:
            continue
        buckets[iso_week][tid].append(rating)
        seen_themes.add(tid)

    all_iso_weeks = sorted(buckets.keys())
    if week_filter:
        chosen_weeks = [wk for wk in all_iso_weeks if wk in week_filter]
    else:
        chosen_weeks = all_iso_weeks[-weeks:] if weeks > 0 else all_iso_weeks

    # Deterministic theme order: locked 5 taxonomy + other if present.
    ordered_themes = list(DEFAULT_TIE_BREAK_PRIORITY)
    if OTHER_THEME_ID in seen_themes:
        ordered_themes.append(OTHER_THEME_ID)

    series: list[dict[str, Any]] = []
    for tid in ordered_themes:
        counts: list[int] = []
        avg_ratings: list[float | None] = []
        total_count = 0
        for wk in chosen_weeks:
            ratings = buckets[wk].get(tid, [])
            c = len(ratings)
            counts.append(c)
            total_count += c
            avg_ratings.append(round(sum(ratings) / c, 2) if c else None)
        series.append(
            {
                "theme_id": tid,
                "label": label_for(tid),
                "total_count": total_count,
                "counts": counts,
                "avg_ratings": avg_ratings,
            }
        )

    return {
        "requested_weeks": weeks,
        "available_weeks": len(all_iso_weeks),
        "weeks": chosen_weeks,
        "series": series,
    }


def get_theme_drilldown(
    data_dir: Path,
    week_id: str,
    theme_id: str,
    *,
    rating: int | None = None,
    rating_group: str | None = None,
    subtopic: str | None = None,
    selected_weeks: list[str] | None = None,
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    """One-level-deeper drill-down for a theme: sub-topic phrases, rating histogram, and scrubbed reviews."""
    _require_week_id(week_id)
    if not is_valid_theme_id(theme_id):
        raise NotFoundError(f"Theme '{theme_id[:40]}' not found in week '{week_id}'.")
    week_filter = _parse_week_filter(selected_weeks)
    themes_path = data_dir / "runs" / week_id / "themes.json"
    if not themes_path.exists():
        raise NotFoundError(f"Week '{week_id}' not found.")

    themes_raw = _read_json(themes_path)
    theme_obj = next((t for t in _theme_list(themes_raw) if t["theme_id"] == theme_id), None)
    if theme_obj is None:
        raise NotFoundError(f"Theme '{theme_id}' not found in week '{week_id}'.")

    target_ids = set(_review_ids(theme_obj))
    reviews = [
        r
        for r in _load_cleaned_reviews(data_dir, week_id)
        if r.get("review_id") in target_ids
        and _rating(r) is not None
        and (
            not week_filter
            or _iso_week_from_timestamp(r.get("submitted_at", "")) in week_filter
        )
    ]

    # Compute rating distribution and lexicon sub-topic hits across all reviews in this theme.
    rating_dist = {str(star): 0 for star in range(1, 6)}
    subtopic_ratings: dict[str, list[int]] = defaultdict(list)
    enriched_reviews: list[dict[str, Any]] = []

    for r in reviews:
        r_rating = _rating(r) or 0
        rating_dist[str(r_rating)] += 1

        title = _text(r, "title")
        text = _text(r)
        hits = find_hits(f"{title} {text}".strip())
        phrases = sorted({h.phrase.lower() for h in hits if h.theme_id == theme_id})
        for phrase in phrases:
            subtopic_ratings[phrase].append(r_rating)

        submitted_at = r.get("submitted_at")
        enriched_reviews.append(
            {
                "review_id": r.get("review_id"),
                "rating": r_rating,
                "title": title,
                "text": text,
                "submitted_at": submitted_at if isinstance(submitted_at, str) else "",
                "matched_phrases": phrases,
            }
        )

    subtopics = sorted(
        (
            {
                "phrase": phrase,
                "count": len(r_list),
                "avg_rating": round(sum(r_list) / len(r_list), 2),
            }
            for phrase, r_list in subtopic_ratings.items()
        ),
        key=lambda item: (-item["count"], item["phrase"]),
    )

    # Apply optional filters to the review feed.
    filtered = enriched_reviews
    if rating is not None:
        filtered = [r for r in filtered if r["rating"] == rating]
    elif rating_group == "low":
        filtered = [r for r in filtered if r["rating"] in (1, 2)]
    elif rating_group == "mid":
        filtered = [r for r in filtered if r["rating"] == 3]
    elif rating_group == "high":
        filtered = [r for r in filtered if r["rating"] in (4, 5)]

    if subtopic:
        subtopic_lc = subtopic.strip().lower()
        filtered = [r for r in filtered if subtopic_lc in r["matched_phrases"]]

    # Sort newest first.
    filtered.sort(key=lambda r: r.get("submitted_at", ""), reverse=True)

    total_filtered = len(filtered)
    start = (page - 1) * limit
    end = start + limit
    page_items = filtered[start:end]

    if week_filter:
        t_ratings = [s for s in (_rating(r) for r in reviews) if s is not None]
        theme_count = len(reviews)
        theme_avg = round(sum(t_ratings) / len(t_ratings), 4) if t_ratings else None
        theme_sev = (
            round(theme_count * (5.0 - theme_avg), 2)
            if (theme_count > 0 and theme_avg is not None)
            else 0.0
        )
    else:
        theme_count = theme_obj.get("count", len(reviews))
        theme_avg = theme_obj.get("avg_rating")
        theme_sev = theme_obj.get("severity_score")

    return {
        "week_id": week_id,
        "theme": {
            "theme_id": theme_id,
            "label": theme_obj.get("label") or label_for(theme_id),
            "count": theme_count,
            "avg_rating": theme_avg,
            "severity_score": theme_sev,
        },
        "rating_distribution": rating_dist,
        "subtopics": subtopics,
        "reviews": {
            "items": page_items,
            "total": total_filtered,
            "page": page,
            "limit": limit,
            "has_more": end < total_filtered,
        },
    }
