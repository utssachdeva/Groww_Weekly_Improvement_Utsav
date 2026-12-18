"""Second-pass PII scan over pulse.md (and any delivery text) before publish.

Same regex pack as the scrubber. On match: fail closed with ``pii_in_pulse``.
Hook exists in P2 even though pulse compose lands in P3.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.privacy.patterns import (
    EMAIL_RE,
    LONG_ID_RE,
    PAN_RE,
    PHONE_RE,
    RULE_EMAIL,
    RULE_LONG_ID,
    RULE_PAN,
    RULE_PHONE,
    RULE_URL,
    URL_RE,
    url_needs_redaction,
)


class PrivacyScanError(Exception):
    """Raised when pulse/delivery text still contains PII (fail closed)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict | None = None,
    ) -> None:
        self.code = code
        self.details = details or {}
        super().__init__(message)


@dataclass
class PulsePiiHit:
    rule: str
    snippet: str


@dataclass
class PulseScanResult:
    clean: bool
    hits: list[PulsePiiHit] = field(default_factory=list)

    @property
    def rules(self) -> list[str]:
        return list(dict.fromkeys(h.rule for h in self.hits))


def scan_text_for_pii(text: str) -> PulseScanResult:
    """Run the PII regex pack over arbitrary text / markdown."""
    if not text:
        return PulseScanResult(clean=True)

    hits: list[PulsePiiHit] = []

    for match in EMAIL_RE.finditer(text):
        hits.append(PulsePiiHit(rule=RULE_EMAIL, snippet=match.group(0)))

    for match in PHONE_RE.finditer(text):
        hits.append(PulsePiiHit(rule=RULE_PHONE, snippet=match.group(0)))

    for match in PAN_RE.finditer(text):
        hits.append(PulsePiiHit(rule=RULE_PAN, snippet=match.group(0)))

    for match in LONG_ID_RE.finditer(text):
        hits.append(PulsePiiHit(rule=RULE_LONG_ID, snippet=match.group(0)))

    for match in URL_RE.finditer(text):
        url = match.group(0)
        if url_needs_redaction(url):
            hits.append(PulsePiiHit(rule=RULE_URL, snippet=url[:80]))

    return PulseScanResult(clean=len(hits) == 0, hits=hits)


def scan_pulse_for_pii(markdown: str) -> PulseScanResult:
    """Convenience alias for pulse.md bodies (P2-M6 / EC-P2-11)."""
    return scan_text_for_pii(markdown)


def assert_pulse_privacy(markdown: str) -> None:
    """Fail closed with code ``pii_in_pulse`` when the pulse still has PII."""
    result = scan_pulse_for_pii(markdown)
    if result.clean:
        return
    raise PrivacyScanError(
        "pii_in_pulse",
        (
            "PII detected in pulse markdown; refuse delivery. "
            f"Rules fired: {', '.join(result.rules)}."
        ),
        details={
            "rules": result.rules,
            "hit_count": len(result.hits),
            "samples": [h.snippet for h in result.hits[:5]],
        },
    )
