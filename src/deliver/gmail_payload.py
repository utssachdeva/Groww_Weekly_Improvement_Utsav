"""Arguments for the gmail-gdoc-mcp `send_email` tool (dry_run by default)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.deliver.errors import DeliverError

EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}$")
MAX_SUBJECT_CHARS = 250


class GmailPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: list[str] = Field(min_length=1, max_length=20)
    subject: str = Field(min_length=1, max_length=MAX_SUBJECT_CHARS)
    body: str = Field(min_length=1, max_length=50_000)
    body_format: Literal["text", "html"] = "text"
    dry_run: bool = True


def parse_recipients(raw: str) -> list[str]:
    recipients = [r.strip() for r in re.split(r"[,;]", raw or "") if r.strip()]
    if not recipients:
        raise DeliverError(
            "missing_email_to",
            "PULSE_EMAIL_TO is empty. Set it in .env to your own address or alias.",
        )
    bad = [r for r in recipients if not EMAIL_RE.fullmatch(r)]
    if bad:
        raise DeliverError(
            "invalid_email_to",
            f"PULSE_EMAIL_TO has invalid address(es): {', '.join(bad)}",
        )
    return recipients


def email_subject(week_id: str, prefix: str = "Groww Weekly Pulse") -> str:
    return f"{prefix} — {week_id}"


def build_email_body(
    *,
    week_id: str,
    headline: str,
    top_themes: list[dict],
    doc_url: str | None,
    pulse_markdown: str,
) -> str:
    lines: list[str] = []
    if headline.strip():
        lines += [headline.strip(), ""]
    if top_themes:
        lines.append("Top themes this week:")
        for i, theme in enumerate(top_themes[:3], start=1):
            label = theme.get("label") or theme.get("theme_id", "")
            count = theme.get("count")
            suffix = f" ({count} reviews)" if count is not None else ""
            lines.append(f"{i}. {label}{suffix}")
        lines.append("")
    if doc_url:
        lines += [f"Full pulse ({week_id}): {doc_url}", ""]
    else:
        lines += ["Full pulse:", "", pulse_markdown.strip(), ""]
    lines.append("— Groww Review Pulse (automated; review before forwarding)")
    return "\n".join(lines)


def build_gmail_payload(
    *,
    week_id: str,
    email_to: str,
    subject_prefix: str,
    headline: str,
    top_themes: list[dict],
    doc_url: str | None,
    pulse_markdown: str,
) -> GmailPayload:
    return GmailPayload(
        to=parse_recipients(email_to),
        subject=email_subject(week_id, subject_prefix),
        body=build_email_body(
            week_id=week_id,
            headline=headline,
            top_themes=top_themes,
            doc_url=doc_url,
            pulse_markdown=pulse_markdown,
        ),
    )
