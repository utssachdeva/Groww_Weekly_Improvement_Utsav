"""P1.3 / P1.4 normalize + volume gate + text-quality tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ingest import ParseError, ingest_files, load_raw_file, map_rows
from src.normalize import (
    VolumeGateError,
    assert_no_identity_fields,
    coerce_rating,
    count_words,
    enforce_volume_gate,
    normalize_records,
    parse_submitted_at,
    stable_review_id,
    strip_emojis,
    write_cleaned_reviews,
    write_errors_json,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EDGE = FIXTURES / "edge"
SAMPLE = FIXTURES / "raw_reviews_sample.json"
PKG = "com.nextbillion.groww"
LOCALE = "en_IN"
FIXED_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
EN8 = "This English review clearly has eight words total."
EN9 = "This English review clearly has more than eight words."


def _norm(records, *, lookback=10, week_id=None, now=FIXED_NOW, **kwargs):
    return normalize_records(
        records,
        package_id=PKG,
        locale=LOCALE,
        lookback_weeks=lookback,
        now=now,
        week_id=week_id,
        **kwargs,
    )


def test_fixture_json_maps_to_reviews() -> None:
    """Fixture JSON maps to Review list with required fields."""
    raw = load_raw_file(SAMPLE)
    adapted = map_rows(raw)
    result = _norm(adapted)
    assert result.stats.kept >= 20
    for review in result.reviews:
        dumped = review.model_dump()
        for key in (
            "review_id",
            "package_id",
            "rating",
            "title",
            "text",
            "submitted_at",
            "locale",
            "source",
        ):
            assert key in dumped
        assert review.package_id == PKG
        assert review.locale == LOCALE
        assert 1 <= review.rating <= 5
        assert count_words(review.text) >= 8
        assert_no_identity_fields(dumped)


def test_empty_text_dropped() -> None:
    """EC-P1-07: empty / whitespace-only text dropped."""
    rows = [
        {
            "review_id": "e1",
            "text": "   ",
            "rating": 3,
            "submitted_at": "2026-12-01T00:00:00Z",
            "source": "play_public_export",
        },
        {
            "review_id": "e2",
            "text": EN8,
            "rating": 2,
            "submitted_at": "2026-12-01T00:00:00Z",
            "source": "play_public_export",
        },
    ]
    result = _norm(rows)
    assert [r.review_id for r in result.reviews] == ["e2"]
    assert result.stats.dropped_empty_text == 1


def test_invalid_ratings_skipped() -> None:
    """EC-P1-06: rating 0/6/4.7/five/null skipped; string 3 kept."""
    adapted = map_rows(load_raw_file(EDGE / "ratings_invalid.json"))
    result = _norm(adapted)
    ids = {r.review_id for r in result.reviews}
    assert ids == {"r-ok", "r-str3"}
    assert all(1 <= r.rating <= 5 for r in result.reviews)
    assert result.stats.dropped_bad_rating >= 4
    assert result.stats.dropped_empty_text >= 1


def test_coerce_rating_unit() -> None:
    assert coerce_rating(3) == 3
    assert coerce_rating("5") == 5
    assert coerce_rating(4.0) == 4
    assert coerce_rating(0) is None
    assert coerce_rating(6) is None
    assert coerce_rating(4.7) is None
    assert coerce_rating("five") is None
    assert coerce_rating(None) is None


def test_duplicate_ids_collapsed() -> None:
    """EC-P1-11 / EC-P1-12: duplicate ids collapsed; missing id → stable hash."""
    adapted = map_rows(load_raw_file(EDGE / "dupes.json"))
    result = _norm(adapted)
    ids = [r.review_id for r in result.reviews]
    assert ids.count("same-id") == 1
    assert result.stats.dropped_duplicate >= 1
    hashed = [i for i in ids if i.startswith("hash-")]
    assert len(hashed) == 2
    text_a = "No store id row A with enough English words for the filter."
    a = stable_review_id(text_a, "2026-12-02T00:00:00Z", 1)
    assert a in ids


def test_identity_columns_absent_in_cleaned() -> None:
    """EC-P1-13: userName / userImage / author absent in cleaned JSON."""
    adapted = map_rows(load_raw_file(EDGE / "pii_fields.json"))
    result = _norm(adapted)
    assert len(result.reviews) == 2
    for review in result.reviews:
        dumped = review.model_dump()
        assert_no_identity_fields(dumped)
        assert "userName" not in dumped
        assert "author" not in dumped
        assert "email" not in dumped


def test_window_nine_in_thirteen_out() -> None:
    """Lookback 10: 9 weeks ago in, 13 weeks ago out (plan P1 tests)."""
    adapted = map_rows(load_raw_file(EDGE / "dates_window.json"))
    result = _norm(adapted, lookback=10)
    ids = {r.review_id for r in result.reviews}
    assert "d-9w" in ids
    assert "d-13w" not in ids
    assert "d-old" not in ids
    assert "d-future" not in ids
    assert "d-bad" not in ids
    assert "d-iso" in ids
    assert "d-unix-ms" in ids
    assert "d-dmy" in ids
    assert "d-naive" in ids
    for review in result.reviews:
        assert review.submitted_at.endswith("Z")


def test_ec_p1_10_exactly_8_vs_12_plus() -> None:
    """EC-P1-10: exactly 8 weeks ago in for lookback 8; 12w+1d out for lookback 12."""
    in_8 = {
        "review_id": "w8",
        "text": "Edge of eight weeks window with enough English words kept.",
        "rating": 2,
        "submitted_at": "2026-10-20T12:00:00Z",
        "source": "play_public_export",
    }
    out_12 = {
        "review_id": "w12p",
        "text": "Older than twelve weeks plus a day with enough English words.",
        "rating": 2,
        "submitted_at": "2026-09-21T11:00:00Z",
        "source": "play_public_export",
    }
    r8 = _norm([in_8], lookback=8)
    assert [x.review_id for x in r8.reviews] == ["w8"]
    r12 = _norm([out_12], lookback=12)
    assert r12.reviews == []


def test_parse_dates_formats() -> None:
    """EC-P1-09: unix ms, DD/MM/YYYY, tz-less → UTC."""
    assert parse_submitted_at(1792497600000) == datetime(
        2026, 10, 20, 12, 0, 0, tzinfo=timezone.utc
    )
    assert parse_submitted_at("15/11/2026").date().isoformat() == "2026-11-15"
    naive = parse_submitted_at("2026-11-01 08:30:00")
    assert naive is not None
    assert naive.tzinfo is not None
    assert parse_submitted_at("not-a-date") is None


def test_volume_gate_below_min(tmp_path: Path) -> None:
    """EC-P1-14: below min → insufficient_volume + errors.json."""
    adapted = map_rows(load_raw_file(EDGE / "below_min.json"))
    result = _norm(adapted)
    assert len(result.reviews) == 3
    with pytest.raises(VolumeGateError) as exc:
        enforce_volume_gate(
            result.reviews,
            min_reviews_with_text=20,
            week_id="2026-W51",
            lookback_weeks=10,
        )
    assert exc.value.code == "insufficient_volume"
    path = write_errors_json(
        "2026-W51",
        exc.value.code,
        str(exc.value),
        runs_dir=tmp_path / "runs",
        details=exc.value.details,
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["code"] == "insufficient_volume"
    assert payload["details"]["count"] == 3


def test_volume_gate_exactly_at_minimum() -> None:
    """EC-P1-15: count == min passes."""
    reviews = _norm(
        [
            {
                "review_id": f"m-{i}",
                "text": f"Volume gate review number {i} has eight English words.",
                "rating": 2,
                "submitted_at": "2026-12-01T00:00:00Z",
                "source": "play_public_export",
            }
            for i in range(5)
        ]
    ).reviews
    assert len(reviews) == 5
    enforce_volume_gate(
        reviews,
        min_reviews_with_text=5,
        week_id="2026-W51",
        lookback_weeks=10,
    )


def test_wrong_package_filtered() -> None:
    """EC-P1-19: wrong package_id filtered; correct kept."""
    adapted = map_rows(load_raw_file(EDGE / "wrong_package.json"))
    result = _norm(adapted)
    assert [r.review_id for r in result.reviews] == ["wp-ok"]
    assert result.stats.dropped_wrong_package == 1


def test_alias_csv_normalize() -> None:
    """EC-P1-04: alias CSV maps through normalize to Review."""
    result_ingest = ingest_files(
        "alias_columns.csv", base_dir=EDGE, write_sidecars=False
    )
    result = _norm(result_ingest.records)
    assert len(result.reviews) == 2
    assert result.reviews[0].review_id == "alias-1"
    assert "KYC" in result.reviews[0].text


def test_empty_array_volume_or_empty() -> None:
    """EC-P1-01: empty [] → no fake reviews; volume gate fires."""
    adapted = map_rows(load_raw_file(EDGE / "empty.json"))
    result = _norm(adapted)
    assert result.reviews == []
    with pytest.raises(VolumeGateError) as exc:
        enforce_volume_gate(
            result.reviews,
            min_reviews_with_text=20,
            week_id="2026-W51",
            lookback_weeks=10,
        )
    assert exc.value.code == "insufficient_volume"


def test_bad_json_parse_error_leaves_file() -> None:
    """EC-P1-02: truncated JSON → named parse error; raw untouched."""
    bad = EDGE / "bad.json"
    original = bad.read_bytes()
    with pytest.raises(ParseError) as exc:
        load_raw_file(bad)
    assert exc.value.code == "parse_error"
    assert bad.read_bytes() == original


def test_write_cleaned_json(tmp_path: Path) -> None:
    adapted = map_rows(load_raw_file(SAMPLE))
    result = _norm(adapted)
    path = write_cleaned_reviews(result.reviews, tmp_path / "2026-W51.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    assert len(data) == len(result.reviews)
    for row in data:
        assert_no_identity_fields(row)


def test_emoji_stripped_and_emoji_only_dropped() -> None:
    """Emoji strip on kept reviews; emoji-only → dropped (supersedes EC-P1-08 keep)."""
    adapted = map_rows(load_raw_file(EDGE / "emoji_mixed.json"))
    result = _norm(adapted)
    ids = {r.review_id for r in result.reviews}
    assert "emoji-only" not in ids
    assert "emoji-mixed" in ids
    kept = next(r for r in result.reviews if r.review_id == "emoji-mixed")
    assert "😡" not in kept.text
    assert "KYC" in kept.text
    assert strip_emojis("⭐⭐⭐") == ""


def test_min_words_seven_dropped_eight_kept() -> None:
    """7 words dropped; 8 words kept after emoji strip."""
    adapted = map_rows(load_raw_file(EDGE / "short_text.json"))
    result = _norm(adapted)
    ids = {r.review_id for r in result.reviews}
    assert "short-7" not in ids
    assert "short-8" in ids
    assert result.stats.dropped_short == 1
    assert count_words("App is slow and often crashes today") == 7
    assert count_words("App is slow and often crashes during orders") == 8


def test_non_english_dropped_english_kept() -> None:
    """Hindi-only dropped; clear English kept."""
    adapted = map_rows(load_raw_file(EDGE / "non_english.json"))
    result = _norm(adapted)
    ids = {r.review_id for r in result.reviews}
    assert "hi-only" not in ids
    assert "en-ok" in ids
    assert result.stats.dropped_non_english >= 1
