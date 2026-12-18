"""P1 edge-case battery (edgecase.md EC-P1-*)."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ingest import ParseError, ingest_files, load_raw_file, map_rows
from src.normalize import (
    VolumeGateError,
    assert_no_identity_fields,
    enforce_volume_gate,
    normalize_records,
)
from tests.conftest import invoke

EDGE = Path(__file__).resolve().parent / "fixtures" / "edge"
SAMPLE = Path(__file__).resolve().parent / "fixtures" / "raw_reviews_sample.json"
PKG = "com.nextbillion.groww"
FIXED_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)


def _norm(path: Path):
    adapted = map_rows(load_raw_file(path))
    return normalize_records(
        adapted,
        package_id=PKG,
        locale="en_IN",
        lookback_weeks=10,
        now=FIXED_NOW,
    )


def test_ec_p1_01_empty_json() -> None:
    """EC-P1-01: empty file / [] → no fake reviews; volume fails."""
    result = _norm(EDGE / "empty.json")
    assert result.reviews == []
    with pytest.raises(VolumeGateError) as exc:
        enforce_volume_gate(
            result.reviews,
            min_reviews_with_text=20,
            week_id="2026-W51",
            lookback_weeks=10,
        )
    assert exc.value.code == "insufficient_volume"


def test_ec_p1_02_bad_json() -> None:
    """EC-P1-02: truncated JSON → parse_error; raw untouched."""
    bad = EDGE / "bad.json"
    before = bad.read_text(encoding="utf-8")
    with pytest.raises(ParseError) as exc:
        load_raw_file(bad)
    assert exc.value.code == "parse_error"
    assert bad.read_text(encoding="utf-8") == before


def test_ec_p1_03_hindi_loads_then_english_filter() -> None:
    """EC-P1-03: Hindi loads without mojibake; english_only drops it at normalize."""
    rows = load_raw_file(EDGE / "hindi_bom.json")
    assert "ऐप" in rows[0]["content"]
    result = _norm(EDGE / "hindi_bom.json")
    assert result.reviews == []
    assert result.stats.dropped_non_english >= 1


def test_ec_p1_04_alias_columns() -> None:
    """EC-P1-04: content/score/at/reviewId map to Review."""
    ingested = ingest_files("alias_columns.csv", base_dir=EDGE, write_sidecars=False)
    result = normalize_records(
        ingested.records,
        package_id=PKG,
        locale="en_IN",
        lookback_weeks=10,
        now=FIXED_NOW,
    )
    assert len(result.reviews) == 2
    assert result.reviews[0].review_id == "alias-1"
    assert result.reviews[0].rating == 1


def test_ec_p1_05_missing_text_skips_row() -> None:
    """EC-P1-05: missing text skips row, not whole-file abort."""
    rows = [
        {
            "review_id": "ok",
            "text": "Has enough English words so this review stays kept.",
            "rating": 2,
            "submitted_at": "2026-12-01T00:00:00Z",
            "source": "play_public_export",
        },
        {
            "review_id": "no-text",
            "rating": 2,
            "submitted_at": "2026-12-01T00:00:00Z",
            "source": "play_public_export",
        },
    ]
    result = normalize_records(
        rows,
        package_id=PKG,
        locale="en_IN",
        lookback_weeks=10,
        now=FIXED_NOW,
    )
    assert [r.review_id for r in result.reviews] == ["ok"]


def test_ec_p1_06_07_ratings_and_whitespace() -> None:
    """EC-P1-06 / EC-P1-07: invalid ratings and whitespace text dropped."""
    result = _norm(EDGE / "ratings_invalid.json")
    assert {r.review_id for r in result.reviews} == {"r-ok", "r-str3"}


def test_ec_p1_09_10_dates_window() -> None:
    """EC-P1-09 / EC-P1-10: date formats + window bounds."""
    result = _norm(EDGE / "dates_window.json")
    ids = {r.review_id for r in result.reviews}
    assert "d-9w" in ids and "d-13w" not in ids
    assert "d-future" not in ids and "d-bad" not in ids


def test_ec_p1_11_12_dupes_and_hash() -> None:
    """EC-P1-11 / EC-P1-12: dedupe + stable hash without store id."""
    result = _norm(EDGE / "dupes.json")
    ids = [r.review_id for r in result.reviews]
    assert ids.count("same-id") == 1
    assert sum(1 for i in ids if i.startswith("hash-")) == 2


def test_ec_p1_13_pii_fields_absent() -> None:
    """EC-P1-13: userName/userImage/author absent in cleaned."""
    result = _norm(EDGE / "pii_fields.json")
    for review in result.reviews:
        assert_no_identity_fields(review.model_dump())


def test_ec_p1_14_15_volume_gate() -> None:
    """EC-P1-14 / EC-P1-15: below min fails; exactly min passes."""
    below = _norm(EDGE / "below_min.json")
    with pytest.raises(VolumeGateError) as exc:
        enforce_volume_gate(
            below.reviews,
            min_reviews_with_text=20,
            week_id="2026-W51",
            lookback_weeks=10,
        )
    assert exc.value.code == "insufficient_volume"

    enforce_volume_gate(
        below.reviews,
        min_reviews_with_text=3,
        week_id="2026-W51",
        lookback_weeks=10,
    )


def test_ec_p1_19_wrong_package() -> None:
    """EC-P1-19: wrong package filtered."""
    result = _norm(EDGE / "wrong_package.json")
    assert [r.review_id for r in result.reviews] == ["wp-ok"]


def test_text_quality_short_emoji_language() -> None:
    """Min words, emoji strip, English-only (plan text-quality filters)."""
    short = _norm(EDGE / "short_text.json")
    assert {r.review_id for r in short.reviews} == {"short-8"}

    emoji = _norm(EDGE / "emoji_mixed.json")
    assert {r.review_id for r in emoji.reviews} == {"emoji-mixed"}
    assert all("😡" not in r.text and "⭐" not in r.text for r in emoji.reviews)

    lang = _norm(EDGE / "non_english.json")
    assert {r.review_id for r in lang.reviews} == {"en-ok"}


def test_pipeline_volume_gate_writes_errors(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EC-P1-14 via CLI: tiny dump → non-zero + errors.json."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    shutil.copy(EDGE / "below_min.json", raw / "below_min.json")
    monkeypatch.chdir(tmp_path)
    code, _out, err = invoke(
        [
            "run",
            "--config",
            str(default_config_path),
            "--lookback-weeks",
            "10",
            "--week",
            "2026-W51",
            "--ingest-mode",
            "file",
        ]
    )
    assert code == 1
    assert "insufficient_volume" in err
    errors = tmp_path / "data" / "runs" / "2026-W51" / "errors.json"
    assert errors.is_file()
    payload = json.loads(errors.read_text(encoding="utf-8"))
    assert payload["code"] == "insufficient_volume"


def test_pipeline_writes_cleaned_from_sample(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Happy path: sample fixture → data/cleaned/{week_id}.json."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    shutil.copy(SAMPLE, raw / "raw_reviews_sample.json")
    monkeypatch.chdir(tmp_path)
    code, out, err = invoke(
        [
            "run",
            "--config",
            str(default_config_path),
            "--lookback-weeks",
            "10",
            "--week",
            "2026-W51",
            "--ingest-mode",
            "file",
        ]
    )
    assert code == 0, err
    assert "cleaned_path=" in out
    cleaned = tmp_path / "data" / "cleaned" / "2026-W51.json"
    assert cleaned.is_file()
    data = json.loads(cleaned.read_text(encoding="utf-8"))
    assert len(data) >= 20
    for row in data:
        assert_no_identity_fields(row)
