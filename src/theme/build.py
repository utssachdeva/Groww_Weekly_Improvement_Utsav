"""Aggregate assignments into ThemeSet, enforce ≤5 hard cap, rank top N."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.models import Review, Theme, ThemeSet
from src.theme.assign import Assignment, assign_reviews
from src.theme.taxonomy import (
    DEFAULT_TIE_BREAK_PRIORITY,
    OTHER_THEME_ID,
    label_for,
)

# When merging orphan / excess ids, prefer these siblings.
_NEAREST_SIBLING: dict[str, str] = {
    "kyc_onboarding": "investing_ux",
    "payouts_withdrawals": "investing_ux",
    "kyc": "investing_ux",
    "withdraw": "investing_ux",
    "withdrawal": "investing_ux",
    "fees": "charges_fees",
    "charges": "charges_fees",
    "crash": "trading_reliability",
    "support": "support_resolution",
    # Overflow bucket folds into investing_ux (misc product/UX catch-all).
    OTHER_THEME_ID: "investing_ux",
}

# Locked primary taxonomy ids — prefer keeping these over ``other`` under the cap.
_PRIMARY_THEME_IDS = frozenset(
    {
        "support_resolution",
        "trading_reliability",
        "charges_fees",
        "fo_margins",
        "investing_ux",
    }
)


class ThemeBuildError(Exception):
    """Fail-closed theme stage errors (e.g. too_few_themes)."""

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


@dataclass
class ThemeBuildResult:
    theme_set: ThemeSet
    assignments: list[Assignment]
    review_by_id: dict[str, Review]


def severity_score(count: int, avg_rating: float) -> float:
    """Architecture severity: count × (5 − avg_rating)."""
    return float(count) * (5.0 - float(avg_rating))


def _avg(ratings: list[int]) -> float:
    if not ratings:
        return 0.0
    return sum(ratings) / len(ratings)


def aggregate_themes(
    reviews: list[Review],
    assignments: list[Assignment],
    *,
    week_id: str,
) -> ThemeSet:
    """Group by theme_id. Unknown assignment review_ids are ignored (EC-P3-05)."""
    by_id = {r.review_id: r for r in reviews}
    buckets: dict[str, list[str]] = {}

    for asg in assignments:
        if asg.review_id not in by_id:
            continue  # hallucinated id — ignore
        buckets.setdefault(asg.theme_id, []).append(asg.review_id)

    # Coverage: every real review must be mapped (EC-P3-04).
    assigned_ids = {rid for ids in buckets.values() for rid in ids}
    for review in reviews:
        if review.review_id not in assigned_ids:
            buckets.setdefault(OTHER_THEME_ID, []).append(review.review_id)

    themes: list[Theme] = []
    for theme_id, review_ids in buckets.items():
        # Deduplicate while preserving order
        seen: set[str] = set()
        unique_ids: list[str] = []
        for rid in review_ids:
            if rid in seen:
                continue
            seen.add(rid)
            unique_ids.append(rid)
        ratings = [by_id[rid].rating for rid in unique_ids if rid in by_id]
        count = len(unique_ids)
        avg = _avg(ratings)
        themes.append(
            Theme(
                theme_id=theme_id,
                label=label_for(theme_id),
                review_ids=unique_ids,
                count=count,
                avg_rating=round(avg, 4),
                severity_score=round(severity_score(count, avg), 4),
            )
        )

    themes.sort(
        key=lambda t: (
            -(t.severity_score or 0.0),
            -(t.count or 0),
            t.theme_id,
        )
    )
    return ThemeSet(week_id=week_id, themes=themes)


def enforce_theme_cap(
    theme_set: ThemeSet,
    *,
    max_themes: int = 5,
) -> ThemeSet:
    """Hard merge until len(themes) ≤ max_themes (EC-P3-01 / P3-M2 / P3-M5).

    Lowest-count themes merge into nearest sibling or ``other``. Review ids
    are preserved; no silent drop of coverage.
    """
    if max_themes < 1:
        raise ValueError("max_themes must be >= 1")

    themes = list(theme_set.themes)
    while len(themes) > max_themes:
        other = next((t for t in themes if t.theme_id == OTHER_THEME_ID), None)
        primaries = [t for t in themes if t.theme_id in _PRIMARY_THEME_IDS]
        orphans = [
            t
            for t in themes
            if t.theme_id != OTHER_THEME_ID and t.theme_id not in _PRIMARY_THEME_IDS
        ]

        # Prefer folding overflow/orphans before dropping a locked taxonomy id.
        if other is not None and len(primaries) >= max_themes:
            victim = other
        elif orphans:
            victim = min(orphans, key=lambda t: (t.count, t.theme_id))
        elif other is not None:
            victim = other
        elif primaries:
            victim = min(primaries, key=lambda t: (t.count, t.theme_id))
        else:
            break

        target_id = _NEAREST_SIBLING.get(victim.theme_id, OTHER_THEME_ID)
        if target_id == victim.theme_id or not any(
            t.theme_id == target_id for t in themes if t is not victim
        ):
            # Fall back: largest remaining primary, else other.
            others_left = [t for t in themes if t is not victim]
            primary_left = [t for t in others_left if t.theme_id in _PRIMARY_THEME_IDS]
            if primary_left:
                target_id = max(primary_left, key=lambda t: (t.count, t.theme_id)).theme_id
            else:
                target_id = OTHER_THEME_ID

        target = next((t for t in themes if t.theme_id == target_id and t is not victim), None)
        if target is None:
            # Rename victim into other and collapse duplicates.
            victim.theme_id = OTHER_THEME_ID
            victim.label = label_for(OTHER_THEME_ID)
            others = [t for t in themes if t.theme_id == OTHER_THEME_ID]
            if len(others) > 1:
                primary = others[0]
                for extra in others[1:]:
                    primary.review_ids.extend(extra.review_ids)
                    themes.remove(extra)
                _recompute_theme_stats(primary, theme_set)
            continue

        # Coverage fold of ``other`` into a primary must not inflate that
        # primary's severity (praise-heavy leftovers would otherwise dominate).
        preserve_severity = (
            victim.theme_id == OTHER_THEME_ID
            and target.theme_id in _PRIMARY_THEME_IDS
        )
        pre_avg = float(target.avg_rating or 0.0)
        pre_sev = float(target.severity_score or 0.0)
        pre_count = int(target.count or 0)

        target.review_ids.extend(victim.review_ids)
        seen: set[str] = set()
        deduped: list[str] = []
        for rid in target.review_ids:
            if rid in seen:
                continue
            seen.add(rid)
            deduped.append(rid)
        target.review_ids = deduped
        target.count = len(deduped)
        themes.remove(victim)
        if preserve_severity:
            target.avg_rating = round(pre_avg, 4)
            target.severity_score = round(pre_sev, 4)
            target.label = label_for(target.theme_id)
            # count reflects full coverage (incl. folded other); severity stays primary-native
            _ = pre_count  # kept for clarity / future audit fields
        else:
            _merge_stats_approx(target, victim)

    # Final collapse of duplicate theme_ids if any
    themes = _collapse_duplicate_ids(themes)
    themes.sort(
        key=lambda t: (
            -(t.severity_score or 0.0),
            -(t.count or 0),
            t.theme_id,
        )
    )
    if len(themes) > max_themes:
        # Last resort: keep highest-severity themes; fold the rest into other.
        themes = _force_cap_by_severity(themes, max_themes=max_themes)
    return ThemeSet(week_id=theme_set.week_id, themes=themes)


def _merge_stats_approx(target: Theme, victim: Theme) -> None:
    total = (target.count or 0) + (victim.count or 0)
    if total <= 0:
        target.count = 0
        target.avg_rating = 0.0
        target.severity_score = 0.0
        return
    # target.count already updated to len(deduped); use pre-merge for weighting
    # Re-read: caller set target.count = len(deduped) already.
    t_count = max((target.count or 0) - (victim.count or 0), 0)
    v_count = victim.count or 0
    if t_count + v_count == 0:
        return
    t_avg = float(target.avg_rating or 0.0)
    v_avg = float(victim.avg_rating or 0.0)
    # If dedupe reduced count, weight by pre-merge counts then clamp.
    merged_avg = (t_avg * t_count + v_avg * v_count) / max(t_count + v_count, 1)
    target.avg_rating = round(merged_avg, 4)
    target.severity_score = round(
        severity_score(target.count or 0, merged_avg), 4
    )
    target.label = label_for(target.theme_id)


def _recompute_theme_stats(theme: Theme, _theme_set: ThemeSet) -> None:
    theme.count = len(theme.review_ids)
    # Without ratings map, keep existing avg if present.
    avg = float(theme.avg_rating or 0.0)
    theme.severity_score = round(severity_score(theme.count, avg), 4)
    theme.label = label_for(theme.theme_id)


def _collapse_duplicate_ids(themes: list[Theme]) -> list[Theme]:
    by_id: dict[str, Theme] = {}
    for theme in themes:
        existing = by_id.get(theme.theme_id)
        if existing is None:
            by_id[theme.theme_id] = theme
            continue
        existing.review_ids.extend(theme.review_ids)
        seen: set[str] = set()
        deduped: list[str] = []
        for rid in existing.review_ids:
            if rid in seen:
                continue
            seen.add(rid)
            deduped.append(rid)
        existing.review_ids = deduped
        existing.count = len(deduped)
        _merge_stats_approx(
            existing,
            Theme(
                theme_id=theme.theme_id,
                label=theme.label,
                review_ids=[],
                count=theme.count,
                avg_rating=theme.avg_rating,
                severity_score=theme.severity_score,
            ),
        )
    return list(by_id.values())


def recompute_from_reviews(
    theme_set: ThemeSet,
    reviews: list[Review],
    *,
    assignments: list[Assignment] | None = None,
) -> ThemeSet:
    """Exact avg/severity after merges using the review map.

    When ``assignments`` is provided, severity/avg use only reviews whose
    *original* lexicon assignment matches ``theme_id``. That way folding
    ``other`` into a primary for coverage does not inflate severity.
    ``count`` remains len(review_ids) (full coverage membership).
    """
    by_id = {r.review_id: r for r in reviews}
    native_theme = (
        {a.review_id: a.theme_id for a in assignments} if assignments else None
    )
    out: list[Theme] = []
    for theme in theme_set.themes:
        ids = [rid for rid in theme.review_ids if rid in by_id]
        if native_theme is not None:
            stat_ids = [
                rid for rid in ids if native_theme.get(rid) == theme.theme_id
            ]
            # Orphan/other folds into a primary: if no native rows left on this
            # id (shouldn't happen for locked taxonomy), fall back to all ids.
            if not stat_ids and theme.theme_id == OTHER_THEME_ID:
                stat_ids = ids
            elif not stat_ids:
                stat_ids = ids
        else:
            stat_ids = ids
        native_ratings = [by_id[rid].rating for rid in stat_ids]
        all_ratings = [by_id[rid].rating for rid in ids]
        native_count = len(stat_ids)
        native_avg = _avg(native_ratings) if native_ratings else 0.0
        # Display avg matches full membership; severity stays native so folded
        # ``other`` praise cannot dominate pulse ranking.
        display_avg = _avg(all_ratings) if all_ratings else native_avg
        out.append(
            Theme(
                theme_id=theme.theme_id,
                label=label_for(theme.theme_id),
                review_ids=ids,
                count=len(ids),
                avg_rating=round(display_avg, 4),
                severity_score=round(
                    severity_score(native_count, native_avg), 4
                ),
            )
        )
    out.sort(
        key=lambda t: (
            -(t.severity_score or 0.0),
            -(t.count or 0),
            t.theme_id,
        )
    )
    return ThemeSet(week_id=theme_set.week_id, themes=out)


def rank_top_themes(
    theme_set: ThemeSet,
    *,
    top_n: int = 3,
    require_n: int | None = None,
) -> list[Theme]:
    """Sort by severity descending; take top_n. Fail if fewer than require_n.

    Prefer primary taxonomy themes over ``other`` so a large uncategorized
    praise/complaint bucket does not crowd out product-specific pulse themes.
    """
    need = require_n if require_n is not None else top_n
    ranked = sorted(
        theme_set.themes,
        key=lambda t: (
            -(t.severity_score or 0.0),
            -(t.count or 0),
            t.theme_id,
        ),
    )
    distinct = [t for t in ranked if t.count and t.count > 0]
    primary = [t for t in distinct if t.theme_id != OTHER_THEME_ID]
    # Use primary themes when we have enough; only then fall back to other.
    pool = primary if len(primary) >= need else distinct
    if len(pool) < need:
        raise ThemeBuildError(
            "too_few_themes",
            (
                f"Need at least {need} distinct themes for the pulse; "
                f"got {len(pool)}."
            ),
            details={
                "theme_count": len(pool),
                "required": need,
                "theme_ids": [t.theme_id for t in pool],
            },
        )
    return pool[:top_n]


def build_theme_set(
    reviews: list[Review],
    *,
    week_id: str,
    max_themes: int = 5,
    top_n_for_pulse: int = 3,
    tie_break_priority: list[str] | tuple[str, ...] | None = None,
    require_top_n: bool = True,
) -> tuple[ThemeBuildResult, list[Theme]]:
    """Full theme stage: assign → aggregate → cap → optional top-N gate."""
    priority = tie_break_priority or DEFAULT_TIE_BREAK_PRIORITY
    assignments = assign_reviews(reviews, tie_break_priority=priority)
    raw = aggregate_themes(reviews, assignments, week_id=week_id)
    capped = enforce_theme_cap(raw, max_themes=max_themes)
    exact = recompute_from_reviews(capped, reviews, assignments=assignments)

    # Ensure every review still mapped after cap.
    mapped = {rid for t in exact.themes for rid in t.review_ids}
    missing = [r.review_id for r in reviews if r.review_id not in mapped]
    if missing:
        other = next(
            (t for t in exact.themes if t.theme_id == OTHER_THEME_ID), None
        )
        if other is None:
            # Prefer attaching leftovers to investing_ux when other was folded away.
            sink = next(
                (t for t in exact.themes if t.theme_id == "investing_ux"), None
            )
            if sink is None:
                exact.themes.append(
                    Theme(
                        theme_id=OTHER_THEME_ID,
                        label=label_for(OTHER_THEME_ID),
                        review_ids=[],
                        count=0,
                        avg_rating=0.0,
                        severity_score=0.0,
                    )
                )
                other = exact.themes[-1]
            else:
                other = sink
        other.review_ids.extend(missing)
        exact = recompute_from_reviews(exact, reviews, assignments=assignments)
        exact = enforce_theme_cap(exact, max_themes=max_themes)
        exact = recompute_from_reviews(exact, reviews, assignments=assignments)

    result = ThemeBuildResult(
        theme_set=exact,
        assignments=assignments,
        review_by_id={r.review_id: r for r in reviews},
    )
    top: list[Theme] = []
    if require_top_n:
        top = rank_top_themes(exact, top_n=top_n_for_pulse)
    return result, top


def _force_cap_by_severity(themes: list[Theme], *, max_themes: int) -> list[Theme]:
    ranked = sorted(
        themes,
        key=lambda t: (
            -(t.severity_score or 0.0),
            -(t.count or 0),
            t.theme_id,
        ),
    )
    keep = ranked[: max_themes - 1] if max_themes > 1 else []
    overflow = ranked[max_themes - 1 :] if max_themes > 1 else ranked
    # Always reserve a slot for merged leftovers as other (or keep top if already other).
    other_ids: list[str] = []
    other_count_pre = 0
    other_rating_mass = 0.0
    kept_other = next((t for t in keep if t.theme_id == OTHER_THEME_ID), None)
    for theme in overflow:
        if theme.theme_id == OTHER_THEME_ID and kept_other is not None:
            kept_other.review_ids.extend(theme.review_ids)
            continue
        other_ids.extend(theme.review_ids)
        other_count_pre += theme.count or 0
        other_rating_mass += float(theme.avg_rating or 0.0) * (theme.count or 0)

    if kept_other is not None:
        seen: set[str] = set()
        deduped: list[str] = []
        for rid in kept_other.review_ids:
            if rid in seen:
                continue
            seen.add(rid)
            deduped.append(rid)
        kept_other.review_ids = deduped
        kept_other.count = len(deduped)
        return keep

    if not other_ids and max_themes >= 1:
        return ranked[:max_themes]

    avg = (other_rating_mass / other_count_pre) if other_count_pre else 0.0
    seen_o: set[str] = set()
    deduped_o: list[str] = []
    for rid in other_ids:
        if rid in seen_o:
            continue
        seen_o.add(rid)
        deduped_o.append(rid)
    other_theme = Theme(
        theme_id=OTHER_THEME_ID,
        label=label_for(OTHER_THEME_ID),
        review_ids=deduped_o,
        count=len(deduped_o),
        avg_rating=round(avg, 4),
        severity_score=round(severity_score(len(deduped_o), avg), 4),
    )
    # Drop other from keep if present, then append merged other.
    keep = [t for t in keep if t.theme_id != OTHER_THEME_ID]
    keep.append(other_theme)
    return keep[:max_themes]


def write_themes_json(theme_set: ThemeSet, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(theme_set.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return out
