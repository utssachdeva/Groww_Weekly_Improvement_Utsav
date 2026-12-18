"""P1.2 public_client ingest tests (Path B) — EC-P1-17 / EC-P1-18."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ingest import (
    SOURCE_PLAY_PUBLIC_CLIENT,
    SOURCE_PLAY_PUBLIC_EXPORT,
    PublicClientError,
    PublicClientUnavailable,
    ingest_public_client,
)
from src.ingest import public_client as pc
from tests.conftest import invoke


def _failing_fetch(package_id: str, locale: str, count: int) -> list[dict]:
    raise PublicClientError("rate-limit / blocked (mock)")


def _empty_fetch(package_id: str, locale: str, count: int) -> list[dict]:
    return []


def _ok_fetch(package_id: str, locale: str, count: int) -> list[dict]:
    return [
        {
            "reviewId": "pub-1",
            "content": "KYC is slow",
            "score": 2,
            "at": "2026-12-01T00:00:00Z",
            "userName": "Anon",
        }
    ]


def test_ec_p1_17_fallback_to_file_when_client_fails(tmp_path: Path) -> None:
    """EC-P1-17: public_client failure → fall back to file if raw exists."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "export.json").write_text(
        json.dumps(
            [
                {
                    "reviewId": "file-1",
                    "content": "from file dump",
                    "score": 3,
                    "at": "2026-12-01T00:00:00Z",
                }
            ]
        ),
        encoding="utf-8",
    )
    result = ingest_public_client(
        package_id="com.nextbillion.groww",
        locale="en_IN",
        raw_dir=raw,
        raw_glob="data/raw/*.{json,csv}",
        base_dir=tmp_path,
        fetch_fn=_failing_fetch,
        write_sidecars=False,
    )
    assert len(result.records) == 1
    assert result.records[0]["review_id"] == "file-1"
    assert result.records[0]["source"] == SOURCE_PLAY_PUBLIC_EXPORT


def test_ec_p1_17_empty_client_falls_back(tmp_path: Path) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "export.json").write_text(
        '[{"reviewId":"f2","content":"ok","score":5,"at":"2026-12-01T00:00:00Z"}]',
        encoding="utf-8",
    )
    result = ingest_public_client(
        raw_dir=raw,
        raw_glob="data/raw/*.json",
        base_dir=tmp_path,
        fetch_fn=_empty_fetch,
        write_sidecars=False,
    )
    assert result.records[0]["review_id"] == "f2"


def test_ec_p1_18_no_fallback_files_fails_clearly(tmp_path: Path) -> None:
    """EC-P1-18: public_client fail + empty raw → clear message, no silent success."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    with pytest.raises(PublicClientError) as exc:
        ingest_public_client(
            raw_dir=raw,
            raw_glob="data/raw/*.{json,csv}",
            base_dir=tmp_path,
            fetch_fn=_failing_fetch,
            write_sidecars=False,
        )
    msg = str(exc.value).lower()
    assert exc.value.code == "public_client_failed"
    assert "data/raw" in msg
    assert "export" in msg or "drop" in msg


def test_public_client_success_caches_timestamped_raw(tmp_path: Path) -> None:
    """P1-S2: raw dump cached under data/raw/ before parse."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    fixed = datetime(2026, 12, 14, 15, 30, 0, tzinfo=timezone.utc)
    result = ingest_public_client(
        package_id="com.nextbillion.groww",
        locale="en_IN",
        raw_dir=raw,
        raw_glob="data/raw/*.{json,csv}",
        base_dir=tmp_path,
        fetch_fn=_ok_fetch,
        write_sidecars=True,
        now=fixed,
    )
    assert len(result.records) == 1
    assert result.records[0]["review_id"] == "pub-1"
    assert result.records[0]["text"] == "KYC is slow"
    assert result.records[0]["source"] == SOURCE_PLAY_PUBLIC_CLIENT
    assert result.records[0].get("userName") == "Anon"

    dump = raw / "20261214T153000Z.json"
    assert dump.is_file()
    envelope = json.loads(dump.read_text(encoding="utf-8"))
    assert envelope["package_id"] == "com.nextbillion.groww"
    assert envelope["locale"] == "en_IN"
    assert envelope["source"] == SOURCE_PLAY_PUBLIC_CLIENT
    assert isinstance(envelope["reviews"], list)
    assert envelope["reviews"][0]["reviewId"] == "pub-1"
    assert (raw / "20261214T153000Z.json.ingest.json").is_file()


def test_unavailable_library_falls_back_when_files_exist(tmp_path: Path) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "export.json").write_text(
        '[{"reviewId":"u1","content":"file path","score":4,"at":"2026-12-01T00:00:00Z"}]',
        encoding="utf-8",
    )

    def _unavailable(package_id: str, locale: str, count: int) -> list[dict]:
        raise PublicClientUnavailable()

    result = ingest_public_client(
        raw_dir=raw,
        raw_glob="data/raw/*.json",
        base_dir=tmp_path,
        fetch_fn=_unavailable,
        write_sidecars=False,
    )
    assert result.records[0]["review_id"] == "u1"


def test_locale_to_lang_country() -> None:
    assert pc.locale_to_lang_country("en_IN") == ("en", "in")
    assert pc.locale_to_lang_country("hi-IN") == ("hi", "in")


def test_cli_public_client_fallback(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    sample = Path(__file__).resolve().parent / "fixtures" / "raw_reviews_sample.json"
    (raw / "export.json").write_text(
        sample.read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pc, "fetch_play_reviews", _failing_fetch)

    code, out, err = invoke(
        [
            "run",
            "--config",
            str(default_config_path),
            "--week",
            "2026-W51",
            "--ingest-mode",
            "public_client",
        ]
    )
    assert code == 0, err
    assert "raw_records=25" in out
    assert "cleaned_path=" in out
    assert (tmp_path / "data" / "cleaned" / "2026-W51.json").is_file()


def test_cli_public_client_no_files_exits_nonzero(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "data" / "raw").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pc, "fetch_play_reviews", _failing_fetch)

    code, _out, err = invoke(
        [
            "run",
            "--config",
            str(default_config_path),
            "--ingest-mode",
            "public_client",
        ]
    )
    assert code == 1
    assert "public_client_failed" in err or "data/raw" in err.lower()
