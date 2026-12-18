from pathlib import Path

import pytest

from src.pipeline import compute_week_id
from tests.conftest import invoke

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "raw_reviews_sample.json"


def test_help_exit_zero() -> None:
    code, out, err = invoke(["--help"])
    assert code == 0
    text = out + err
    assert "Groww weekly review pulse" in text
    assert "--lookback-weeks" in text
    assert "--week" in text
    assert "--ingest-mode" in text
    assert "--config" in text


def test_run_help_documents_flags() -> None:
    code, out, err = invoke(["run", "--help"])
    assert code == 0
    text = out + err
    for flag in ("--lookback-weeks", "--week", "--ingest-mode", "--config"):
        assert flag in text


def test_run_volume_gate_on_tiny_dump(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "sample.json").write_text(
        '[{"reviewId":"r1","content":"ok","score":5,"at":"2026-12-01T00:00:00Z"}]',
        encoding="utf-8",
    )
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
    assert code == 1
    assert "week_id=2026-W51" in out
    assert "ingested_files=1" in out
    assert "insufficient_volume" in err
    assert (tmp_path / "data" / "runs" / "2026-W51" / "errors.json").is_file()
    assert (raw / "sample.json.ingest.json").is_file()


def test_run_explicit_week_empty_array_volume_fails(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "sample.json").write_text("[]", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    code, out, err = invoke(
        ["run", "--config", str(default_config_path), "--week", "2026-W11"]
    )
    assert code == 1
    assert "week_id=2026-W11" in out
    assert "insufficient_volume" in err


def test_run_sample_writes_cleaned(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "raw_reviews_sample.json").write_text(
        SAMPLE.read_text(encoding="utf-8"), encoding="utf-8"
    )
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
    assert "cleaned_reviews=" in out
    week_id = next(
        line.split("=", 1)[1]
        for line in out.splitlines()
        if line.startswith("week_id=")
    )
    assert week_id == "2026-W51"
    cleaned = tmp_path / "data" / "cleaned" / "2026-W51.json"
    assert cleaned.is_file()


def test_run_empty_raw_exits_nonzero(
    default_config_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "data" / "raw").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    code, _out, err = invoke(
        ["run", "--config", str(default_config_path), "--ingest-mode", "file"]
    )
    assert code == 1
    assert "data/raw" in err.lower() or "no json/csv" in err.lower()


def test_compute_week_id_auto() -> None:
    assert compute_week_id("auto")  # smoke
