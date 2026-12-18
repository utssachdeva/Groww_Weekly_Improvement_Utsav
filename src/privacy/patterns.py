"""PII regex pack used by the scrubber and pulse re-scan.

Conservative: redact emails, phones, PAN-like IDs, long digit runs, and
URL query params that carry emails/tokens. Prefer keeping short amounts
(e.g. SIP 5000, 3 days) — do not wipe ratings or dates.
"""

from __future__ import annotations

import re

# Rule names attached to ScrubResult.pii_flags / scan hits.
RULE_EMAIL = "email"
RULE_PHONE = "phone"
RULE_PAN = "pan_like"
RULE_LONG_ID = "long_numeric_id"
RULE_URL = "url_token"
RULE_IDENTITY_KEY = "identity_field"

# Email including plus-addressing and multi-label domains (EC-P2-01/02).
EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)

# Indian mobile: optional +91 / 91 / 0, then 10 digits starting 6–9.
# Allows spaces/dashes between digit groups (EC-P2-03).
PHONE_RE = re.compile(
    r"(?<!\d)"
    r"(?:\+?91[\s\-]?|0)?"
    r"[6-9](?:[\s\-]?\d){9}"
    r"(?!\d)"
)

# PAN-like: 5 letters + 4 digits + 1 letter (EC-P2-05).
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)

# Long numeric / account-like (≥12 consecutive digits). Skips shorter amounts.
LONG_ID_RE = re.compile(r"(?<!\d)\d{12,}(?!\d)")

# URLs — scrub query when it contains email= or token-like params; else leave.
URL_RE = re.compile(
    r"https?://[^\s<>\"']+",
    re.IGNORECASE,
)

# Query keys that indicate user tokens / emails in the URL.
_URL_SENSITIVE_QUERY = re.compile(
    r"(?:^|[?&#])(?:email|e-mail|token|access_token|auth|user|uid|id_token)=",
    re.IGNORECASE,
)


def url_needs_redaction(url: str) -> bool:
    """True when URL embeds an email or a sensitive query param."""
    if EMAIL_RE.search(url):
        return True
    # Strip fragment for query inspection
    path_q = url.split("#", 1)[0]
    if "?" not in path_q:
        return False
    query = path_q.split("?", 1)[1]
    return bool(_URL_SENSITIVE_QUERY.search("?" + query))
