"""P5 hardening: manifest observability, week isolation, golden fixture (eval P5-M1/M2/M4, S5)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.models import Review
from src.pulse.compose import compose_pulse
from src.theme.build import build_theme_set
from tests.conftest import invoke
from tests.test_pulse_llm_compose import _FakeLlmClient, _valid_llm_json

FIXTURES = Path(__file__).resolve().parent / "fixtures"
RAW_SAMPLE = FIXTURES / "raw_reviews_sample.json"
GOLDEN_REVIEWS = FIXTURES / "scrubbed_theme_sample.json"

GOLDEN_THEME_COUNTS = {
    "support_resolution": 12,
    "trading_reliability": 12,
    "charges_fees": 10,
    "investing_ux": 14,
    "fo_margins": 8,
}
GOLDEN_TOP_IDS = ["support_resolution", "trading_reliability", "charges_fees"]
STAGES = ("ingest", "normalize", "privacy", "theme", "compose")


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("LLM_API_KEY", "GROQ_API_KEY", "PULSE_EMAIL_TO", "PULSE_DOC_ID"):
        monkeypatch.delenv(var, raising=False)
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "raw_reviews_sample.json").write_text(
        RAW_SAMPLE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run(config: Path, week: str) -> tuple[int, str, str]:
    with patch("urllib.request.urlopen") as mock_urlopen:
        result = invoke(
            [
                "run",
                "--config",
                str(config),
                "--lookback-weeks",
                "10",
                "--week",
                week,
                "--ingest-mode",
                "file",
            ]
        )
        mock_urlopen.assert_not_called()
    return result


def _manifest(root: Path, week: str) -> dict:
    return json.loads(
        (root / "data" / "runs" / week / "manifest.json").read_text(encoding="utf-8")
    )


def test_manifest_explains_successful_run(
    workdir: Path, default_config_path: Path
) -> None:
    code, out, err = _run(default_config_path, "2026-W51")
    assert code == 0, err
    assert "manifest=" in out

    m = _manifest(workdir, "2026-W51")
    assert m["week_id"] == "2026-W51"
    assert m["status"] == "ok"
    assert m["error"] is None
    assert m["started_at"] and m["finished_at"]
    for stage in STAGES:
        assert "duration_ms" in m["stages"][stage]

    counts = m["counts"]
    assert counts["raw_records"] >= counts["after_normalize"] >= counts["after_scrub"]
    assert counts["cleaned"] == counts["after_scrub"]
    assert sum(m["rating_histogram"].values()) == counts["after_scrub"]
    assert set(m["rating_histogram"]) == {"1", "2", "3", "4", "5"}

    assert m["taxonomy_version"] == "groww-v1"
    assert 1 <= len(m["themes"]) <= 5
    assert all("severity_score" in t for t in m["themes"])
    assert len(m["top_theme_ids"]) == 3

    compose = m["compose"]
    assert compose["mode"] == "template_fallback"
    assert compose["fallback_reason"] == "missing_llm_api_key"
    assert compose["model_configured"]
    assert compose["prompt"]["sha256"] is None or len(compose["prompt"]["sha256"]) == 12

    assert m["gates"]["volume"]["passed"] is True
    assert m["gates"]["themes"]["passed"] is True
    assert m["gates"]["pulse_validation"]["passed"] is True
    assert m["ingest"]["files"][0]["filename"] == "raw_reviews_sample.json"
    assert m["artifacts"]["pulse_md"].endswith("data/runs/2026-W51/pulse.md")


def test_manifest_has_no_review_text(workdir: Path, default_config_path: Path) -> None:
    code, _out, err = _run(default_config_path, "2026-W51")
    assert code == 0, err
    manifest_text = (workdir / "data" / "runs" / "2026-W51" / "manifest.json").read_text(
        encoding="utf-8"
    )
    cleaned = json.loads(
        (workdir / "data" / "cleaned" / "2026-W51.json").read_text(encoding="utf-8")
    )
    rows = cleaned["reviews"] if isinstance(cleaned, dict) else cleaned
    for row in rows:
        assert row["text"] not in manifest_text


def test_manifest_records_failed_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, default_config_path: Path
) -> None:
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "tiny.json").write_text(
        '[{"reviewId":"r1","content":"ok","score":5,"at":"2026-12-01T00:00:00Z"}]',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    code, _out, _err = _run(default_config_path, "2026-W51")
    assert code == 1

    m = _manifest(tmp_path, "2026-W51")
    assert m["status"] == "failed"
    assert m["error"]["code"] == "insufficient_volume"
    assert m["error"]["stage"] == "volume_gate"
    assert m["gates"]["volume"]["passed"] is False
    assert m["compose"] is None


def test_ec_p5_01_two_weeks_stay_isolated(
    workdir: Path, default_config_path: Path
) -> None:
    code, _out, err = _run(default_config_path, "2026-W51")
    assert code == 0, err
    w51 = workdir / "data" / "runs" / "2026-W51"
    w51_pulse = (w51 / "pulse.md").read_text(encoding="utf-8")
    w51_manifest = (w51 / "manifest.json").read_text(encoding="utf-8")

    code, _out, err = _run(default_config_path, "2026-W52")
    assert code == 0, err
    w52 = workdir / "data" / "runs" / "2026-W52"

    for name in ("pulse.md", "pulse.json", "themes.json", "manifest.json"):
        assert (w51 / name).is_file()
        assert (w52 / name).is_file()
    assert (w51 / "pulse.md").read_text(encoding="utf-8") == w51_pulse
    assert (w51 / "manifest.json").read_text(encoding="utf-8") == w51_manifest
    assert _manifest(workdir, "2026-W52")["week_id"] == "2026-W52"
    assert (workdir / "data" / "cleaned" / "2026-W51.json").is_file()
    assert (workdir / "data" / "cleaned" / "2026-W52.json").is_file()


def test_ec_p5_02_rerun_same_week_keeps_delivery_fields(
    workdir: Path, default_config_path: Path
) -> None:
    code, _out, err = _run(default_config_path, "2026-W51")
    assert code == 0, err
    path = workdir / "data" / "runs" / "2026-W51" / "manifest.json"
    first = json.loads(path.read_text(encoding="utf-8"))
    delivered = {
        **first,
        "doc_url": "https://docs.google.com/document/d/abc/edit",
        "doc_appended_at": "2026-12-18T11:34:10Z",
        "email_message_id": "msg-1",
    }
    path.write_text(json.dumps(delivered), encoding="utf-8")

    code, _out, err = _run(default_config_path, "2026-W51")
    assert code == 0, err
    second = json.loads(path.read_text(encoding="utf-8"))
    assert second["doc_url"] == delivered["doc_url"]
    assert second["doc_appended_at"] == delivered["doc_appended_at"]
    assert second["email_message_id"] == "msg-1"
    assert second["status"] == "ok"
    assert second["started_at"] >= first["started_at"]


def test_ec_p5_03_success_clears_stale_errors(
    workdir: Path, default_config_path: Path
) -> None:
    run_dir = workdir / "data" / "runs" / "2026-W51"
    run_dir.mkdir(parents=True)
    (run_dir / "errors.json").write_text(
        '{"code":"insufficient_volume","message":"old"}', encoding="utf-8"
    )
    code, _out, err = _run(default_config_path, "2026-W51")
    assert code == 0, err
    assert not (run_dir / "errors.json").exists()
    assert _manifest(workdir, "2026-W51")["status"] == "ok"


def _golden_reviews() -> list[Review]:
    raw = json.loads(GOLDEN_REVIEWS.read_text(encoding="utf-8"))
    return [Review.model_validate(row) for row in raw]


def test_golden_fixture_theme_ids() -> None:
    build_result, top = build_theme_set(_golden_reviews(), week_id="2026-W51")
    counts = {t.theme_id: t.count for t in build_result.theme_set.themes}
    assert counts == GOLDEN_THEME_COUNTS
    assert [t.theme_id for t in top] == GOLDEN_TOP_IDS


@pytest.mark.parametrize("mode", ["llm", "template"])
def test_golden_fixture_pulse_passes_validators(mode: str) -> None:
    reviews = _golden_reviews()
    build_result, top = build_theme_set(reviews, week_id="2026-W51")
    fake = _FakeLlmClient([_valid_llm_json(top)]) if mode == "llm" else None

    with patch("urllib.request.urlopen") as mock_urlopen:
        result = compose_pulse(
            build_result.theme_set,
            reviews,
            week_id="2026-W51",
            compose_mode=mode,
            llm_client=fake,
        )
        mock_urlopen.assert_not_called()

    assert result.validation.ok
    assert result.pulse.compose_mode == ("llm" if mode == "llm" else "template_fallback")
    assert [t["theme_id"] for t in result.pulse.top_themes] == GOLDEN_TOP_IDS
    assert len(result.pulse.quotes) == 3
    assert len(result.pulse.actions) == 3
    assert result.pulse.word_count <= 250
    texts = {r.review_id: r.text for r in reviews}
    for quote in result.pulse.quotes:
        assert quote.text in texts[quote.review_id]
