"""P4 delivery payloads for gmail-gdoc-mcp (append_to_google_doc + send_email)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.config import Settings
from src.deliver import (
    DOCS_TOOL,
    GMAIL_TOOL,
    DeliverError,
    build_docs_payload,
    build_gmail_payload,
    parse_doc_id,
    prepare_delivery,
)
from tests.conftest import invoke

ROOT = Path(__file__).resolve().parents[1]
DOC_ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-xy"
WEEK = "2026-W51"

PULSE_MD = (
    f"# Groww Weekly Review Pulse — {WEEK}\n"
    "Window: 2026-10-12 → 2026-12-21 · 100 reviews · avg rating 3.0\n\n"
    "## Top themes\n1. **Support** — slow replies.\n\n"
    '## What users said\n> "support never replied to my ticket"\n'
)
PULSE_JSON = {
    "week_id": WEEK,
    "title": f"Groww Weekly Review Pulse — {WEEK}",
    "headline": "Support delays dominate this week.",
    "top_themes": [
        {"theme_id": "support_resolution", "label": "Support & resolution failures", "count": 148},
        {"theme_id": "investing_ux", "label": "Investing UX", "count": 671},
        {"theme_id": "trading_reliability", "label": "App & trading reliability", "count": 86},
    ],
}


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for var in ("PULSE_EMAIL_TO", "PULSE_DOC_ID"):
        monkeypatch.delenv(var, raising=False)


def _write_run(tmp_path: Path, md: str = PULSE_MD, pulse: dict | None = None) -> Path:
    run_dir = tmp_path / "data" / "runs" / WEEK
    run_dir.mkdir(parents=True)
    (run_dir / "pulse.md").write_text(md, encoding="utf-8")
    (run_dir / "pulse.json").write_text(json.dumps(pulse or PULSE_JSON), encoding="utf-8")
    return run_dir


def _settings(email_to: str = "me@example.com", document: str = DOC_ID) -> Settings:
    settings = Settings()
    settings.email.to = email_to
    settings.docs.document = document
    return settings


def test_parse_doc_id_accepts_url_and_bare_id() -> None:
    assert parse_doc_id(DOC_ID) == DOC_ID
    assert parse_doc_id(f"https://docs.google.com/document/d/{DOC_ID}/edit#heading=h.1") == DOC_ID


@pytest.mark.parametrize("bad", ["", "   ", "not a doc", "https://example.com/x"])
def test_parse_doc_id_rejects_blank_or_junk(bad: str) -> None:
    with pytest.raises(DeliverError) as exc:
        parse_doc_id(bad)
    assert exc.value.code in {"missing_doc_id", "invalid_doc_id"}


def test_docs_payload_shape() -> None:
    payload = build_docs_payload(week_id=WEEK, pulse_markdown=PULSE_MD, document=DOC_ID)
    data = payload.model_dump()
    assert data["document"] == DOC_ID
    assert data["heading"] == f"Groww Review Pulse — {WEEK}"
    assert data["add_timestamp"] is True
    assert data["separator"] == "horizontal_rule"
    assert data["dry_run"] is False
    # Clean plain-text formatting: no raw markdown symbols or duplicate H1
    assert "# " not in data["content"]
    assert "## " not in data["content"]
    assert "**" not in data["content"]
    assert "TOP THEMES" in data["content"]
    assert '  • "support never replied to my ticket"' in data["content"]


def test_gmail_payload_shape_dry_run_default() -> None:
    payload = build_gmail_payload(
        week_id=WEEK,
        email_to="me@example.com",
        subject_prefix="Groww Weekly Pulse",
        headline=PULSE_JSON["headline"],
        top_themes=PULSE_JSON["top_themes"],
        doc_url="https://docs.google.com/document/d/x/edit",
        pulse_markdown=PULSE_MD,
    )
    assert payload.to == ["me@example.com"]
    assert payload.subject == f"Groww Weekly Pulse — {WEEK}"
    assert payload.dry_run is True
    assert payload.body_format == "text"
    assert payload.body.startswith(PULSE_JSON["headline"])
    assert "1. Support & resolution failures (148 reviews)" in payload.body
    assert "https://docs.google.com/document/d/x/edit" in payload.body


def test_ec_p4_10_body_has_full_pulse_when_no_doc_url() -> None:
    payload = build_gmail_payload(
        week_id=WEEK,
        email_to="me@example.com",
        subject_prefix="Groww Weekly Pulse",
        headline="",
        top_themes=[],
        doc_url=None,
        pulse_markdown=PULSE_MD,
    )
    assert "support never replied to my ticket" in payload.body


@pytest.mark.parametrize("email_to", ["", "  "])
def test_ec_p4_03_empty_email_to_refused(email_to: str) -> None:
    with pytest.raises(DeliverError) as exc:
        build_gmail_payload(
            week_id=WEEK,
            email_to=email_to,
            subject_prefix="p",
            headline="h",
            top_themes=[],
            doc_url=None,
            pulse_markdown=PULSE_MD,
        )
    assert exc.value.code == "missing_email_to"


def test_ec_p4_04_invalid_email_to_refused() -> None:
    with pytest.raises(DeliverError) as exc:
        build_gmail_payload(
            week_id=WEEK,
            email_to="not-an-email",
            subject_prefix="p",
            headline="h",
            top_themes=[],
            doc_url=None,
            pulse_markdown=PULSE_MD,
        )
    assert exc.value.code == "invalid_email_to"


def test_prepare_delivery_writes_tool_contracts_and_manifest(tmp_path: Path) -> None:
    run_dir = _write_run(tmp_path)
    artifacts = prepare_delivery(_settings(), WEEK)

    docs = json.loads((run_dir / "deliver_docs.json").read_text(encoding="utf-8"))
    gmail = json.loads((run_dir / "deliver_gmail.json").read_text(encoding="utf-8"))
    assert docs["tool"] == DOCS_TOOL and docs["mcp_server"] == "gmail-gdoc-mcp"
    assert "TOP THEMES" in docs["arguments"]["content"]
    assert "**" not in docs["arguments"]["content"]
    assert gmail["tool"] == GMAIL_TOOL
    assert gmail["arguments"]["dry_run"] is True
    assert artifacts.doc_url in gmail["arguments"]["body"]

    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["doc_id"] == DOC_ID
    assert manifest["doc_url"] == f"https://docs.google.com/document/d/{DOC_ID}/edit"
    assert manifest["email_to"] == ["me@example.com"]
    assert manifest["email_message_id"] is None


def test_ec_p4_05_rerun_keeps_agent_filled_manifest_fields(tmp_path: Path) -> None:
    run_dir = _write_run(tmp_path)
    prepare_delivery(_settings(), WEEK)
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["email_message_id"] = "msg-123"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    prepare_delivery(_settings(), WEEK)
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["email_message_id"] == "msg-123"


def test_prepare_refuses_missing_doc_id(tmp_path: Path) -> None:
    run_dir = _write_run(tmp_path)
    with pytest.raises(DeliverError) as exc:
        prepare_delivery(_settings(document=""), WEEK)
    assert exc.value.code == "missing_doc_id"
    assert not (run_dir / "deliver_docs.json").exists()


def test_prepare_refuses_failed_run(tmp_path: Path) -> None:
    run_dir = _write_run(tmp_path)
    (run_dir / "errors.json").write_text("{}", encoding="utf-8")
    with pytest.raises(DeliverError) as exc:
        prepare_delivery(_settings(), WEEK)
    assert exc.value.code == "run_failed"


def test_prepare_refuses_missing_pulse(tmp_path: Path) -> None:
    with pytest.raises(DeliverError) as exc:
        prepare_delivery(_settings(), WEEK)
    assert exc.value.code == "missing_pulse"


def test_ec_p4_09_pii_in_pulse_blocks_delivery(tmp_path: Path) -> None:
    _write_run(tmp_path, md=PULSE_MD + "> contact reviewer@gmail.com\n")
    with pytest.raises(DeliverError) as exc:
        prepare_delivery(_settings(), WEEK)
    assert exc.value.code == "pii_in_delivery"


def test_ec_p4_12_no_google_client_in_requirements() -> None:
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for banned in ("google-api-python-client", "google-auth", "oauthlib", "gspread"):
        assert banned not in reqs


def test_ec_p4_12_no_google_imports_in_deliver() -> None:
    for path in (ROOT / "src" / "deliver").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "googleapiclient" not in text
        assert "google.oauth2" not in text
        assert "smtplib" not in text


def test_cli_deliver_writes_payloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, default_config_path: Path
) -> None:
    _write_run(tmp_path)
    monkeypatch.setenv("PULSE_EMAIL_TO", "me@example.com")
    monkeypatch.setenv("PULSE_DOC_ID", DOC_ID)
    code, out, err = invoke(
        ["deliver", "--config", str(default_config_path), "--week", WEEK]
    )
    assert code == 0, err
    assert "deliver_docs=" in out and "deliver_gmail=" in out
    assert "docs/mcp-delivery.md" in out


def test_ec_p4_11_cli_deliver_fails_cleanly_without_email(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, default_config_path: Path
) -> None:
    run_dir = _write_run(tmp_path)
    monkeypatch.setenv("PULSE_DOC_ID", DOC_ID)
    code, _out, err = invoke(
        ["deliver", "--config", str(default_config_path), "--week", WEEK]
    )
    assert code == 1
    assert "missing_email_to" in err
    assert (run_dir / "pulse.md").is_file()
    assert not (run_dir / "deliver_gmail.json").exists()
