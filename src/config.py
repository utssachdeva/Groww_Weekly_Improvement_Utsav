from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOKBACK_MIN = 8
LOOKBACK_MAX = 12
DEFAULT_CONFIG_PATH = Path("configs/default.yaml")


class LookbackError(ValueError):
    """lookback_weeks is missing, non-integer, or outside 8–12."""


def validate_lookback_weeks(value: Any) -> int:
    """Reject non-integers and values outside 8–12. Do not coerce (e.g. 8.5 → 8)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise LookbackError(
            "lookback_weeks must be an integer between 8 and 12 "
            f"(got {value!r})"
        )
    if value < LOOKBACK_MIN or value > LOOKBACK_MAX:
        raise LookbackError(
            "lookback_weeks must be between "
            f"{LOOKBACK_MIN} and {LOOKBACK_MAX} inclusive (got {value})"
        )
    return value


class AppConfig(BaseModel):
    package_id: str = "com.nextbillion.groww"
    locale: str = "en_IN"
    lookback_weeks: int = 10

    @field_validator("lookback_weeks", mode="before")
    @classmethod
    def _lookback_int_range(cls, value: Any) -> int:
        return validate_lookback_weeks(value)


class IngestConfig(BaseModel):
    mode: Literal["file", "public_client"] = "file"
    raw_glob: str = "data/raw/*.{json,csv}"
    fetch_count: int = 8000
    min_reviews_with_text: int = 20
    min_words: int = 8
    english_only: bool = True


class PrivacyConfig(BaseModel):
    redaction_token: str = "[redacted]"


class ThemeConfig(BaseModel):
    max_themes: int = 5
    top_n_for_pulse: int = 3
    taxonomy_version: str = "groww-v1"
    tie_break_priority: list[str] = Field(
        default_factory=lambda: [
            "support_resolution",
            "trading_reliability",
            "charges_fees",
            "fo_margins",
            "investing_ux",
        ]
    )
    # Legacy knobs (unused on rules-first path; kept for config compatibility).
    chunk_size: int = 80
    temperature: float = 0.2


class PulseConfig(BaseModel):
    max_words: int = 250
    quotes: int = 3
    actions: int = 3
    compose_mode: Literal["llm", "template"] = "llm"


class EmailConfig(BaseModel):
    to: str = ""
    subject_prefix: str = "Groww Weekly Pulse"


class DocsConfig(BaseModel):
    document: str = ""
    heading_prefix: str = "Groww Review Pulse"
    add_timestamp: bool = True
    separator: Literal["none", "newline", "horizontal_rule"] = "horizontal_rule"


class McpConfig(BaseModel):
    server_name: str = "gmail-gdoc-mcp"
    url: str = "https://gmail-gdoc-mcp.vercel.app/mcp"


class LlmConfig(BaseModel):
    provider: str = "groq"
    model: str = "openai/gpt-oss-120b"
    base_url: str = "https://api.groq.com/openai/v1"
    temperature: float = 0.2
    max_output_tokens: int = 2048
    json_mode: bool = True
    max_retries: int = 2
    timeout_seconds: float = 30.0


class EnvSecrets(BaseSettings):
    """API keys and recipient from environment / .env — never committed secrets."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    LLM_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_BASE_URL: str = ""
    PULSE_EMAIL_TO: str = ""
    PULSE_DOC_ID: str = ""


class Settings(BaseModel):
    app: AppConfig = Field(default_factory=AppConfig)
    ingest: IngestConfig = Field(default_factory=IngestConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)
    theme: ThemeConfig = Field(default_factory=ThemeConfig)
    pulse: PulseConfig = Field(default_factory=PulseConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    docs: DocsConfig = Field(default_factory=DocsConfig)
    mcp: McpConfig = Field(default_factory=McpConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    secrets: EnvSecrets = Field(default_factory=EnvSecrets)


def load_settings(config_path: str | Path | None = None) -> Settings:
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Config must be a mapping: {path}")

    settings = Settings.model_validate(raw)
    secrets = EnvSecrets()
    if not secrets.LLM_API_KEY and secrets.GROQ_API_KEY:
        secrets.LLM_API_KEY = secrets.GROQ_API_KEY
    settings.secrets = secrets
    if secrets.PULSE_EMAIL_TO:
        settings.email.to = secrets.PULSE_EMAIL_TO
    if secrets.PULSE_DOC_ID:
        settings.docs.document = secrets.PULSE_DOC_ID
    if secrets.LLM_MODEL:
        settings.llm.model = secrets.LLM_MODEL
    if secrets.LLM_BASE_URL:
        settings.llm.base_url = secrets.LLM_BASE_URL
    return settings
