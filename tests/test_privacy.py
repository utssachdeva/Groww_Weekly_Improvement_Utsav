"""P2 privacy scrubber + pulse re-scan tests (eval P2-M*)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from src.models import Review
from src.privacy import (
    DEFAULT_REDACTION_TOKEN,
    PrivacyScanError,
    RULE_EMAIL,
    RULE_LONG_ID,
    RULE_PAN,
    RULE_PHONE,
    RULE_URL,
    assert_no_identity_fields,
    assert_pulse_privacy,
    scan_pulse_for_pii,
    scrub_review,
    scrub_review_dict,
    scrub_reviews,
    scrub_text,
)

TOKEN = DEFAULT_REDACTION_TOKEN
FIXED_AT = "2026-12-01T10:00:00Z"
PKG = "com.nextbillion.groww"


def _review(text: str, *, title: str = "", review_id: str = "r1") -> Review:
    return Review(
        review_id=review_id,
        package_id=PKG,
        rating=1,
        title=title,
        text=text,
        submitted_at=FIXED_AT,
        locale="en_IN",
        source="play_public_export",
    )


def test_email_redacted() -> None:
    """P2-M2: email in body → [redacted]."""
    out, flags = scrub_text("Please email me at a@b.com about the issue today.")
    assert "a@b.com" not in out
    assert TOKEN in out
    assert RULE_EMAIL in flags
    assert "Please email me at" in out


def test_phone_redacted() -> None:
    """P2-M3: mobile-like number redacted."""
    out, flags = scrub_text("Call me at 9876543210 regarding stuck KYC upload.")
    assert "9876543210" not in out
    assert TOKEN in out
    assert RULE_PHONE in flags


def test_clean_text_unchanged() -> None:
    """P2-M5: fixture without PII stays identical."""
    text = "SIP 5000 works fine but charts lag for 3 days during market hours."
    out, flags = scrub_text(text)
    assert out == text
    assert flags == []


def test_grammatical_redaction() -> None:
    """P2-S4: Call me at [redacted] — not an empty hole."""
    out, _ = scrub_text("Call me at 9876543210 please about this.")
    assert out == f"Call me at {TOKEN} please about this."


def test_scrub_review_title_and_text() -> None:
    review = _review(
        "Reach me at user@gmail.com for the payout issue please.",
        title="email a.b+x@groww.in now",
    )
    result = scrub_review(review)
    assert "user@gmail.com" not in result.review.text
    assert "a.b+x@groww.in" not in result.review.title
    assert RULE_EMAIL in result.pii_flags
    assert_no_identity_fields(result.review.model_dump())


def test_name_fields_stripped_from_dict() -> None:
    """P2-M4: userName-style keys absent after scrub_review_dict."""
    raw = {
        "review_id": "n1",
        "package_id": PKG,
        "rating": 2,
        "title": "",
        "text": "Withdrawal to bank stayed stuck for three full days again.",
        "submitted_at": FIXED_AT,
        "locale": "en_IN",
        "source": "play_public_export",
        "userName": "Asha",
        "email": "asha@example.com",
    }
    cleaned, flags = scrub_review_dict(raw)
    assert "userName" not in cleaned
    assert "email" not in cleaned
    assert_no_identity_fields(cleaned)
    assert "identity_field" in flags


def test_hindi_english_mixed_keeps_non_pii() -> None:
    """P2-S2 / mixed language: non-PII words kept."""
    text = "App is slow during peak but overall ठीक है for daily trading needs."
    out, flags = scrub_text(text)
    assert out == text
    assert flags == []
    assert "ठीक" in out


def test_hindi_with_email_redacts_email_keeps_rest() -> None:
    text = "कृपया user@gmail.com पर जवाब दें about my stuck withdrawal request."
    out, flags = scrub_text(text)
    assert "user@gmail.com" not in out
    assert "कृपया" in out
    assert "withdrawal" in out
    assert RULE_EMAIL in flags


def test_pan_and_long_id_redacted() -> None:
    """P2-S1: PAN-like and long digit runs redacted; short amounts kept elsewhere."""
    pan_out, pan_flags = scrub_text(
        "My PAN is ABCDE1234F and verification still fails every morning."
    )
    assert "ABCDE1234F" not in pan_out.upper().replace(TOKEN.upper(), "")
    assert "ABCDE1234F" not in pan_out
    assert RULE_PAN in pan_flags

    id_out, id_flags = scrub_text(
        "Account number 123456789012 keeps getting rejected during bank payout."
    )
    assert "123456789012" not in id_out
    assert RULE_LONG_ID in id_flags


def test_amounts_not_over_redacted() -> None:
    """EC-P2-09: SIP 5000 / 3 days / rating untouched by scrubber."""
    text = "SIP 5000 works fine but charts lag for 3 days during market hours."
    out, flags = scrub_text(text)
    assert out == text
    assert "5000" in out
    assert "3 days" in out
    assert flags == []


def test_url_with_email_or_token_redacted() -> None:
    out, flags = scrub_text(
        "Link https://x.example/?email=a@b.com opened a blank page during login."
    )
    assert "a@b.com" not in out
    assert "https://x.example" not in out
    assert TOKEN in out
    assert RULE_URL in flags

    out2, flags2 = scrub_text(
        "Reset https://app.example/reset?token=abc123xyz failed after three tries."
    )
    assert "token=abc123xyz" not in out2
    assert RULE_URL in flags2


def test_scrub_reviews_batch_and_pii_flags() -> None:
    """P2-S3: pii_flags recorded on wrappers."""
    reviews = [
        _review("email me at a@b.com about stuck orders please now.", review_id="a"),
        _review(
            "SIP 5000 works fine but charts lag for 3 days during market hours.",
            review_id="b",
        ),
    ]
    batch = scrub_reviews(reviews)
    assert len(batch.reviews) == 2
    assert batch.stats.scrubbed == 1
    flagged = [r for r in batch.results if r.pii_flags]
    assert len(flagged) == 1
    assert RULE_EMAIL in flagged[0].pii_flags


def test_pulse_rescan_hook_detects_email() -> None:
    """P2-M6: re-scan callable; email in fake pulse.md → pii_in_pulse."""
    clean_md = "# Groww Weekly Review Pulse\n\nNo contact details here at all.\n"
    assert scan_pulse_for_pii(clean_md).clean is True
    assert_pulse_privacy(clean_md)

    dirty = clean_md + "\nContact user@gmail.com for details.\n"
    result = scan_pulse_for_pii(dirty)
    assert result.clean is False
    assert RULE_EMAIL in result.rules

    try:
        assert_pulse_privacy(dirty)
        raised = False
    except PrivacyScanError as exc:
        raised = True
        assert exc.code == "pii_in_pulse"
    assert raised


def test_info_log_has_no_review_bodies(caplog) -> None:
    """P2-M8 / EC-P2-13: info logs counts, not full review text."""
    secret = "UNIQUE_SECRET_PHRASE_xyz987 email me at leak@example.com please now."
    with caplog.at_level(logging.INFO, logger="src.privacy.scrubber"):
        scrub_reviews([_review(secret)])
    joined = " ".join(r.getMessage() for r in caplog.records)
    assert "leak@example.com" not in joined
    assert "UNIQUE_SECRET_PHRASE" not in joined
    assert "privacy scrubbed=" in joined or "scrubbed=" in joined


def test_empty_after_total_redaction_keeps_token() -> None:
    """EC-P2-12: text that was only an email → keep [redacted]; no crash."""
    batch = scrub_reviews([_review("user@gmail.com")])
    assert len(batch.reviews) == 1
    assert batch.reviews[0].text == TOKEN


def test_write_privacy_audit_sidecar(tmp_path) -> None:
    """P2-S3: flags persisted under data/runs/{week_id}/privacy.json (no bodies)."""
    from src.privacy import write_privacy_audit

    batch = scrub_reviews(
        [
            _review("email me at a@b.com about stuck orders please now.", review_id="a"),
            _review(
                "SIP 5000 works fine but charts lag for 3 days during market hours.",
                review_id="b",
            ),
        ]
    )
    path = write_privacy_audit(batch, "2026-W51", runs_dir=tmp_path)
    assert path == tmp_path / "2026-W51" / "privacy.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["scrubbed"] == 1
    assert payload["kept"] == 2
    assert payload["flags_histogram"].get(RULE_EMAIL) == 1
    assert payload["flagged_reviews"][0]["review_id"] == "a"
    blob = path.read_text(encoding="utf-8")
    assert "a@b.com" not in blob
    assert "SIP 5000" not in blob
