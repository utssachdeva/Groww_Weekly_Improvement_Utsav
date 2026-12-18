"""MCP delivery contracts (gmail-gdoc-mcp). Python never calls Google APIs."""

from src.deliver.docs_payload import (
    DocsPayload,
    build_docs_payload,
    doc_heading,
    doc_url_for,
    parse_doc_id,
)
from src.deliver.errors import DeliverError
from src.deliver.gmail_payload import (
    GmailPayload,
    build_email_body,
    build_gmail_payload,
    email_subject,
    parse_recipients,
)
from src.deliver.prepare import (
    DOCS_TOOL,
    GMAIL_TOOL,
    DeliveryArtifacts,
    prepare_delivery,
)

__all__ = [
    "DOCS_TOOL",
    "GMAIL_TOOL",
    "DeliverError",
    "DeliveryArtifacts",
    "DocsPayload",
    "GmailPayload",
    "build_docs_payload",
    "build_email_body",
    "build_gmail_payload",
    "doc_heading",
    "doc_url_for",
    "email_subject",
    "parse_doc_id",
    "parse_recipients",
    "prepare_delivery",
]
