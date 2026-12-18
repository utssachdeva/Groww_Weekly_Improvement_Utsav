"""P2 edge-case battery (edgecase.md EC-P2-*)."""

from __future__ import annotations

import inspect
import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ingest import load_raw_file, map_rows
from src.normalize import assert_no_identity_fields, normalize_records
from src.pipeline import _run_stages
from src.privacy import (
    DEFAULT_REDACTION_TOKEN,
    PrivacyScanError,
    RULE_EMAIL,
    RULE_LONG_ID,
    RULE_PAN,
    RULE_PHONE,
    RULE_URL,
    assert_pulse_privacy,
    scan_pulse_for_pii,
    scrub_review,
    scrub_reviews,
    scrub_text,
)
from src.models import Review

EDGE = Path(__file__).resolve().parent / "fixtures" / "edge"
PKG = "com.nextbillion.groww"
TOKEN = DEFAULT_REDACTION_TOKEN
FIXED_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)


def _norm_then_scrub(path: Path):
    adapted = map_rows(load_raw_file(path))
    norm = normalize_records(
        adapted,
        package_id=PKG,
        locale="en_IN",
        lookback_weeks=10,
        now=FIXED_NOW,
        english_only=False,
    )
    return scrub_reviews(norm.reviews)


def test_ec_p2_01_email_in_body() -> None:
    """EC-P2-01: user@gmail.com → [redacted]; no raw email downstream."""
    batch = _norm_then_scrub(EDGE / "pii_email_body.json")
    texts = " ".join(r.text for r in batch.reviews)
    assert "user@gmail.com" not in texts
    assert TOKEN in texts
    assert any(RULE_EMAIL in r.pii_flags for r in batch.results)


def test_ec_p2_02_email_plus_subdomain() -> None:
    """EC-P2-02: a.b+x@groww.in redacted."""
    batch = _norm_then_scrub(EDGE / "pii_email_body.json")
    texts = " ".join(r.text for r in batch.reviews)
    assert "a.b+x@groww.in" not in texts
    assert TOKEN in texts


def test_ec_p2_03_indian_mobile() -> None:
    """EC-P2-03: 9876543210 and +91 98 7654 3210 redacted."""
    batch = _norm_then_scrub(EDGE / "pii_phone_body.json")
    texts = " ".join(r.text for r in batch.reviews)
    assert "9876543210" not in texts
    assert "98 7654 3210" not in texts
    assert "+91" not in texts or TOKEN in texts
    assert any(RULE_PHONE in r.pii_flags for r in batch.results)


def test_ec_p2_04_name_fields_dropped() -> None:
    """EC-P2-04: userName dropped even when text is clean."""
    adapted = map_rows(load_raw_file(EDGE / "pii_fields.json"))
    norm = normalize_records(
        adapted,
        package_id=PKG,
        locale="en_IN",
        lookback_weeks=10,
        now=FIXED_NOW,
    )
    batch = scrub_reviews(norm.reviews)
    assert len(batch.reviews) >= 1
    for review in batch.reviews:
        dump = review.model_dump()
        assert_no_identity_fields(dump)
        assert "userName" not in dump
        assert "Asha" not in dump.values()


def test_ec_p2_05_pan_and_long_ids() -> None:
    """EC-P2-05: PAN / long digit runs redacted; ratings/dates untouched."""
    batch = _norm_then_scrub(EDGE / "pii_pan_ids.json")
    by_id = {r.review_id: r for r in batch.reviews}
    pan = by_id["p2-pan-1"]
    assert "ABCDE1234F" not in pan.text
    assert pan.rating == 1
    assert pan.submitted_at.startswith("2026-12-01")
    assert RULE_PAN in next(r.pii_flags for r in batch.results if r.review.review_id == "p2-pan-1")

    long_id = by_id["p2-id-1"]
    assert "123456789012" not in long_id.text
    assert long_id.rating == 2
    assert RULE_LONG_ID in next(
        r.pii_flags for r in batch.results if r.review.review_id == "p2-id-1"
    )


def test_ec_p2_06_url_email_or_token() -> None:
    """EC-P2-06: URL with email/token query stripped or redacted."""
    batch = _norm_then_scrub(EDGE / "pii_url_token.json")
    texts = " ".join(r.text for r in batch.reviews)
    assert "a@b.com" not in texts
    assert "token=abc123xyz" not in texts
    assert any(RULE_URL in r.pii_flags for r in batch.results)


def test_ec_p2_07_clean_english_unchanged() -> None:
    """EC-P2-07: clean English (amounts ok) unchanged."""
    batch = _norm_then_scrub(EDGE / "pii_clean_mixed.json")
    by_id = {r.review_id: r for r in batch.reviews}
    clean = by_id["p2-clean-1"]
    assert clean.text == (
        "SIP 5000 works fine but charts lag for 3 days during market hours."
    )
    assert all(not r.pii_flags for r in batch.results if r.review.review_id == "p2-clean-1")


def test_ec_p2_08_pii_plus_hindi() -> None:
    """EC-P2-08: PII gone; Hindi/English rest readable."""
    # Unit-level: avoid english_only dropping mixed rows inconsistently.
    text = "कृपया user@gmail.com पर जवाब दें about my stuck withdrawal request."
    out, flags = scrub_text(text)
    assert "user@gmail.com" not in out
    assert "कृपया" in out
    assert "withdrawal" in out
    assert RULE_EMAIL in flags


def test_ec_p2_09_false_positive_amounts() -> None:
    """EC-P2-09: SIP 5000 / 3 days kept."""
    text = "SIP 5000 works fine but charts lag for 3 days during market hours."
    out, flags = scrub_text(text)
    assert out == text
    assert flags == []


def test_ec_p2_10_scrubber_after_normalize_in_pipeline() -> None:
    """EC-P2-10: pipeline order is normalize → privacy (scrub) before cleaned write."""
    source = inspect.getsource(_run_stages)
    norm_at = source.index("normalize_records(")
    scrub_at = source.index("scrub_reviews(")
    gate_at = source.index("enforce_volume_gate(")
    write_at = source.index("write_cleaned_reviews(")
    privacy_at = source.index("write_privacy_audit(")
    assert norm_at < scrub_at < privacy_at < gate_at < write_at
    # Volume gate and cleaned write must use scrubbed reviews, not pre-scrub.
    assert "scrub.reviews" in source
    assert "write_cleaned_reviews(scrub.reviews" in source


def test_ec_p2_11_pulse_rescan_blocks() -> None:
    """EC-P2-11: injected email in fake pulse.md → pii_in_pulse."""
    fake = (
        "# Groww Weekly Review Pulse — 2026-W51\n"
        "Window: 2026-10-01 → 2026-12-15 · 20 reviews · avg rating 3.1\n\n"
        "## What users said\n"
        '> "Email me at user@gmail.com please"\n'
    )
    result = scan_pulse_for_pii(fake)
    assert result.clean is False
    with pytest.raises(PrivacyScanError) as exc:
        assert_pulse_privacy(fake)
    assert exc.value.code == "pii_in_pulse"


def test_ec_p2_12_email_only_text() -> None:
    """EC-P2-12: text was only an email → keep [redacted]; no crash."""
    review = Review(
        review_id="only-email",
        package_id=PKG,
        rating=1,
        title="",
        text="user@gmail.com",
        submitted_at="2026-12-01T10:00:00Z",
        locale="en_IN",
        source="play_public_export",
    )
    batch = scrub_reviews([review])
    assert len(batch.reviews) == 1
    assert batch.reviews[0].text == TOKEN


def test_ec_p2_13_info_log_no_bodies(caplog) -> None:
    """EC-P2-13: info log must not include full scrubbed review bodies."""
    marker = "NEVER_LOG_THIS_BODY_phrase_9911"
    review = Review(
        review_id="log-1",
        package_id=PKG,
        rating=1,
        title="",
        text=f"{marker} please email leak@example.com about the issue today.",
        submitted_at="2026-12-01T10:00:00Z",
        locale="en_IN",
        source="play_public_export",
    )
    with caplog.at_level(logging.INFO, logger="src.privacy.scrubber"):
        scrub_reviews([review])
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert marker not in messages
    assert "leak@example.com" not in messages
