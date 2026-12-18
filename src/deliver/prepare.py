"""Write MCP tool-call contracts + manifest for the Cursor agent. No Google API calls."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from src.config import Settings
from src.deliver.docs_payload import DocsPayload, build_docs_payload, doc_url_for
from src.deliver.errors import DeliverError
from src.deliver.gmail_payload import GmailPayload, build_gmail_payload
from src.privacy import scan_text_for_pii

DOCS_TOOL = "append_to_google_doc"
GMAIL_TOOL = "send_email"

# Fields the agent fills after MCP calls; re-running deliver must not wipe them.
AGENT_MANIFEST_FIELDS = ("doc_appended_at", "email_dry_run", "email_message_id", "email_sent_at")


@dataclass
class DeliveryArtifacts:
    week_id: str
    docs: DocsPayload
    gmail: GmailPayload
    doc_url: str
    docs_path: Path
    gmail_path: Path
    manifest_path: Path


def _assert_no_pii(text: str, where: str) -> None:
    result = scan_text_for_pii(text)
    if not result.clean:
        raise DeliverError(
            "pii_in_delivery",
            f"PII detected in {where}; refuse delivery. Rules fired: {', '.join(result.rules)}.",
            details={"where": where, "rules": result.rules},
        )


def _write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _tool_call(server: str, url: str, tool: str, arguments: dict) -> dict:
    return {"mcp_server": server, "mcp_url": url, "tool": tool, "arguments": arguments}


def _merge_manifest(path: Path, updates: dict) -> dict:
    existing: dict = {}
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8")) or {}
        except json.JSONDecodeError:
            existing = {}
    merged = {**existing, **updates}
    for key in AGENT_MANIFEST_FIELDS:
        merged.setdefault(key, None)
    return merged


def prepare_delivery(
    settings: Settings,
    week_id: str,
    runs_dir: Path | str = Path("data/runs"),
) -> DeliveryArtifacts:
    run_dir = Path(runs_dir) / week_id
    pulse_md_path = run_dir / "pulse.md"
    pulse_json_path = run_dir / "pulse.json"

    if (run_dir / "errors.json").is_file():
        raise DeliverError(
            "run_failed",
            f"{run_dir / 'errors.json'} exists; fix the run before delivering.",
        )
    if not pulse_md_path.is_file() or not pulse_json_path.is_file():
        raise DeliverError(
            "missing_pulse",
            f"No pulse for {week_id} in {run_dir}. Run `python -m src.pipeline run` first.",
        )

    pulse_md = pulse_md_path.read_text(encoding="utf-8")
    pulse = json.loads(pulse_json_path.read_text(encoding="utf-8"))
    _assert_no_pii(pulse_md, "pulse.md")

    docs = build_docs_payload(
        week_id=week_id,
        pulse_markdown=pulse_md,
        document=settings.docs.document,
        heading_prefix=settings.docs.heading_prefix,
        add_timestamp=settings.docs.add_timestamp,
        separator=settings.docs.separator,
    )
    doc_url = doc_url_for(docs.document)

    # Scan the body without the Doc link: Doc IDs are not reviewer PII.
    body_args = dict(
        week_id=week_id,
        email_to=settings.email.to,
        subject_prefix=settings.email.subject_prefix,
        headline=pulse.get("headline", ""),
        top_themes=pulse.get("top_themes", []),
        pulse_markdown=pulse_md,
    )
    _assert_no_pii(build_gmail_payload(**body_args, doc_url=None).body, "email body")
    gmail = build_gmail_payload(**body_args, doc_url=doc_url)

    server, url = settings.mcp.server_name, settings.mcp.url
    docs_path = _write_json(
        run_dir / "deliver_docs.json",
        _tool_call(server, url, DOCS_TOOL, docs.model_dump()),
    )
    gmail_path = _write_json(
        run_dir / "deliver_gmail.json",
        _tool_call(server, url, GMAIL_TOOL, gmail.model_dump()),
    )

    manifest_path = run_dir / "manifest.json"
    _write_json(
        manifest_path,
        _merge_manifest(
            manifest_path,
            {
                "week_id": week_id,
                "doc_id": docs.document,
                "doc_url": doc_url,
                "doc_heading": docs.heading,
                "email_to": gmail.to,
                "email_subject": gmail.subject,
                "mcp_server": server,
            },
        ),
    )
    return DeliveryArtifacts(
        week_id=week_id,
        docs=docs,
        gmail=gmail,
        doc_url=doc_url,
        docs_path=docs_path,
        gmail_path=gmail_path,
        manifest_path=manifest_path,
    )
