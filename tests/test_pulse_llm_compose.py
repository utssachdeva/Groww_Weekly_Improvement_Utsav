"""Tests for P3.5: LLM pulse compose, payload minimality, grounding checks, retry & fallback."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.llm.client import LlmClient, LlmClientError, LlmResponse
from src.models import IDENTITY_FIELDS, Review
from src.pulse.compose import compose_pulse
from src.pulse.compose_payload import build_compose_payload
from src.pulse.grounding import check_grounding
from src.pulse.quotes import select_quotes
from src.pulse.validate import validate_pulse
from src.theme.build import build_theme_set

FIXTURE_PATH = Path("tests/fixtures/scrubbed_theme_sample.json")


def _load_fixture_reviews() -> list[Review]:
    raw = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    return [Review.model_validate(row) for row in raw]


class _FakeLlmClient(LlmClient):
    """Deterministic fake LLM client returning queued responses."""

    def __init__(self, responses: list[str | Exception]) -> None:
        super().__init__(api_key="test-key", model="test-model")
        self._responses = list(responses)
        self.calls: list[dict[str, str]] = []

    def complete(self, *, system_prompt: str, user_content: str) -> LlmResponse:
        self.calls.append(
            {"system_prompt": system_prompt, "user_content": user_content}
        )
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return LlmResponse(
            content=item,
            model="test-model",
            input_tokens=512,
            output_tokens=210,
        )


def _valid_llm_json(top_themes) -> str:
    t0, t1, t2 = top_themes[:3]
    return json.dumps(
        {
            "headline": f"Top user issues this week center on {t0.label}, {t1.label}, and {t2.label}.",
            "summaries": [
                {
                    "theme_id": t0.theme_id,
                    "summary": f"Users reported {t0.count} issues in {t0.label}.",
                },
                {
                    "theme_id": t1.theme_id,
                    "summary": f"Feedback shows {t1.count} reviews citing {t1.label}.",
                },
                {
                    "theme_id": t2.theme_id,
                    "summary": f"Reviewers logged {t2.count} mentions of {t2.label}.",
                },
            ],
            "actions": [
                {
                    "theme_id": t0.theme_id,
                    "title": "Resolve top support blockers",
                    "rationale": f"Address the {t0.count} reviews in {t0.label}.",
                    "owner_hint": "Support",
                },
                {
                    "theme_id": t1.theme_id,
                    "title": "Stabilize core order flows",
                    "rationale": f"Reduce friction across {t1.count} reviews in {t1.label}.",
                    "owner_hint": "Product",
                },
                {
                    "theme_id": t2.theme_id,
                    "title": "Clarify fee and product UX",
                    "rationale": f"Improve clarity for {t2.count} reviews in {t2.label}.",
                    "owner_hint": "Growth",
                },
            ],
        }
    )


def test_compose_payload_is_minimal_and_private() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    reviews_by_id = {r.review_id: r for r in reviews}
    quotes = select_quotes(top, reviews_by_id, n=3)

    payload = build_compose_payload(
        week_id="2026-W51",
        window_start="2026-10-13",
        window_end="2026-12-15",
        reviews=reviews,
        top_themes=top,
        quotes=quotes,
    )

    assert set(payload.keys()) == {"week_id", "window", "top_themes", "quotes"}
    assert len(payload["top_themes"]) == 3
    assert len(payload["quotes"]) == 3

    dumped = json.dumps(payload)
    # No review_ids anywhere in payload
    for r in reviews:
        assert r.review_id not in dumped
    # No identity field keys
    for field in IDENTITY_FIELDS:
        assert f'"{field}"' not in dumped
    # No review text beyond the 3 selected quotes
    selected_quote_ids = {q.review_id for q in quotes}
    for r in reviews:
        if r.review_id not in selected_quote_ids and len(r.text) > 30:
            assert r.text not in dumped


def test_compose_with_mocked_llm_valid_json() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    fake = _FakeLlmClient([_valid_llm_json(top)])

    res = compose_pulse(
        build_res.theme_set,
        reviews,
        week_id="2026-W51",
        compose_mode="llm",
        llm_client=fake,
    )

    assert len(fake.calls) == 1
    assert res.pulse.compose_mode == "llm"
    assert res.pulse.compose_fallback_reason is None
    assert res.pulse.headline.startswith("Top user issues this week")
    assert res.pulse.llm_usage == {
        "model": "test-model",
        "input_tokens": 512,
        "output_tokens": 210,
    }
    assert res.pulse.actions[0].title == "Resolve top support blockers"
    assert res.validation.ok


def test_compose_invalid_json_retries_then_falls_back() -> None:
    reviews = _load_fixture_reviews()
    build_res, _ = build_theme_set(reviews, week_id="2026-W51")
    fake = _FakeLlmClient(["not json", "{still broken", "nope"])

    res = compose_pulse(
        build_res.theme_set,
        reviews,
        week_id="2026-W51",
        compose_mode="llm",
        llm_client=fake,
        llm_max_retries=2,
    )

    assert len(fake.calls) == 3  # 1 initial + 2 retries
    assert res.pulse.compose_mode == "template_fallback"
    assert res.pulse.compose_fallback_reason is not None
    assert "compose_schema" in res.pulse.compose_fallback_reason
    assert res.validation.ok


def test_compose_retries_and_recovers_on_second_attempt() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    fake = _FakeLlmClient(["not valid json", _valid_llm_json(top)])

    res = compose_pulse(
        build_res.theme_set,
        reviews,
        week_id="2026-W51",
        compose_mode="llm",
        llm_client=fake,
        llm_max_retries=2,
    )

    assert len(fake.calls) == 2
    assert "failed validation" in fake.calls[1]["user_content"]
    assert res.pulse.compose_mode == "llm"
    assert res.validation.ok


def test_grounding_rejects_invented_number_and_falls_back() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    bad = json.loads(_valid_llm_json(top))
    bad["headline"] = "Over 9999 users complained about outages this week."
    bad_str = json.dumps(bad)

    fake = _FakeLlmClient([bad_str, bad_str, bad_str])
    res = compose_pulse(
        build_res.theme_set,
        reviews,
        week_id="2026-W51",
        compose_mode="llm",
        llm_client=fake,
        llm_max_retries=2,
    )

    assert res.pulse.compose_mode == "template_fallback"
    assert "compose_numbers" in (res.pulse.compose_fallback_reason or "")
    assert res.validation.ok


def test_grounding_rejects_non_top_theme_id() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    reviews_by_id = {r.review_id: r for r in reviews}
    quotes = select_quotes(top, reviews_by_id, n=3)
    payload = build_compose_payload(
        week_id="2026-W51",
        window_start="2026-10-13",
        window_end="2026-12-15",
        reviews=reviews,
        top_themes=top,
        quotes=quotes,
    )

    bad = json.loads(_valid_llm_json(top))
    bad["actions"][0]["theme_id"] = "invented_theme_xyz"
    g = check_grounding(json.dumps(bad), payload)
    assert not g.ok
    assert "compose_theme_ids" in g.checks_failed


def test_grounding_rejects_invented_quote() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    reviews_by_id = {r.review_id: r for r in reviews}
    quotes = select_quotes(top, reviews_by_id, n=3)
    payload = build_compose_payload(
        week_id="2026-W51",
        window_start="2026-10-13",
        window_end="2026-12-15",
        reviews=reviews,
        top_themes=top,
        quotes=quotes,
    )

    bad = json.loads(_valid_llm_json(top))
    bad["summaries"][0]["summary"] = 'Users said "totally fabricated quote never in payload".'
    g = check_grounding(json.dumps(bad), payload)
    assert not g.ok
    assert "compose_no_new_quotes" in g.checks_failed


def test_missing_llm_api_key_falls_back_without_network_call() -> None:
    reviews = _load_fixture_reviews()
    build_res, _ = build_theme_set(reviews, week_id="2026-W51")

    with patch("urllib.request.urlopen") as mock_urlopen:
        res = compose_pulse(
            build_res.theme_set,
            reviews,
            week_id="2026-W51",
            compose_mode="llm",
            llm_api_key="",
        )
        mock_urlopen.assert_not_called()

    assert res.pulse.compose_mode == "template_fallback"
    assert res.pulse.compose_fallback_reason == "missing_llm_api_key"
    assert res.validation.ok


def test_llm_client_error_falls_back_cleanly() -> None:
    reviews = _load_fixture_reviews()
    build_res, _ = build_theme_set(reviews, week_id="2026-W51")
    fake = _FakeLlmClient([LlmClientError("llm_timeout", "timed out")])

    res = compose_pulse(
        build_res.theme_set,
        reviews,
        week_id="2026-W51",
        compose_mode="llm",
        llm_client=fake,
    )

    assert res.pulse.compose_mode == "template_fallback"
    assert "llm_timeout" in (res.pulse.compose_fallback_reason or "")
    assert res.validation.ok


def test_validate_pulse_grounding_gate() -> None:
    reviews = _load_fixture_reviews()
    build_res, top = build_theme_set(reviews, week_id="2026-W51")
    fake = _FakeLlmClient([_valid_llm_json(top)])
    res = compose_pulse(
        build_res.theme_set,
        reviews,
        week_id="2026-W51",
        compose_mode="llm",
        llm_client=fake,
    )
    reviews_by_id = {r.review_id: r for r in reviews}
    bad_val = validate_pulse(
        res.pulse,
        res.markdown,
        reviews_by_id=reviews_by_id,
        theme_set=build_res.theme_set,
        grounding_ok=False,
    )
    assert not bad_val.ok
    assert "grounding" in bad_val.codes


def test_groq_defaults_and_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_123")

    client = LlmClient()
    assert client.api_key == "gsk_test_123"
    assert client.model == "openai/gpt-oss-120b"
    assert client.base_url == "https://api.groq.com/openai/v1"

