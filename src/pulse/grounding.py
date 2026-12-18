"""Grounding checks for the P3.5 LLM compose output.

Checks:
- compose_schema: valid JSON, headline present, exactly 3 summaries, 3 actions
- compose_theme_ids: every theme_id in top_themes; each top theme has 1 summary
- compose_owner: owner_hint in Product | Support | Growth
- compose_numbers: every number in output appears in payload
- compose_no_new_quotes: any quoted text must be a substring of a payload quote
- compose_length: headline <=25w, summary <=25w, action title <=10w, rationale <=25w
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, ValidationError

from src.theme.taxonomy import ALLOWED_OWNER_HINTS

MAX_HEADLINE_WORDS = 25
MAX_SUMMARY_WORDS = 25
MAX_ACTION_TITLE_WORDS = 10
MAX_ACTION_RATIONALE_WORDS = 25

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_QUOTED_RE = re.compile(r'"([^"]+)"|“([^”]+)”')


class LlmThemeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_id: str
    summary: str


class LlmActionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_id: str
    title: str
    rationale: str
    owner_hint: str


class LlmComposeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    summaries: list[LlmThemeSummary]
    actions: list[LlmActionItem]


@dataclass
class GroundingFailure:
    check: str
    message: str


@dataclass
class GroundingResult:
    ok: bool
    output: LlmComposeOutput | None = None
    failures: list[GroundingFailure] = field(default_factory=list)

    @property
    def checks_failed(self) -> list[str]:
        return [f.check for f in self.failures]

    def summary_reason(self) -> str:
        return "; ".join(f"{f.check}: {f.message}" for f in self.failures)


def _extract_numbers(text: str) -> list[str]:
    return _NUMBER_RE.findall(text or "")


def _allowed_numbers_from_payload(payload: dict) -> set[str]:
    """Collect every numeric token present in the payload (plus percentage forms)."""
    allowed: set[str] = set()
    raw_json = json.dumps(payload)
    for num in _extract_numbers(raw_json):
        allowed.add(num)
        try:
            val = float(num)
            if val.is_integer():
                allowed.add(str(int(val)))
            else:
                allowed.add(f"{val:.1f}")
                allowed.add(f"{val:.2f}")
        except ValueError:
            pass

    # Allow percentage representation of share_1_2_star (e.g., 0.88 -> "88", "88.0")
    # and star references 1, 2 (for "1-2 star") when share_1_2_star is present.
    for theme in payload.get("top_themes", []):
        share = theme.get("share_1_2_star")
        if isinstance(share, (int, float)):
            pct = round(share * 100)
            allowed.add(str(pct))
            allowed.add(f"{share * 100:.1f}")
            allowed.update({"1", "2"})
    return allowed


def _strip_markdown_fences(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _word_count(text: str) -> int:
    return len((text or "").split())


def check_grounding(
    raw_text: str,
    payload: dict,
    *,
    expected_themes: int = 3,
    expected_actions: int = 3,
) -> GroundingResult:
    """Validate raw LLM JSON output against all P3.5 grounding checks."""
    cleaned = _strip_markdown_fences(raw_text)
    try:
        parsed_json = json.loads(cleaned)
    except Exception as exc:
        return GroundingResult(
            ok=False,
            failures=[
                GroundingFailure("compose_schema", f"Invalid JSON: {exc}")
            ],
        )

    try:
        output = LlmComposeOutput.model_validate(parsed_json)
    except ValidationError as exc:
        return GroundingResult(
            ok=False,
            failures=[
                GroundingFailure(
                    "compose_schema", f"Schema validation failed: {exc}"
                )
            ],
        )

    failures: list[GroundingFailure] = []

    # 1. compose_schema counts & non-empty headline
    if not output.headline.strip():
        failures.append(
            GroundingFailure("compose_schema", "headline must be non-empty.")
        )
    if len(output.summaries) != expected_themes:
        failures.append(
            GroundingFailure(
                "compose_schema",
                f"Expected {expected_themes} summaries; got {len(output.summaries)}.",
            )
        )
    if len(output.actions) != expected_actions:
        failures.append(
            GroundingFailure(
                "compose_schema",
                f"Expected {expected_actions} actions; got {len(output.actions)}.",
            )
        )

    # 2. compose_theme_ids
    top_ids = {t["theme_id"] for t in payload.get("top_themes", [])}
    summary_ids = [s.theme_id for s in output.summaries]
    for tid in summary_ids:
        if tid not in top_ids:
            failures.append(
                GroundingFailure(
                    "compose_theme_ids",
                    f"Summary theme_id={tid!r} not in top_themes {sorted(top_ids)}.",
                )
            )
    if set(summary_ids) != top_ids or len(summary_ids) != len(set(summary_ids)):
        failures.append(
            GroundingFailure(
                "compose_theme_ids",
                f"Each top theme must have exactly one summary (expected {sorted(top_ids)}, got {summary_ids}).",
            )
        )
    for a in output.actions:
        if a.theme_id not in top_ids:
            failures.append(
                GroundingFailure(
                    "compose_theme_ids",
                    f"Action theme_id={a.theme_id!r} not in top_themes {sorted(top_ids)}.",
                )
            )

    # 3. compose_owner
    for i, a in enumerate(output.actions):
        if a.owner_hint not in ALLOWED_OWNER_HINTS:
            failures.append(
                GroundingFailure(
                    "compose_owner",
                    f"Action[{i}] owner_hint={a.owner_hint!r} not in {sorted(ALLOWED_OWNER_HINTS)}.",
                )
            )

    # 4. compose_numbers
    allowed_numbers = _allowed_numbers_from_payload(payload)
    all_texts: list[tuple[str, str]] = [("headline", output.headline)]
    for s in output.summaries:
        all_texts.append((f"summary[{s.theme_id}]", s.summary))
    for i, a in enumerate(output.actions):
        all_texts.append((f"action[{i}].title", a.title))
        all_texts.append((f"action[{i}].rationale", a.rationale))

    for field_name, text in all_texts:
        for num in _extract_numbers(text):
            if num not in allowed_numbers:
                failures.append(
                    GroundingFailure(
                        "compose_numbers",
                        f"Number {num!r} in {field_name} does not appear in payload.",
                    )
                )

    # 5. compose_no_new_quotes
    payload_quotes = [q.get("text", "") for q in payload.get("quotes", [])]
    for field_name, text in all_texts:
        for match in _QUOTED_RE.finditer(text or ""):
            snippet = match.group(1) or match.group(2) or ""
            if snippet and not any(snippet in pq for pq in payload_quotes):
                failures.append(
                    GroundingFailure(
                        "compose_no_new_quotes",
                        f"Quoted text {snippet!r} in {field_name} is not a substring of any payload quote.",
                    )
                )

    # 6. compose_length
    if _word_count(output.headline) > MAX_HEADLINE_WORDS:
        failures.append(
            GroundingFailure(
                "compose_length",
                f"headline exceeds {MAX_HEADLINE_WORDS} words ({_word_count(output.headline)}).",
            )
        )
    for s in output.summaries:
        wc = _word_count(s.summary)
        if wc > MAX_SUMMARY_WORDS:
            failures.append(
                GroundingFailure(
                    "compose_length",
                    f"summary[{s.theme_id}] exceeds {MAX_SUMMARY_WORDS} words ({wc}).",
                )
            )
    for i, a in enumerate(output.actions):
        twc = _word_count(a.title)
        if twc > MAX_ACTION_TITLE_WORDS:
            failures.append(
                GroundingFailure(
                    "compose_length",
                    f"action[{i}].title exceeds {MAX_ACTION_TITLE_WORDS} words ({twc}).",
                )
            )
        rwc = _word_count(a.rationale)
        if rwc > MAX_ACTION_RATIONALE_WORDS:
            failures.append(
                GroundingFailure(
                    "compose_length",
                    f"action[{i}].rationale exceeds {MAX_ACTION_RATIONALE_WORDS} words ({rwc}).",
                )
            )

    return GroundingResult(
        ok=len(failures) == 0,
        output=output if len(failures) == 0 else None,
        failures=failures,
    )
