"""P3b pulse compose offline (eval P3-M6…M9, M11–M12, M15)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from src.models import Review
from src.pulse.compose import compose_pulse, write_pulse_artifacts
from src.pulse.validate import pulse_body_word_count
from src.theme.build import build_theme_set

FIXTURE = Path("tests/fixtures/scrubbed_theme_sample.json")


def _load_fixture() -> list[Review]:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [Review.model_validate(r) for r in rows]


def test_fixture_composes_valid_pulse(tmp_path: Path) -> None:
    """Offline fixture → ThemeSet + pulse.json/md; 3/3/3; ≤250; verbatim."""
    reviews = _load_fixture()
    build, _top = build_theme_set(reviews, week_id="2026-W51")
    result = compose_pulse(build.theme_set, reviews, week_id="2026-W51")
    assert len(result.pulse.top_themes) == 3
    assert len(result.pulse.quotes) == 3
    assert len(result.pulse.actions) == 3
    assert result.pulse.word_count <= 250
    assert result.validation.ok

    by_id = {r.review_id: r for r in reviews}
    for q in result.pulse.quotes:
        assert q.text in by_id[q.review_id].text

    for action in result.pulse.actions:
        assert action.owner_hint in {"Product", "Support", "Growth"}

    md = result.markdown
    assert "Groww Weekly Review Pulse — 2026-W51" in md
    assert "## Top themes" in md
    assert "## What users said" in md
    assert "## Three actions" in md
    assert pulse_body_word_count(md) == result.pulse.word_count

    json_path, md_path = write_pulse_artifacts(
        result, runs_dir=tmp_path, week_id="2026-W51"
    )
    assert json_path.is_file()
    assert md_path.is_file()
    themes_path = tmp_path / "2026-W51" / "themes.json"
    themes_path.write_text(
        build.theme_set.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    assert len(json.loads(themes_path.read_text(encoding="utf-8"))["themes"]) <= 5


def test_no_llm_api_key_required(monkeypatch) -> None:
    """Rules-first path: missing LLM_API_KEY is N/A / not a blocker (EC-P3-25)."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert os.environ.get("LLM_API_KEY") in (None, "")
    reviews = _load_fixture()
    build, _ = build_theme_set(reviews, week_id="2026-W51")
    result = compose_pulse(build.theme_set, reviews, week_id="2026-W51")
    assert result.validation.ok


def test_quotes_are_substrings_not_invented() -> None:
    reviews = _load_fixture()
    build, _ = build_theme_set(reviews, week_id="2026-W51")
    result = compose_pulse(build.theme_set, reviews, week_id="2026-W51")
    by_id = {r.review_id: r for r in reviews}
    for q in result.pulse.quotes:
        assert q.text in by_id[q.review_id].text
        # Must not be a paraphrase that isn't in source
        assert len(q.text) >= 8
