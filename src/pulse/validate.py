"""Pulse / theme gates — fail closed (P3.7 / eval P3c / edgecase EC-P3-*).

Word-count lock: count words in the pulse body **including** section headings
and quotes, **excluding** the H1 title and the one-line window/metadata line.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.models import Action, Pulse, Quote, Review, ThemeSet
from src.privacy.scan import PrivacyScanError, assert_pulse_privacy, scan_pulse_for_pii
from src.theme.taxonomy import ALLOWED_OWNER_HINTS

ALLOWED_OWNERS = ALLOWED_OWNER_HINTS


class PulseValidationError(Exception):
    """One or more pulse gates failed."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict | None = None,
        failures: list["GateFailure"] | None = None,
    ) -> None:
        self.code = code
        self.details = details or {}
        self.failures = failures or []
        super().__init__(message)


@dataclass
class GateFailure:
    gate: str
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ValidationResult:
    ok: bool
    failures: list[GateFailure] = field(default_factory=list)
    word_count: int = 0

    @property
    def codes(self) -> list[str]:
        return [f.gate for f in self.failures]


def pulse_body_word_count(markdown: str) -> int:
    """Locked word-count rule (EC-P3-21).

    Includes section headings and quotes; excludes H1 and the Window/metadata line.
    """
    if not markdown:
        return 0

    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    body_lines: list[str] = []
    past_header = False

    for line in lines:
        stripped = line.strip()
        if not past_header:
            if stripped.startswith("# ") and not stripped.startswith("## "):
                continue  # H1 title
            if stripped.lower().startswith("window:"):
                continue  # metadata line
            if stripped == "":
                continue  # leading blanks after header
            past_header = True
        body_lines.append(line)

    body = "\n".join(body_lines).strip()
    if not body:
        return 0
    return len(body.split())


def is_verbatim_substring(quote: str, review_text: str) -> bool:
    """True iff quote is a contiguous substring of the cited review text."""
    if not quote:
        return False
    if review_text is None:
        return False
    return quote in review_text


def validate_theme_cap(
    theme_set: ThemeSet,
    *,
    max_themes: int = 5,
) -> GateFailure | None:
    n = len(theme_set.themes)
    if n > max_themes:
        return GateFailure(
            gate="theme_cap",
            message=f"Theme count {n} exceeds max_themes={max_themes}.",
            details={"count": n, "max_themes": max_themes},
        )
    return None


def validate_pulse_shape(
    pulse: Pulse,
    *,
    n_themes: int = 3,
    n_quotes: int = 3,
    n_actions: int = 3,
) -> list[GateFailure]:
    failures: list[GateFailure] = []
    if len(pulse.top_themes) != n_themes:
        failures.append(
            GateFailure(
                gate="pulse_shape",
                message=(
                    f"Expected {n_themes} top_themes; got {len(pulse.top_themes)}."
                ),
                details={"field": "top_themes", "got": len(pulse.top_themes)},
            )
        )
    if len(pulse.quotes) != n_quotes:
        failures.append(
            GateFailure(
                gate="pulse_shape",
                message=f"Expected {n_quotes} quotes; got {len(pulse.quotes)}.",
                details={"field": "quotes", "got": len(pulse.quotes)},
            )
        )
    if len(pulse.actions) != n_actions:
        failures.append(
            GateFailure(
                gate="pulse_shape",
                message=f"Expected {n_actions} actions; got {len(pulse.actions)}.",
                details={"field": "actions", "got": len(pulse.actions)},
            )
        )
    return failures


def validate_verbatim(
    quotes: list[Quote],
    reviews_by_id: dict[str, Review],
) -> list[GateFailure]:
    failures: list[GateFailure] = []
    for q in quotes:
        review = reviews_by_id.get(q.review_id)
        if review is None:
            failures.append(
                GateFailure(
                    gate="verbatim",
                    message=f"Quote cites unknown review_id={q.review_id!r}.",
                    details={"review_id": q.review_id},
                )
            )
            continue
        if not is_verbatim_substring(q.text, review.text):
            failures.append(
                GateFailure(
                    gate="verbatim",
                    message=(
                        f"Quote is not a contiguous substring of review "
                        f"{q.review_id!r}."
                    ),
                    details={
                        "review_id": q.review_id,
                        "quote_preview": q.text[:80],
                    },
                )
            )
    return failures


def validate_length(
    markdown: str,
    *,
    max_words: int = 250,
) -> tuple[int, GateFailure | None]:
    count = pulse_body_word_count(markdown)
    if count > max_words:
        return count, GateFailure(
            gate="length",
            message=f"Pulse body word count {count} exceeds max_words={max_words}.",
            details={"word_count": count, "max_words": max_words},
        )
    return count, None


def validate_owners(actions: list[Action]) -> list[GateFailure]:
    failures: list[GateFailure] = []
    for i, action in enumerate(actions):
        hint = (action.owner_hint or "").strip()
        if hint not in ALLOWED_OWNERS:
            failures.append(
                GateFailure(
                    gate="owners",
                    message=(
                        f"Action[{i}] owner_hint={hint!r} not in "
                        f"{sorted(ALLOWED_OWNERS)}."
                    ),
                    details={"index": i, "owner_hint": hint},
                )
            )
    return failures


def validate_privacy(markdown: str) -> GateFailure | None:
    result = scan_pulse_for_pii(markdown)
    if result.clean:
        return None
    return GateFailure(
        gate="privacy",
        message=(
            "PII detected in pulse markdown; refuse delivery. "
            f"Rules fired: {', '.join(result.rules)}."
        ),
        details={
            "rules": result.rules,
            "hit_count": len(result.hits),
            "samples": [h.snippet for h in result.hits[:5]],
        },
    )


def validate_grounding(
    pulse: Pulse,
    *,
    grounding_ok: bool = True,
) -> GateFailure | None:
    """P3.7 grounding gate: LLM output must pass P3.5 grounding, or mode is template_fallback."""
    if pulse.compose_mode == "template_fallback":
        return None
    if pulse.compose_mode == "llm" and grounding_ok:
        return None
    return GateFailure(
        gate="grounding",
        message=(
            f"Compose output failed grounding gate "
            f"(compose_mode={pulse.compose_mode!r}, grounding_ok={grounding_ok})."
        ),
        details={
            "compose_mode": pulse.compose_mode,
            "grounding_ok": grounding_ok,
        },
    )


def validate_pulse(
    pulse: Pulse,
    markdown: str,
    *,
    reviews_by_id: dict[str, Review],
    theme_set: ThemeSet | None = None,
    max_themes: int = 5,
    max_words: int = 250,
    n_themes: int = 3,
    n_quotes: int = 3,
    n_actions: int = 3,
    grounding_ok: bool = True,
) -> ValidationResult:
    """Run all P3.7 gates. Does not raise — caller may raise via assert_pulse_valid."""
    failures: list[GateFailure] = []

    if theme_set is not None:
        cap = validate_theme_cap(theme_set, max_themes=max_themes)
        if cap is not None:
            failures.append(cap)

    failures.extend(
        validate_pulse_shape(
            pulse,
            n_themes=n_themes,
            n_quotes=n_quotes,
            n_actions=n_actions,
        )
    )
    failures.extend(validate_verbatim(pulse.quotes, reviews_by_id))
    word_count, length_fail = validate_length(markdown, max_words=max_words)
    if length_fail is not None:
        failures.append(length_fail)
    failures.extend(validate_owners(pulse.actions))
    privacy_fail = validate_privacy(markdown)
    if privacy_fail is not None:
        failures.append(privacy_fail)
    grounding_fail = validate_grounding(pulse, grounding_ok=grounding_ok)
    if grounding_fail is not None:
        failures.append(grounding_fail)

    # Keep pulse.word_count aligned with locked rule.
    pulse.word_count = word_count
    return ValidationResult(
        ok=len(failures) == 0,
        failures=failures,
        word_count=word_count,
    )


def assert_pulse_valid(
    pulse: Pulse,
    markdown: str,
    *,
    reviews_by_id: dict[str, Review],
    theme_set: ThemeSet | None = None,
    max_themes: int = 5,
    max_words: int = 250,
) -> ValidationResult:
    """Fail closed: raise PulseValidationError on any gate failure."""
    result = validate_pulse(
        pulse,
        markdown,
        reviews_by_id=reviews_by_id,
        theme_set=theme_set,
        max_themes=max_themes,
        max_words=max_words,
    )
    if result.ok:
        # Also raise the privacy helper's typed error when privacy failed alone —
        # already covered above; keep assert_pulse_privacy available for callers.
        return result

    primary = result.failures[0]
    # Map privacy gate to pii_in_pulse for pipeline errors.json consistency.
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
        },
        failures=result.failures,
    )


def assert_themes_and_privacy(
    theme_set: ThemeSet,
    markdown: str,
    *,
    max_themes: int = 5,
) -> None:
    """Convenience for theme_cap + privacy without a full Pulse object."""
    cap = validate_theme_cap(theme_set, max_themes=max_themes)
    if cap is not None:
        raise PulseValidationError(cap.gate, cap.message, details=cap.details)
    try:
        assert_pulse_privacy(markdown)
    except PrivacyScanError as exc:
        raise PulseValidationError(
            exc.code,
            str(exc),
            details=exc.details,
            failures=[
                GateFailure(gate="privacy", message=str(exc), details=exc.details)
            ],
        ) from exc


# Re-export Theme for type checkers / tests that import from validate.
__all__ = [
    "ALLOWED_OWNERS",
    "GateFailure",
    "PulseValidationError",
    "ValidationResult",
    "assert_pulse_valid",
    "assert_themes_and_privacy",
    "is_verbatim_substring",
    "pulse_body_word_count",
    "validate_length",
    "validate_owners",
    "validate_privacy",
    "validate_pulse",
    "validate_pulse_shape",
    "validate_theme_cap",
    "validate_verbatim",
]
