"""P1.1 file ingest tests (Path A)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ingest import (
    SOURCE_PLAY_PUBLIC_EXPORT,
    EmptyIngestError,
    ParseError,
    UnsupportedFormatError,
    expand_raw_glob,
    ingest_files,
    load_raw_file,
    map_row,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE_JSON = FIXTURES / "raw_reviews_sample.json"


def test_map_row_alias_columns() -> None:
    """EC-P1-04: alternate columns map to canonical Review-oriented keys."""
    adapted = map_row(
        {
            "reviewId": "abc",
            "content": "slow KYC",
            "score": 2,
            "at": "2026-12-01T00:00:00Z",
            "userName": "should-remain-until-normalize",
        }
    )
    assert adapted["review_id"] == "abc"
    assert adapted["text"] == "slow KYC"
    assert adapted["rating"] == 2
    assert adapted["submitted_at"] == "2026-12-01T00:00:00Z"
    assert adapted["source"] == SOURCE_PLAY_PUBLIC_EXPORT
    assert adapted["userName"] == "should-remain-until-normalize"


def test_load_sample_json_fixture() -> None:
    rows = load_raw_file(SAMPLE_JSON)
    assert len(rows) >= 20
    adapted = map_row(rows[0])
    assert "text" in adapted or "content" in rows[0]
    assert adapted["source"] == SOURCE_PLAY_PUBLIC_EXPORT


def test_ingest_files_writes_sidecar(tmp_path: Path) -> None:
    raw = tmp_path / "export.json"
    raw.write_text(
        json.dumps(
            [
                {
                    "reviewId": "r1",
                    "content": "hello",
                    "score": 5,
                    "at": "2026-12-01T00:00:00Z",
                }
            ]
        ),
        encoding="utf-8",
    )
    fixed_now = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)
    result = ingest_files(
        "*.{json,csv}",
        base_dir=tmp_path,
        write_sidecars=True,
        now=fixed_now,
    )
    assert len(result.records) == 1
    assert result.records[0]["review_id"] == "r1"
    assert result.records[0]["text"] == "hello"
    assert result.records[0]["source"] == SOURCE_PLAY_PUBLIC_EXPORT
    assert len(result.files) == 1
    assert result.files[0].original_filename == "export.json"
    assert result.files[0].ingested_at == "2026-12-14T12:00:00Z"

    sidecar = tmp_path / "export.json.ingest.json"
    assert sidecar.is_file()
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    assert meta["original_filename"] == "export.json"
    assert meta["ingested_at"] == "2026-12-14T12:00:00Z"
    assert meta["source"] == SOURCE_PLAY_PUBLIC_EXPORT
    assert meta["record_count"] == 1
    # Raw dump left immutable
    assert json.loads(raw.read_text(encoding="utf-8"))[0]["reviewId"] == "r1"


def test_ingest_csv_alias_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "alias_columns.csv"
    csv_path.write_text(
        "reviewId,content,score,at\n"
        "c1,bank linking failed,1,2026-12-01T10:00:00Z\n"
        "c2,great app,5,2026-12-02T10:00:00Z\n",
        encoding="utf-8",
    )
    result = ingest_files("*.csv", base_dir=tmp_path, write_sidecars=False)
    assert len(result.records) == 2
    assert result.records[0]["review_id"] == "c1"
    assert result.records[0]["text"] == "bank linking failed"
    assert result.records[0]["rating"] == "1"
    assert result.records[1]["submitted_at"] == "2026-12-02T10:00:00Z"


def test_ingest_empty_array(tmp_path: Path) -> None:
    """EC-P1-01: empty JSON array yields zero records (no fake reviews)."""
    (tmp_path / "empty.json").write_text("[]\n", encoding="utf-8")
    result = ingest_files("*.json", base_dir=tmp_path, write_sidecars=False)
    assert result.records == []
    assert result.files[0].record_count == 0


def test_ingest_no_files_raises(tmp_path: Path) -> None:
    with pytest.raises(EmptyIngestError) as exc:
        ingest_files("*.{json,csv}", base_dir=tmp_path)
    assert exc.value.code == "empty_ingest"


def test_parse_truncated_json_named_error(tmp_path: Path) -> None:
    """EC-P1-02: truncated JSON → named parse error; raw file untouched."""
    bad = tmp_path / "bad.json"
    original = '{"reviews": [{"reviewId": "x"'
    bad.write_text(original, encoding="utf-8")
    with pytest.raises(ParseError) as exc:
        load_raw_file(bad)
    assert exc.value.code == "parse_error"
    assert bad.read_text(encoding="utf-8") == original


def test_unsupported_txt_format(tmp_path: Path) -> None:
    txt = tmp_path / "notes.txt"
    txt.write_text("not a dump", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError) as exc:
        load_raw_file(txt)
    assert exc.value.code == "unsupported_format"


def test_utf8_bom_and_hindi(tmp_path: Path) -> None:
    """EC-P1-03: UTF-8 BOM + Hindi text loads without mojibake crash."""
    payload = [
        {
            "reviewId": "hi-1",
            "content": "ऐप अच्छा है लेकिन KYC में समस्या है",
            "score": 3,
            "at": "2026-12-01T00:00:00Z",
        }
    ]
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    rows = load_raw_file(path)
    adapted = map_row(rows[0])
    assert "KYC" in adapted["text"]
    assert "ऐप" in adapted["text"]


def test_expand_raw_glob_brace(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text("[]", encoding="utf-8")
    (tmp_path / "b.csv").write_text("reviewId\n", encoding="utf-8")
    (tmp_path / "c.txt").write_text("x", encoding="utf-8")
    found = expand_raw_glob("*.{json,csv}", base_dir=tmp_path)
    names = {p.name for p in found}
    assert names == {"a.json", "b.csv"}


def test_ingest_sample_fixture_end_to_end(tmp_path: Path) -> None:
    dest = tmp_path / "raw_reviews_sample.json"
    dest.write_text(SAMPLE_JSON.read_text(encoding="utf-8"), encoding="utf-8")
    result = ingest_files("*.json", base_dir=tmp_path, write_sidecars=True)
    assert len(result.records) == 25
    assert all(r.get("source") == SOURCE_PLAY_PUBLIC_EXPORT for r in result.records)
    assert all("text" in r for r in result.records)
    assert (tmp_path / "raw_reviews_sample.json.ingest.json").is_file()
