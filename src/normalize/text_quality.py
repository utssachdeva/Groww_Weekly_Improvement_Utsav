"""Text-quality filters for normalize: emoji strip, min words, English-only."""

from __future__ import annotations

import re

# Broad emoji / pictograph ranges + VS16 + ZWJ (stdlib; no scrape of review HTML).
_EMOJI_RE = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002700-\U000027BF"  # dingbats
    "\U00002600-\U000026FF"  # misc symbols
    "\U00002B00-\U00002BFF"  # arrows / stars (e.g. ⭐)
    "\U0000231A-\U0000231B"
    "\U000023E9-\U000023F3"
    "\U000023F8-\U000023FA"
    "\U000025AA-\U000025AB"
    "\U000025FB-\U000025FE"
    "\U0000FE0F"  # variation selector-16
    "\U0000200D"  # zero-width joiner
    "\U0000200B-\U0000200F"  # zero-width / directional
    "]+",
    flags=re.UNICODE,
)
_MULTI_SPACE_RE = re.compile(r"\s+")


def strip_emojis(text: str) -> str:
    """Remove emoji / pictograph characters; collapse leftover whitespace."""
    cleaned = _EMOJI_RE.sub(" ", text)
    return _MULTI_SPACE_RE.sub(" ", cleaned).strip()


def count_words(text: str) -> int:
    """Whitespace-separated word count (after emoji strip / trim)."""
    stripped = text.strip()
    if not stripped:
        return 0
    return len(stripped.split())


def is_english(text: str) -> bool:
    """True only when an offline detector classifies the text as English.

    Ambiguous / failed detection → False (fail closed). Does not use an LLM.
    """
    cleaned = text.strip()
    if not cleaned:
        return False
    try:
        from langdetect import LangDetectException, detect
        from langdetect import DetectorFactory

        # Deterministic for tests / CI.
        DetectorFactory.seed = 0
        return detect(cleaned) == "en"
    except Exception:
        # ImportError, LangDetectException, or unexpected detector failure.
        return False
