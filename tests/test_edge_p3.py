"""P3 edgecase mock battery (merge 8→5, 0 themes, invented quote, 251 words, …)."""

from __future__ import annotations

import pytest

from src.models import Action, Pulse, Quote, Review, Theme, ThemeSet
from src.normalize import write_errors_json
from src.pulse.compose import compose_pulse
from src.pulse.validate import (
    PulseValidationError,
    assert_pulse_valid,
    pulse_body_word_count,
    validate_pulse,
)
from src.theme.build import ThemeBuildError, enforce_theme_cap, rank_top_themes, severity_score

PKG = "com.nextbillion.groww"
FIXED_AT = "2026-12-01T10:00:00Z"


def _review(rid: str, text: str, rating: int = 1) -> Review:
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


def test_edge_merge_8_to_5() -> None:
    """EC-P3-01 mock battery: 8 → ≤5."""
    themes = [
        Theme(
            theme_id=f"theme_{i}",
            label=f"Theme {i}",
            review_ids=[f"r{i}"],
            count=i + 1,
            avg_rating=2.0,
            severity_score=severity_score(i + 1, 2.0),
        )
        for i in range(8)
    ]
    capped = enforce_theme_cap(ThemeSet(week_id="2026-W51", themes=themes), max_themes=5)
    assert len(capped.themes) <= 5


def test_edge_zero_themes_abort() -> None:
    """EC-P3-02."""
    with pytest.raises(ThemeBuildError) as exc:
        rank_top_themes(ThemeSet(week_id="2026-W51", themes=[]))
    assert exc.value.code == "too_few_themes"


def test_edge_invented_quote_fail_closed(tmp_path) -> None:
    """EC-P3-11: invented quote → errors.json path usable; non-zero semantics."""
    reviews = {
        "r1": _review("r1", "customer care is zero and never helps me"),
        "r2": _review("r2", "app crash on order pad after every update"),
        "r3": _review("r3", "brokerage too high compared to others now"),
    }
    pulse = Pulse(
        week_id="2026-W51",
        title="Groww Weekly Review Pulse — 2026-W51",
        top_themes=[{"label": "A", "summary": "s", "count": 1, "avg_rating": 1.0}] * 3,
        quotes=[
            Quote(text="completely fabricated user quote here", theme_id="support_resolution", rating=1, review_id="r1"),
            Quote(text="app crash on order pad after every update", theme_id="trading_reliability", rating=1, review_id="r2"),
            Quote(text="brokerage too high compared to others now", theme_id="charges_fees", rating=2, review_id="r3"),
        ],
        actions=[
            Action(title="A1", rationale="r", owner_hint="Support"),
            Action(title="A2", rationale="r", owner_hint="Product"),
            Action(title="A3", rationale="r", owner_hint="Growth"),
        ],
    )
    md = (
        "# Groww Weekly Review Pulse — 2026-W51\n"
        "Window: 2026-10-13 → 2026-12-15 · 3 reviews · avg rating 1.0\n\n"
        "## Top themes\n1. **A** — s\n\n"
        "## What users said\n"
        '> "completely fabricated user quote here"\n'
        '> "app crash on order pad after every update"\n'
        '> "brokerage too high compared to others now"\n\n'
        "## Three actions\n"
        "1. A1 — r (Support)\n2. A2 — r (Product)\n3. A3 — r (Growth)\n"
    )
    with pytest.raises(PulseValidationError) as exc:
        assert_pulse_valid(pulse, md, reviews_by_id=reviews)
    err_path = write_errors_json(
        "2026-W51",
        exc.value.code,
        str(exc.value),
        runs_dir=tmp_path,
        details=exc.value.details,
    )
    assert err_path.is_file()
    assert "verbatim" in exc.value.code or "verbatim" in str(exc.value.details)


def test_edge_251_words() -> None:
    """EC-P3-20."""
    # "## Top themes" → 3 tokens; + 248 filler = 251.
    body_words = ["word"] * 248
    md = (
        "# Title ignored words here\n"
        "Window: ignored line with many words that should not count at all\n\n"
        "## Top themes\n" + " ".join(body_words) + "\n"
    )
    assert pulse_body_word_count(md) == 251


def test_edge_two_actions_shape() -> None:
    """EC-P3-16."""
    pulse = Pulse(
        week_id="2026-W51",
        title="t",
        top_themes=[{}, {}, {}],
        quotes=[
            Quote(text="a", theme_id="t", rating=1, review_id="r1"),
            Quote(text="b", theme_id="t", rating=1, review_id="r2"),
            Quote(text="c", theme_id="t", rating=1, review_id="r3"),
        ],
        actions=[
            Action(title="A1", rationale="r", owner_hint="Product"),
            Action(title="A2", rationale="r", owner_hint="Support"),
        ],
    )
    result = validate_pulse(
        pulse,
        "# t\nWindow: x\n\n## Top themes\nok\n",
        reviews_by_id={
            "r1": _review("r1", "a"),
            "r2": _review("r2", "b"),
            "r3": _review("r3", "c"),
        },
    )
    assert not result.ok
    assert "pulse_shape" in result.codes


def test_edge_bad_owner() -> None:
    """EC-P3-18."""
    pulse = Pulse(
        week_id="2026-W51",
        title="t",
        top_themes=[{}, {}, {}],
        quotes=[
            Quote(text="alpha text here", theme_id="t", rating=1, review_id="r1"),
            Quote(text="beta text here", theme_id="t", rating=1, review_id="r2"),
            Quote(text="gamma text here", theme_id="t", rating=1, review_id="r3"),
        ],
        actions=[
            Action(title="A1", rationale="r", owner_hint="Legal"),
            Action(title="A2", rationale="r", owner_hint="Product"),
            Action(title="A3", rationale="r", owner_hint="Growth"),
        ],
    )
    md = (
        "# t\nWindow: x\n\n## Top themes\nok\n\n## What users said\n"
        '> "alpha text here"\n> "beta text here"\n> "gamma text here"\n\n'
        "## Three actions\n1. A1 — r (Legal)\n"
    )
    result = validate_pulse(
        pulse,
        md,
        reviews_by_id={
            "r1": _review("r1", "alpha text here"),
            "r2": _review("r2", "beta text here"),
            "r3": _review("r3", "gamma text here"),
        },
    )
    assert "owners" in result.codes


def test_edge_pii_in_pulse() -> None:
    """PII in pulse.md → privacy fail (mock battery)."""
    pulse = Pulse(
        week_id="2026-W51",
        title="t",
        top_themes=[{}, {}, {}],
        quotes=[
            Quote(text="call me please about this issue today", theme_id="t", rating=1, review_id="r1"),
            Quote(text="app crash freeze hang lag bug now", theme_id="t", rating=1, review_id="r2"),
            Quote(text="brokerage fee charge costly high now", theme_id="t", rating=1, review_id="r3"),
        ],
        actions=[
            Action(title="A1", rationale="r", owner_hint="Support"),
            Action(title="A2", rationale="r", owner_hint="Product"),
            Action(title="A3", rationale="r", owner_hint="Growth"),
        ],
    )
    md = (
        "# t\nWindow: x\n\n## Top themes\nok\n\n## What users said\n"
        '> "email support at bad@leak.com about unresolved ticket"\n'
    )
    result = validate_pulse(
        pulse,
        md,
        reviews_by_id={
            "r1": _review("r1", "call me please about this issue today"),
            "r2": _review("r2", "app crash freeze hang lag bug now"),
            "r3": _review("r3", "brokerage fee charge costly high now"),
        },
    )
    assert "privacy" in result.codes


def test_compose_length_tighten_then_ok() -> None:
    """If first draft is long, one tighten pass may still pass."""
    # Build a corpus with enough theme diversity; compose should stay under 250.
    reviews = []
    templates = [
        ("customer care ticket complaint no response unresolved issue {}", "s{}"),
        ("app crash freeze glitch hang lag order not working {}", "t{}"),
        ("brokerage fee charges expensive costly dp charge {}", "c{}"),
        ("f&o options margin square-off intraday leverage {}", "f{}"),
        ("sip mutual fund portfolio kyc demat withdrawal {}", "i{}"),
    ]
    for i in range(6):
        for tmpl, rid_tmpl in templates:
            reviews.append(_review(rid_tmpl.format(i), tmpl.format(i), rating=1))
    from src.theme.build import build_theme_set

    build, _ = build_theme_set(reviews, week_id="2026-W51")
    result = compose_pulse(build.theme_set, reviews, week_id="2026-W51", max_words=250)
    assert result.validation.ok
    assert result.pulse.word_count <= 250
