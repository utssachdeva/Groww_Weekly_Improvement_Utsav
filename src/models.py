from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

IDENTITY_FIELDS = frozenset(
    {
        "userName",
        "user_name",
        "username",
        "author",
        "author_name",
        "reviewer",
        "reviewer_name",
        "userImage",
        "user_image",
        "avatar",
        "avatar_url",
        "email",
        "account_id",
        "accountId",
        "google_account_id",
        "device_id",
        "deviceId",
        "ip",
        "ip_address",
    }
)


class Review(BaseModel):
    """Canonical review after normalize + privacy. No reviewer identity fields."""

    model_config = ConfigDict(extra="ignore")

    review_id: str
    package_id: str
    rating: int = Field(ge=1, le=5)
    title: str = ""
    text: str
    submitted_at: str
    locale: str
    source: str


class Theme(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_id: str
    label: str
    review_ids: list[str] = Field(default_factory=list)
    count: int = 0
    avg_rating: float | None = None
    severity_score: float | None = None


class ThemeSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_id: str
    themes: list[Theme] = Field(default_factory=list)


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    theme_id: str
    rating: int = Field(ge=1, le=5)
    review_id: str


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    rationale: str
    # Validator enforces Product | Support | Growth; keep str so bad fixtures fail at gate.
    owner_hint: str


class Pulse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_id: str
    title: str
    headline: str = ""
    compose_mode: Literal["llm", "template_fallback"] = "template_fallback"
    compose_fallback_reason: str | None = None
    llm_usage: dict | None = None
    top_themes: list[dict] = Field(default_factory=list)
    quotes: list[Quote] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    word_count: int = 0
    doc_url: str | None = None


class RunManifest(BaseModel):
    """Per-run observability record at data/runs/{week_id}/manifest.json.

    Counts, ids, and metadata only — never review text. Delivery fields
    (doc_url, email_message_id, ...) are added by `pipeline deliver` / the agent.
    """

    model_config = ConfigDict(extra="allow")

    week_id: str
    status: Literal["ok", "failed"] = "ok"
    error: dict | None = None
    started_at: str
    finished_at: str
    duration_ms: int = 0
    config: dict = Field(default_factory=dict)
    ingest: dict = Field(default_factory=dict)
    counts: dict = Field(default_factory=dict)
    normalize_drops: dict = Field(default_factory=dict)
    privacy_flags: dict = Field(default_factory=dict)
    rating_histogram: dict = Field(default_factory=dict)
    taxonomy_version: str | None = None
    themes: list[dict] = Field(default_factory=list)
    top_theme_ids: list[str] = Field(default_factory=list)
    compose: dict | None = None
    gates: dict = Field(default_factory=dict)
    stages: dict = Field(default_factory=dict)
    artifacts: dict = Field(default_factory=dict)


class PipelineError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: dict | None = None
