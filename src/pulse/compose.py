"""Compose pulse.json + pulse.md from ThemeSet + reviews.

P3.5: One small LLM call on the tiny top-3 payload writes summaries, 3 actions,
and an email headline, validated by grounding checks. Falls back cleanly to
offline templates when LLM_API_KEY is unset, compose_mode == "template", or
LLM output fails JSON/grounding after retries.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.llm.client import LlmClient, LlmClientError, LlmResponse
from src.models import Action, Pulse, Quote, Review, Theme, ThemeSet
from src.pulse.actions import build_actions
from src.pulse.compose_payload import build_compose_payload
from src.pulse.grounding import LlmComposeOutput, check_grounding
from src.pulse.quotes import select_quotes
from src.pulse.validate import (
    PulseValidationError,
    ValidationResult,
    pulse_body_word_count,
    validate_pulse,
)
from src.theme.build import rank_top_themes
from src.theme.taxonomy import format_summary, format_summary_short

logger = logging.getLogger(__name__)

PROMPT_PATH = Path("prompts/pulse_compose.md")


@dataclass
class PulseComposeResult:
    pulse: Pulse
    markdown: str
    top_themes: list[Theme]
    validation: ValidationResult
    tightened: bool = False


def _fmt_avg(avg: float | None) -> str:
    if avg is None:
        return "0.0"
    return f"{float(avg):.1f}"


def _window_bounds(reviews: list[Review]) -> tuple[str, str]:
    if not reviews:
        return "", ""
    dates = sorted(r.submitted_at for r in reviews if r.submitted_at)
    if not dates:
        return "", ""
    start = dates[0][:10]
    end = dates[-1][:10]
    return start, end


def _corpus_avg(reviews: list[Review]) -> float:
    if not reviews:
        return 0.0
    return sum(r.rating for r in reviews) / len(reviews)


def _load_system_prompt() -> str:
    if PROMPT_PATH.is_file():
        return PROMPT_PATH.read_text(encoding="utf-8")
    return (
        "You write Groww's weekly review pulse. Use ONLY facts in the JSON payload. "
        "Do not invent numbers, features, incidents, or quotes. "
        "Return strict JSON with headline, summaries (3), and actions (3)."
    )


def _default_headline(week_id: str, top_themes: list[Theme]) -> str:
    labels = [t.label for t in top_themes[:3]]
    if len(labels) == 3:
        return (
            f"Groww {week_id} review pulse: {labels[0]}, {labels[1]}, "
            f"and {labels[2]} lead user feedback."
        )
    return f"Groww {week_id} weekly review pulse."


def render_pulse_markdown(
    *,
    week_id: str,
    window_start: str,
    window_end: str,
    n_reviews: int,
    avg_rating: float,
    top_themes: list[Theme],
    quotes: list[Quote],
    actions: list[Action],
    tight: bool = False,
    summaries_by_id: dict[str, str] | None = None,
) -> str:
    lines: list[str] = [
        f"# Groww Weekly Review Pulse — {week_id}",
        (
            f"Window: {window_start} → {window_end} · {n_reviews} reviews · "
            f"avg rating {_fmt_avg(avg_rating)}"
        ),
        "",
        "## Top themes",
    ]
    for i, theme in enumerate(top_themes, start=1):
        if summaries_by_id and theme.theme_id in summaries_by_id:
            summary = summaries_by_id[theme.theme_id]
        elif tight:
            summary = format_summary_short(
                theme.theme_id,
                count=theme.count or 0,
                avg_rating=float(theme.avg_rating or 0.0),
            )
        else:
            summary = format_summary(
                theme.theme_id,
                count=theme.count or 0,
                avg_rating=float(theme.avg_rating or 0.0),
            )
        lines.append(
            f"{i}. **{theme.label}** — {summary} "
            f"({theme.count}, {_fmt_avg(theme.avg_rating)}★)"
        )
    lines.extend(["", "## What users said"])
    for q in quotes:
        # Escape nothing — verbatim; wrap in blockquote.
        lines.append(f'> "{q.text}"')
    lines.extend(["", "## Three actions"])
    for i, action in enumerate(actions, start=1):
        lines.append(
            f"{i}. {action.title} — {action.rationale} ({action.owner_hint})"
        )
    lines.append("")
    return "\n".join(lines)


def _top_theme_dicts(
    top_themes: list[Theme],
    *,
    tight: bool,
    summaries_by_id: dict[str, str] | None = None,
) -> list[dict]:
    out: list[dict] = []
    for theme in top_themes:
        if summaries_by_id and theme.theme_id in summaries_by_id:
            summary = summaries_by_id[theme.theme_id]
        elif tight:
            summary = format_summary_short(
                theme.theme_id,
                count=theme.count or 0,
                avg_rating=float(theme.avg_rating or 0.0),
            )
        else:
            summary = format_summary(
                theme.theme_id,
                count=theme.count or 0,
                avg_rating=float(theme.avg_rating or 0.0),
            )
        out.append(
            {
                "theme_id": theme.theme_id,
                "label": theme.label,
                "summary": summary,
                "count": theme.count,
                "avg_rating": theme.avg_rating,
                "severity_score": theme.severity_score,
            }
        )
    return out


def _attempt_llm_compose(
    client: LlmClient,
    payload: dict,
    *,
    max_retries: int = 2,
    extra_instruction: str = "",
) -> tuple[LlmComposeOutput | None, dict | None, str | None]:
    """Call LLM with retry on invalid JSON or grounding failure.

    Returns (output, usage_dict, fallback_reason).
    """
    system_prompt = _load_system_prompt()
    base_user_msg = json.dumps(payload, ensure_ascii=False)
    if extra_instruction:
        base_user_msg = f"{base_user_msg}\n\nAdditional constraint: {extra_instruction}"

    last_reason = "llm_unknown_error"
    last_usage: dict | None = None
    attempts = 1 + max(0, int(max_retries))
    user_msg = base_user_msg

    for attempt in range(attempts):
        try:
            resp: LlmResponse = client.complete(
                system_prompt=system_prompt,
                user_content=user_msg,
            )
            last_usage = resp.usage_dict()
        except LlmClientError as exc:
            last_reason = f"{exc.code}: {exc}"
            logger.warning("llm_compose_error attempt=%d reason=%s", attempt + 1, last_reason)
            return None, last_usage, last_reason

        grounding = check_grounding(resp.content, payload)
        if grounding.ok and grounding.output is not None:
            return grounding.output, last_usage, None

        last_reason = grounding.summary_reason() or "grounding_failed"
        logger.warning(
            "llm_compose_grounding_failed attempt=%d checks=%s",
            attempt + 1,
            grounding.checks_failed,
        )
        user_msg = (
            f"{base_user_msg}\n\n"
            f"Your previous response failed validation ({last_reason}). "
            f"Fix all issues and return valid JSON strictly grounded in the payload."
        )

    return None, last_usage, last_reason


def compose_pulse(
    theme_set: ThemeSet,
    reviews: list[Review],
    *,
    week_id: str | None = None,
    top_n: int = 3,
    n_quotes: int = 3,
    n_actions: int = 3,
    max_words: int = 250,
    max_themes: int = 5,
    window_start: str | None = None,
    window_end: str | None = None,
    compose_mode: Literal["llm", "template"] = "llm",
    llm_client: LlmClient | None = None,
    llm_api_key: str = "",
    llm_model: str = "",
    llm_base_url: str = "",
    llm_temperature: float = 0.2,
    llm_max_output_tokens: int = 400,
    llm_json_mode: bool = True,
    llm_max_retries: int = 2,
    llm_timeout_seconds: float = 30.0,
) -> PulseComposeResult:
    """Build pulse + markdown, validate; one length tighten pass then abort."""
    wid = week_id or theme_set.week_id
    reviews_by_id = {r.review_id: r for r in reviews}
    top = rank_top_themes(theme_set, top_n=top_n)

    ws, we = window_start, window_end
    if not ws or not we:
        auto_s, auto_e = _window_bounds(reviews)
        ws = ws or auto_s
        we = we or auto_e

    # Determine whether to attempt LLM compose or go straight to template fallback.
    active_client: LlmClient | None = None
    fallback_reason: str | None = None

    if compose_mode == "template":
        fallback_reason = "config_template_mode"
    elif llm_client is not None:
        active_client = llm_client
    elif llm_api_key.strip():
        active_client = LlmClient(
            api_key=llm_api_key,
            model=llm_model or None,
            base_url=llm_base_url or None,
            temperature=llm_temperature,
            max_output_tokens=llm_max_output_tokens,
            json_mode=llm_json_mode,
            timeout_seconds=llm_timeout_seconds,
        )
    else:
        fallback_reason = "missing_llm_api_key"

    def _build_template(
        tight: bool,
        *,
        reason: str | None,
        usage: dict | None = None,
    ) -> tuple[Pulse, str]:
        quotes = select_quotes(top, reviews_by_id, n=n_quotes, tight=tight)
        actions = build_actions(top, n=n_actions, tight=tight)
        md = render_pulse_markdown(
            week_id=wid,
            window_start=ws or "",
            window_end=we or "",
            n_reviews=len(reviews),
            avg_rating=_corpus_avg(reviews),
            top_themes=top,
            quotes=quotes,
            actions=actions,
            tight=tight,
        )
        pulse = Pulse(
            week_id=wid,
            title=f"Groww Weekly Review Pulse — {wid}",
            headline=_default_headline(wid, top),
            compose_mode="template_fallback",
            compose_fallback_reason=reason,
            llm_usage=usage,
            top_themes=_top_theme_dicts(top, tight=tight),
            quotes=quotes,
            actions=actions,
            word_count=pulse_body_word_count(md),
            doc_url=None,
        )
        return pulse, md

    def _build_from_llm(
        tight: bool,
        *,
        extra_instruction: str = "",
    ) -> tuple[Pulse, str]:
        assert active_client is not None
        quotes = select_quotes(top, reviews_by_id, n=n_quotes, tight=tight)
        payload = build_compose_payload(
            week_id=wid,
            window_start=ws or "",
            window_end=we or "",
            reviews=reviews,
            top_themes=top,
            quotes=quotes,
        )
        llm_out, usage, err_reason = _attempt_llm_compose(
            active_client,
            payload,
            max_retries=llm_max_retries,
            extra_instruction=extra_instruction,
        )
        if llm_out is None:
            return _build_template(tight=tight, reason=err_reason, usage=usage)

        summaries_by_id = {s.theme_id: s.summary.strip() for s in llm_out.summaries}
        actions = [
            Action(
                title=a.title.strip(),
                rationale=a.rationale.strip(),
                owner_hint=a.owner_hint.strip(),
            )
            for a in llm_out.actions
        ]
        md = render_pulse_markdown(
            week_id=wid,
            window_start=ws or "",
            window_end=we or "",
            n_reviews=len(reviews),
            avg_rating=_corpus_avg(reviews),
            top_themes=top,
            quotes=quotes,
            actions=actions,
            tight=tight,
            summaries_by_id=summaries_by_id,
        )
        pulse = Pulse(
            week_id=wid,
            title=f"Groww Weekly Review Pulse — {wid}",
            headline=llm_out.headline.strip(),
            compose_mode="llm",
            compose_fallback_reason=None,
            llm_usage=usage,
            top_themes=_top_theme_dicts(
                top, tight=tight, summaries_by_id=summaries_by_id
            ),
            quotes=quotes,
            actions=actions,
            word_count=pulse_body_word_count(md),
            doc_url=None,
        )
        return pulse, md

    if active_client is not None:
        pulse, markdown = _build_from_llm(tight=False)
    else:
        pulse, markdown = _build_template(tight=False, reason=fallback_reason)

    result = validate_pulse(
        pulse,
        markdown,
        reviews_by_id=reviews_by_id,
        theme_set=theme_set,
        max_themes=max_themes,
        max_words=max_words,
        n_themes=top_n,
        n_quotes=n_quotes,
        n_actions=n_actions,
        grounding_ok=True,
    )

    tightened = False
    if not result.ok and any(f.gate == "length" for f in result.failures):
        # One tighten pass (P3.7 / EC-P3-20).
        tightened = True
        if active_client is not None and pulse.compose_mode == "llm":
            over_by = max(1, result.word_count - max_words)
            pulse, markdown = _build_from_llm(
                tight=True,
                extra_instruction=(
                    f"The pulse body was {result.word_count} words (limit {max_words}). "
                    f"Cut at least {over_by + 15} words across summaries and action rationales."
                ),
            )
        else:
            pulse, markdown = _build_template(
                tight=True,
                reason=pulse.compose_fallback_reason or fallback_reason,
                usage=pulse.llm_usage,
            )
        result = validate_pulse(
            pulse,
            markdown,
            reviews_by_id=reviews_by_id,
            theme_set=theme_set,
            max_themes=max_themes,
            max_words=max_words,
            n_themes=top_n,
            n_quotes=n_quotes,
            n_actions=n_actions,
            grounding_ok=True,
        )

    if not result.ok:
        primary = result.failures[0]
        code = "pii_in_pulse" if primary.gate == "privacy" else primary.gate
        if len(result.failures) > 1:
            code = "pulse_validation_failed"
        raise PulseValidationError(
            code,
            primary.message,
            details={
                "failures": [
                    {"gate": f.gate, "message": f.message, **f.details}
                    for f in result.failures
                ],
                "word_count": result.word_count,
                "tightened": tightened,
            },
            failures=result.failures,
        )

    return PulseComposeResult(
        pulse=pulse,
        markdown=markdown,
        top_themes=top,
        validation=result,
        tightened=tightened,
    )


def write_pulse_artifacts(
    result: PulseComposeResult,
    *,
    runs_dir: Path | str,
    week_id: str | None = None,
) -> tuple[Path, Path]:
    wid = week_id or result.pulse.week_id
    out_dir = Path(runs_dir) / wid
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "pulse.json"
    md_path = out_dir / "pulse.md"
    json_path.write_text(
        result.pulse.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    md_path.write_text(result.markdown, encoding="utf-8")
    return json_path, md_path
