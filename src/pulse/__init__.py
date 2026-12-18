"""Pulse composer: quotes, actions, markdown, validators (fail closed)."""

from src.pulse.actions import ActionBuildError, build_actions
from src.pulse.compose import PulseComposeResult, compose_pulse, write_pulse_artifacts
from src.pulse.compose_payload import build_compose_payload
from src.pulse.grounding import GroundingResult, check_grounding
from src.pulse.quotes import QuoteSelectionError, select_quotes
from src.pulse.validate import (
    ALLOWED_OWNERS,
    GateFailure,
    PulseValidationError,
    ValidationResult,
    assert_pulse_valid,
    is_verbatim_substring,
    pulse_body_word_count,
    validate_pulse,
)

__all__ = [
    "ALLOWED_OWNERS",
    "ActionBuildError",
    "GateFailure",
    "PulseComposeResult",
    "PulseValidationError",
    "QuoteSelectionError",
    "ValidationResult",
    "assert_pulse_valid",
    "build_actions",
    "compose_pulse",
    "is_verbatim_substring",
    "pulse_body_word_count",
    "select_quotes",
    "validate_pulse",
    "write_pulse_artifacts",
]
