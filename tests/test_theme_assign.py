"""P3a theme lexicon assign + hard cap (eval P3-M1…M5, EC-P3-01…06)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.models import Review, Theme, ThemeSet
from src.theme.assign import assign_review, choose_theme_id
from src.theme.build import (
    ThemeBuildError,
    build_theme_set,
    enforce_theme_cap,
    rank_top_themes,
    severity_score,
)
from src.theme.lexicon import score_text
from src.theme.taxonomy import DEFAULT_TIE_BREAK_PRIORITY, TAXONOMY_VERSION

PKG = "com.nextbillion.groww"
FIXED_AT = "2026-12-01T10:00:00Z"
FIXTURE = Path("tests/fixtures/scrubbed_theme_sample.json")


def _review(text: str, *, rid: str = "r1", rating: int = 1) -> Review:
    return Review(
        review_id=rid,
        package_id=PKG,
        rating=rating,
        title="",
        text=text,
        submitted_at=FIXED_AT,
        locale="en_IN",
        source="play_public_export",
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Customer care never responds to my ticket or complaint", "support_resolution"),
        ("App crash and freeze after update, sell button not working", "trading_reliability"),
        ("Brokerage and DP charge are too high and expensive", "charges_fees"),
        ("F&O margin and square-off confusion on intraday options", "fo_margins"),
        ("SIP mutual fund portfolio and KYC demat withdrawal delayed", "investing_ux"),
        ("Hello this review mentions nothing relevant at all today", "other"),
    ],
)
def test_lexicon_known_sentences(text: str, expected: str) -> None:
    asg = assign_review(_review(text))
    assert asg.theme_id == expected


def test_tie_break_priority() -> None:
    """On equal scores, support_resolution wins over trading_reliability."""
    # Force equal fake scores via choose_theme_id directly.
    tied = {"support_resolution": 2, "trading_reliability": 2}
    assert (
        choose_theme_id(tied, tie_break_priority=DEFAULT_TIE_BREAK_PRIORITY)
        == "support_resolution"
    )
    # trading vs charges
    tied2 = {"trading_reliability": 3, "charges_fees": 3}
    assert choose_theme_id(tied2) == "trading_reliability"


def test_ec_p3_01_merge_eight_to_five() -> None:
    """EC-P3-01 / P3-M5: 8 theme labels → hard merge ≤5."""
    themes = [
        Theme(
            theme_id=tid,
            label=tid,
            review_ids=[f"{tid}-{i}"],
            count=1 + (i % 3),
            avg_rating=2.0,
            severity_score=severity_score(1 + (i % 3), 2.0),
        )
        for i, tid in enumerate(
            [
                "support_resolution",
                "trading_reliability",
                "charges_fees",
                "fo_margins",
                "investing_ux",
                "kyc_onboarding",
                "payouts_withdrawals",
                "orphan_custom",
            ]
        )
    ]
    ts = ThemeSet(week_id="2026-W51", themes=themes)
    capped = enforce_theme_cap(ts, max_themes=5)
    assert len(capped.themes) <= 5
    # Coverage: all review ids still present
    before = {rid for t in themes for rid in t.review_ids}
    after = {rid for t in capped.themes for rid in t.review_ids}
    assert before == after


def test_ec_p3_02_zero_themes() -> None:
    """EC-P3-02: empty ThemeSet → too_few_themes."""
    ts = ThemeSet(week_id="2026-W51", themes=[])
    with pytest.raises(ThemeBuildError) as exc:
        rank_top_themes(ts, top_n=3)
    assert exc.value.code == "too_few_themes"


def test_ec_p3_03_two_themes_no_pad() -> None:
    """EC-P3-03: only 2 themes → abort; do not pad."""
    ts = ThemeSet(
        week_id="2026-W51",
        themes=[
            Theme(theme_id="support_resolution", label="S", review_ids=["a"], count=1, avg_rating=1.0, severity_score=4.0),
            Theme(theme_id="trading_reliability", label="T", review_ids=["b"], count=1, avg_rating=1.0, severity_score=4.0),
        ],
    )
    with pytest.raises(ThemeBuildError) as exc:
        rank_top_themes(ts, top_n=3)
    assert exc.value.code == "too_few_themes"


def test_ec_p3_04_unmapped_goes_to_other() -> None:
    """EC-P3-04: every review_id mapped (including other)."""
    reviews = [
        _review("customer care is terrible and no response ever", rid="a"),
        _review("totally unrelated fluff with no taxonomy tokens here", rid="b"),
        _review("brokerage fees are costly this week for me", rid="c"),
        _review("app crash freeze lag glitch hang not working now", rid="d"),
    ]
    result, top = build_theme_set(reviews, week_id="2026-W51", require_top_n=True)
    mapped = {rid for t in result.theme_set.themes for rid in t.review_ids}
    assert mapped == {"a", "b", "c", "d"}
    assert len(result.theme_set.themes) <= 5
    assert len(top) == 3


def test_ec_p3_05_unknown_id_ignored() -> None:
    """EC-P3-05: hallucinated review_id in assignment list ignored at aggregate."""
    from src.theme.assign import Assignment
    from src.theme.build import aggregate_themes

    reviews = [
        _review("customer care ticket complaint unresolved today", rid="real1"),
        _review("brokerage fee charge expensive costly today now", rid="real2"),
        _review("app crash freeze glitch hang lag not working", rid="real3"),
    ]
    assignments = [
        Assignment("real1", "support_resolution", {}),
        Assignment("real2", "charges_fees", {}),
        Assignment("real3", "trading_reliability", {}),
        Assignment("hallucinated-id", "support_resolution", {}),
    ]
    ts = aggregate_themes(reviews, assignments, week_id="2026-W51")
    all_ids = {rid for t in ts.themes for rid in t.review_ids}
    assert "hallucinated-id" not in all_ids
    assert {"real1", "real2", "real3"} <= all_ids


def test_ec_p3_06_single_theme_fails() -> None:
    """EC-P3-06: all reviews one theme → too_few_themes."""
    reviews = [
        _review(f"app crash freeze glitch hang lag not working case {i}", rid=f"c{i}")
        for i in range(10)
    ]
    with pytest.raises(ThemeBuildError) as exc:
        build_theme_set(reviews, week_id="2026-W51", require_top_n=True)
    assert exc.value.code == "too_few_themes"


def test_fixture_builds_valid_themeset() -> None:
    """Offline fixture (≥3 taxonomy ids incl. fees/F&O) → ThemeSet ≤5."""
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    reviews = [Review.model_validate(r) for r in rows]
    result, top = build_theme_set(reviews, week_id="2026-W51")
    assert len(result.theme_set.themes) <= 5
    assert len(top) == 3
    ids = {t.theme_id for t in result.theme_set.themes}
    assert ids & {"charges_fees", "fo_margins"}
    assert TAXONOMY_VERSION == "groww-v1"


def test_score_text_phrase_beats_overlap() -> None:
    scores = score_text("customer care ignored my complaint")
    assert scores.get("support_resolution", 0) > 0


def test_optional_w51_offline() -> None:
    """Optional: full cleaned dump offline — ≤5 themes, ≥3 distinct, full coverage."""
    path = Path("data/cleaned/2026-W51.json")
    if not path.is_file():
        pytest.skip("W51 cleaned dump not present")
    rows = json.loads(path.read_text(encoding="utf-8"))
    reviews = [Review.model_validate(r) for r in rows]
    result, top = build_theme_set(reviews, week_id="2026-W51")
    assert len(result.theme_set.themes) <= 5
    assert len(top) >= 3
    mapped = {rid for t in result.theme_set.themes for rid in t.review_ids}
    assert mapped == {r.review_id for r in reviews}
