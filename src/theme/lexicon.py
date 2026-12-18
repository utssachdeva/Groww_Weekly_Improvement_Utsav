"""Keyword/phrase lexicons for the five locked Groww theme ids.

Keywords **are** the classifier (rules-first). Phrase hits weigh more than
single-token hits. Prefer multi-word phrases over short ambiguous tokens.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Phrases first (longer / more specific), then single tokens.
# Weights: phrase >= 2, token = 1 (unless noted).
LEXICONS: dict[str, list[tuple[str, int]]] = {
    "support_resolution": [
        ("customer care", 3),
        ("customer support", 3),
        ("customer service", 3),
        ("no response", 3),
        ("not solved", 3),
        ("issue not solved", 3),
        ("no callback", 3),
        ("helpline", 2),
        ("support", 2),
        ("complaint", 2),
        ("ticket", 2),
        ("chat", 1),
        ("fraud", 2),
        ("scam", 2),
    ],
    "trading_reliability": [
        ("order pad", 3),
        ("market order", 3),
        ("sell button", 3),
        ("not working", 3),
        ("doesn't work", 3),
        ("does not work", 3),
        ("hanging", 2),
        ("laggy", 2),
        ("stuck", 2),
        ("crash", 2),
        ("freeze", 2),
        ("frozen", 2),
        ("glitch", 2),
        ("hang", 2),
        ("lag", 2),
        ("bug", 2),
        ("slow", 1),
        ("order", 1),
    ],
    "charges_fees": [
        ("dp charge", 3),
        ("hidden", 2),
        ("brokerage", 3),
        ("commission", 2),
        ("charges", 2),
        ("charge", 2),
        ("fees", 2),
        ("fee", 2),
        ("amc", 2),
        ("expensive", 2),
        ("costly", 2),
    ],
    "fo_margins": [
        ("square-off", 3),
        ("square off", 3),
        ("f&o", 3),
        ("fno", 3),
        ("futures", 2),
        ("options", 2),
        ("option", 2),
        ("margin", 2),
        ("intraday", 2),
        ("leverage", 2),
        ("scalping", 2),
    ],
    "investing_ux": [
        ("mutual fund", 3),
        ("e-sign", 3),
        ("esign", 2),
        ("aadhaar", 2),
        ("aadhar", 2),
        ("withdrawal", 2),
        ("withdraw", 2),
        ("watchlist", 2),
        ("portfolio", 2),
        ("allotment", 2),
        ("mandate", 2),
        ("demat", 2),
        ("chart", 1),
        ("alert", 1),
        ("sip", 2),
        ("ipo", 2),
        ("upi", 2),
        ("otp", 1),
        ("login", 1),
        ("kyc", 2),
        ("mf", 1),
        ("payout", 2),
    ],
}


@dataclass(frozen=True)
class LexiconHit:
    theme_id: str
    phrase: str
    weight: int
    start: int
    end: int


def _compile_patterns() -> list[tuple[str, str, int, re.Pattern[str]]]:
    """Flatten lexicons into (theme_id, phrase, weight, compiled_re), longest first."""
    compiled: list[tuple[str, str, int, re.Pattern[str]]] = []
    for theme_id, entries in LEXICONS.items():
        for phrase, weight in entries:
            # Word-boundary-ish match; allow & in F&O.
            escaped = re.escape(phrase)
            pat = re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)
            compiled.append((theme_id, phrase, weight, pat))
    # Prefer longer phrases so "customer care" wins over bare later overlaps.
    compiled.sort(key=lambda row: len(row[1]), reverse=True)
    return compiled


_PATTERNS = _compile_patterns()


def score_text(text: str) -> dict[str, int]:
    """Return hit weight totals per theme_id (missing keys = 0)."""
    if not text or not text.strip():
        return {}

    scores: dict[str, int] = {}
    occupied: list[tuple[int, int]] = []

    for theme_id, _phrase, weight, pat in _PATTERNS:
        for match in pat.finditer(text):
            start, end = match.start(), match.end()
            if any(start < o_end and end > o_start for o_start, o_end in occupied):
                continue
            occupied.append((start, end))
            scores[theme_id] = scores.get(theme_id, 0) + weight
    return scores


def find_hits(text: str) -> list[LexiconHit]:
    """Debug/helper: non-overlapping lexicon hits in text order."""
    if not text:
        return []
    hits: list[LexiconHit] = []
    occupied: list[tuple[int, int]] = []
    for theme_id, phrase, weight, pat in _PATTERNS:
        for match in pat.finditer(text):
            start, end = match.start(), match.end()
            if any(start < o_end and end > o_start for o_start, o_end in occupied):
                continue
            occupied.append((start, end))
            hits.append(
                LexiconHit(
                    theme_id=theme_id,
                    phrase=phrase,
                    weight=weight,
                    start=start,
                    end=end,
                )
            )
    hits.sort(key=lambda h: h.start)
    return hits
