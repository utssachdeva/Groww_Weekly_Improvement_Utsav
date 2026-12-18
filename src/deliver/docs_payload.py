"""Arguments for the gmail-gdoc-mcp `append_to_google_doc` tool."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.deliver.errors import DeliverError

DOC_URL_ID_RE = re.compile(r"/document/d/([A-Za-z0-9_-]+)")
DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,}$")
MAX_DOC_CONTENT_CHARS = 100_000


class DocsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: str
    heading: str
    content: str = Field(min_length=1)
    add_timestamp: bool = True
    separator: Literal["none", "newline", "horizontal_rule"] = "horizontal_rule"
    dry_run: bool = False


def parse_doc_id(document: str) -> str:
    """Accept a bare Doc ID or a docs.google.com URL; return the Doc ID."""
    value = (document or "").strip()
    if not value:
        raise DeliverError(
            "missing_doc_id",
            "PULSE_DOC_ID is empty. Set it in .env to the target Google Doc ID or URL.",
        )
    match = DOC_URL_ID_RE.search(value)
    if match:
        return match.group(1)
    if DOC_ID_RE.fullmatch(value):
        return value
    raise DeliverError(
        "invalid_doc_id",
        f"PULSE_DOC_ID {value!r} is not a Google Doc ID or Docs URL.",
    )


def doc_url_for(doc_id: str) -> str:
    return f"https://docs.google.com/document/d/{doc_id}/edit"


def doc_heading(week_id: str, prefix: str = "Groww Review Pulse") -> str:
    return f"{prefix} — {week_id}"


def format_pulse_for_doc(pulse_markdown: str) -> str:
    """Convert pulse.md into clean, scannable plain text for Google Docs."""
    lines = (pulse_markdown or "").strip().splitlines()
    out: list[str] = []

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        # Drop duplicate H1 title; append_to_google_doc renders `heading` as Heading 2.
        if line.startswith("# ") and not line.startswith("## "):
            continue
        if line.startswith("## "):
            section = line[3:].strip().upper()
            if out:
                out.append("")
            out.append(section)
            out.append("-" * len(section))
            continue
        if line.startswith("> "):
            quote = line[2:].strip()
            out.append(f"  • {quote}")
            continue
        # Strip inline markdown bold markers.
        clean = line.replace("**", "")
        out.append(clean)

    return "\n".join(out).strip()


def build_docs_payload(
    *,
    week_id: str,
    pulse_markdown: str,
    document: str,
    heading_prefix: str = "Groww Review Pulse",
    add_timestamp: bool = True,
    separator: Literal["none", "newline", "horizontal_rule"] = "horizontal_rule",
) -> DocsPayload:
    doc_id = parse_doc_id(document)
    content = format_pulse_for_doc(pulse_markdown)
    if not content:
        raise DeliverError("empty_pulse", f"pulse.md for {week_id} is empty.")
    if len(content) > MAX_DOC_CONTENT_CHARS:
        raise DeliverError(
            "pulse_too_long",
            f"pulse.md is {len(content)} chars; append_to_google_doc allows "
            f"{MAX_DOC_CONTENT_CHARS}.",
        )
    return DocsPayload(
        document=doc_id,
        heading=doc_heading(week_id, heading_prefix),
        content=content,
        add_timestamp=add_timestamp,
        separator=separator,
    )
