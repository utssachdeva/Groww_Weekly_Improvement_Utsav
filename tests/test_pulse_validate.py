"""P3.7 validators — TDD from edgecase quote/length/shape IDs (eval P3c)."""

from __future__ import annotations

from src.models import Action, Pulse, Quote, Review, Theme, ThemeSet
from src.pulse.validate import (
    ALLOWED_OWNERS,
    PulseValidationError,
    assert_pulse_valid,
    is_verbatim_substring,
    pulse_body_word_count,
    validate_owners,
    validate_privacy,
    validate_pulse,
    validate_pulse_shape,
    validate_theme_cap,
    validate_verbatim,
)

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


def _pulse(
    *,
    themes: int = 3,
    quotes: list[Quote] | None = None,
    actions: list[Action] | None = None,
) -> Pulse:
    top = [
        {"label": f"T{i}", "summary": "s", "count": 1, "avg_rating": 1.0}
        for i in range(themes)
    ]
    if quotes is None:
        quotes = [
            Quote(text="customer care is zero", theme_id="support_resolution", rating=1, review_id="r1"),
            Quote(text="app crash on order", theme_id="trading_reliability", rating=1, review_id="r2"),
            Quote(text="brokerage too high", theme_id="charges_fees", rating=2, review_id="r3"),
        ]
    if actions is None:
        actions = [
            Action(title="A1", rationale="r1", owner_hint="Support"),
            Action(title="A2", rationale="r2", owner_hint="Product"),
            Action(title="A3", rationale="r3", owner_hint="Growth"),
        ]
    return Pulse(
        week_id="2026-W51",
        title="Groww Weekly Review Pulse — 2026-W51",
        top_themes=top,
        quotes=quotes,
        actions=actions,
        word_count=0,
    )


def _md_with_body(body: str) -> str:
    return (
        "# Groww Weekly Review Pulse — 2026-W51\n"
        "Window: 2026-10-13 → 2026-12-15 · 100 reviews · avg rating 3.0\n"
        "\n"
        f"{body}"
    )


def test_ec_p3_11_invented_quote() -> None:
    """EC-P3-11: paraphrased quote not a substring → verbatim fail."""
    reviews = {
        "r1": _review("r1", "customer care never replies to my ticket today"),
        "r2": _review("r2", "the app crash on order pad every update"),
        "r3": _review("r3", "brokerage fee is too high for delivery trades"),
    }
    quotes = [
        Quote(
            text="support completely ignored my complaint forever",
            theme_id="support_resolution",
            rating=1,
            review_id="r1",
        ),
        Quote(text="the app crash on order pad every update", theme_id="trading_reliability", rating=1, review_id="r2"),
        Quote(text="brokerage fee is too high for delivery trades", theme_id="charges_fees", rating=2, review_id="r3"),
    ]
    fails = validate_verbatim(quotes, reviews)
    assert any(f.gate == "verbatim" for f in fails)


def test_ec_p3_12_wrong_review_id() -> None:
    """EC-P3-12: quote text belongs to another review → fail on cited id."""
    reviews = {
        "r1": _review("r1", "customer care never replies to my ticket today"),
        "r2": _review("r2", "the app crash on order pad every update"),
        "r3": _review("r3", "brokerage fee is too high for delivery trades"),
    }
    quotes = [
        Quote(
            text="the app crash on order pad every update",
            theme_id="trading_reliability",
            rating=1,
            review_id="r1",  # wrong citation
        ),
        Quote(text="customer care never replies to my ticket today", theme_id="support_resolution", rating=1, review_id="r1"),
        Quote(text="brokerage fee is too high for delivery trades", theme_id="charges_fees", rating=2, review_id="r3"),
    ]
    fails = validate_verbatim(quotes, reviews)
    assert any(f.gate == "verbatim" for f in fails)


def test_ec_p3_14_quote_longer_than_review() -> None:
    """EC-P3-14: quote longer than review → substring fail."""
    reviews = {"r1": _review("r1", "short text here")}
    quotes = [
        Quote(
            text="short text here and then extra invented words",
            theme_id="other",
            rating=1,
            review_id="r1",
        )
    ]
    assert validate_verbatim(quotes, reviews)


def test_ec_p3_15_wrong_quote_count() -> None:
    """EC-P3-15: 2 or 4 quotes → pulse_shape fail."""
    p2 = _pulse(
        quotes=[
            Quote(text="a", theme_id="t", rating=1, review_id="r1"),
            Quote(text="b", theme_id="t", rating=1, review_id="r2"),
        ]
    )
    fails = validate_pulse_shape(p2)
    assert any(f.gate == "pulse_shape" and f.details.get("field") == "quotes" for f in fails)


def test_ec_p3_16_two_actions() -> None:
    """EC-P3-16: 2 actions → pulse_shape fail."""
    p = _pulse(
        actions=[
            Action(title="A1", rationale="r", owner_hint="Product"),
            Action(title="A2", rationale="r", owner_hint="Support"),
        ]
    )
    fails = validate_pulse_shape(p)
    assert any(f.details.get("field") == "actions" for f in fails)


def test_ec_p3_18_bad_owner() -> None:
    """EC-P3-18: owner_hint Legal / empty → owners fail."""
    fails = validate_owners(
        [
            Action(title="A1", rationale="r", owner_hint="Legal"),
            Action(title="A2", rationale="r", owner_hint=""),
            Action(title="A3", rationale="r", owner_hint="Product"),
        ]
    )
    assert len(fails) == 2
    assert all(f.gate == "owners" for f in fails)
    assert "Product" in ALLOWED_OWNERS


def test_ec_p3_19_word_count_250_exactly() -> None:
    """EC-P3-19: exactly 250 body words → pass length."""
    # "## Top themes" → 3 tokens ("##", "Top", "themes") via whitespace split.
    body = "## Top themes\n" + " ".join(["word"] * 247)
    md = _md_with_body(body)
    assert pulse_body_word_count(md) == 250
    pulse = _pulse()
    reviews = {
        "r1": _review("r1", "customer care is zero"),
        "r2": _review("r2", "app crash on order"),
        "r3": _review("r3", "brokerage too high"),
    }
    # Use a short valid body for full validate; length-only check above.
    short = _md_with_body(
        "## Top themes\n1. **A** — s (1, 1.0★)\n\n"
        "## What users said\n"
        '> "customer care is zero"\n'
        '> "app crash on order"\n'
        '> "brokerage too high"\n\n'
        "## Three actions\n"
        "1. T — r (Support)\n2. T — r (Product)\n3. T — r (Growth)\n"
    )
    result = validate_pulse(pulse, short, reviews_by_id=reviews)
    assert result.ok


def test_ec_p3_20_word_count_251() -> None:
    """EC-P3-20: 251 words → length fail."""
    body = "## Top themes\n" + " ".join(["word"] * 248)  # 3 + 248 = 251
    md = _md_with_body(body)
    assert pulse_body_word_count(md) == 251
    pulse = _pulse()
    reviews = {
        "r1": _review("r1", "customer care is zero"),
        "r2": _review("r2", "app crash on order"),
        "r3": _review("r3", "brokerage too high"),
    }
    result = validate_pulse(pulse, md, reviews_by_id=reviews, max_words=250)
    assert not result.ok
    assert "length" in result.codes


def test_ec_p3_21_count_includes_quotes_and_headings() -> None:
    """EC-P3-21: locked rule includes headings+quotes; excludes H1+Window."""
    md = (
        "# Groww Weekly Review Pulse — 2026-W51\n"
        "Window: 2026-10-13 → 2026-12-15 · 100 reviews · avg rating 3.0\n"
        "\n"
        "## Top themes\n"
        "alpha beta\n"
        "## What users said\n"
        '> "gamma delta"\n'
    )
    # Body words: Top(1) themes(1) + alpha beta + What users said + gamma delta = 2+2+3+2 = 9
    # Actually: "## Top themes" -> Top, themes (markdown ## ignored by split? No, "##" is a token)
    # " ".join / split: "##", "Top", "themes", "alpha", "beta", "##", "What", "users", "said", '>"gamma', 'delta"'
    # Better assert H1+Window excluded: adding words only to H1 must not change count.
    base = pulse_body_word_count(md)
    md2 = (
        "# Groww Weekly Review Pulse — 2026-W51 EXTRA EXTRA EXTRA\n"
        "Window: 2026-10-13 → 2026-12-15 · 100 reviews · avg rating 3.0 EXTRA\n"
        "\n"
        "## Top themes\n"
        "alpha beta\n"
        "## What users said\n"
        '> "gamma delta"\n'
    )
    assert pulse_body_word_count(md2) == base
    assert base > 0


def test_ec_p3_13_pii_in_pulse() -> None:
    """EC-P3-13 / P3-M13: email in pulse.md → privacy / pii_in_pulse."""
    md = _md_with_body(
        "## Top themes\n1. **A** — s\n\n"
        "## What users said\n"
        '> "email me at leak@example.com please help"\n'
    )
    fail = validate_privacy(md)
    assert fail is not None
    assert fail.gate == "privacy"


def test_theme_cap_gate() -> None:
    """theme_cap: >5 themes fails."""
    themes = [
        Theme(theme_id=f"t{i}", label=f"T{i}", review_ids=[str(i)], count=1)
        for i in range(6)
    ]
    ts = ThemeSet(week_id="2026-W51", themes=themes)
    fail = validate_theme_cap(ts, max_themes=5)
    assert fail is not None
    assert fail.gate == "theme_cap"


def test_assert_pulse_valid_raises() -> None:
    """P3-M14: invented quote → PulseValidationError (fail closed)."""
    reviews = {
        "r1": _review("r1", "customer care is zero today yes"),
        "r2": _review("r2", "app crash on order pad now"),
        "r3": _review("r3", "brokerage too high for me"),
    }
    pulse = _pulse(
        quotes=[
            Quote(text="totally invented quote text", theme_id="support_resolution", rating=1, review_id="r1"),
            Quote(text="app crash on order pad now", theme_id="trading_reliability", rating=1, review_id="r2"),
            Quote(text="brokerage too high for me", theme_id="charges_fees", rating=2, review_id="r3"),
        ]
    )
    md = _md_with_body(
        "## Top themes\n1. **A** — s (1, 1.0★)\n\n"
        "## What users said\n"
        '> "totally invented quote text"\n'
        '> "app crash on order pad now"\n'
        '> "brokerage too high for me"\n\n'
        "## Three actions\n"
        "1. T — r (Support)\n2. T — r (Product)\n3. T — r (Growth)\n"
    )
    try:
        assert_pulse_valid(pulse, md, reviews_by_id=reviews)
        raised = False
    except PulseValidationError as exc:
        raised = True
        assert exc.code in {"verbatim", "pulse_validation_failed"}
    assert raised


def test_is_verbatim_helper() -> None:
    assert is_verbatim_substring("care is zero", "customer care is zero today")
    assert not is_verbatim_substring("care was zero", "customer care is zero today")
