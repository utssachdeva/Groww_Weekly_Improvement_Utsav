"""Minimal OpenAI-compatible HTTP client for the single P3.5 compose call.

- Reads LLM_API_KEY / LLM_MODEL / LLM_BASE_URL from args or environment.
- Supports JSON mode (response_format: json_object).
- Logs token usage at info level; NEVER logs the prompt or payload at info level.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"


class LlmClientError(Exception):
    """Network, auth, HTTP, or response-shape error from the LLM provider."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class LlmResponse:
    content: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0

    def usage_dict(self) -> dict[str, int | str]:
        return {
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }


class LlmClient:
    """Thin stdlib-only chat completions client (zero extra dependencies)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
        json_mode: bool = True,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.api_key = (
            api_key
            if api_key is not None
            else (os.environ.get("LLM_API_KEY") or os.environ.get("GROQ_API_KEY") or "")
        ).strip()
        self.model = (
            (model or os.environ.get("LLM_MODEL", "") or DEFAULT_MODEL).strip()
        )
        self.base_url = (
            (base_url or os.environ.get("LLM_BASE_URL", "") or DEFAULT_BASE_URL)
            .strip()
            .rstrip("/")
        )
        self.temperature = float(temperature)
        self.max_output_tokens = int(max_output_tokens)
        self.json_mode = bool(json_mode)
        self.timeout_seconds = float(timeout_seconds)

    def complete(self, *, system_prompt: str, user_content: str) -> LlmResponse:
        """Send one chat-completion request and return content + token usage."""
        if not self.api_key:
            raise LlmClientError("missing_llm_api_key", "LLM_API_KEY is not set.")

        url = f"{self.base_url}/chat/completions"
        body: dict = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_output_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": "groww-review-pulse/1.0",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            raise LlmClientError(
                "llm_http_error",
                f"LLM HTTP {exc.code}: {exc.reason} {err_body}".strip(),
            ) from exc
        except urllib.error.URLError as exc:
            raise LlmClientError(
                "llm_network_error",
                f"LLM network error: {exc.reason}",
            ) from exc
        except TimeoutError as exc:
            raise LlmClientError("llm_timeout", "LLM request timed out.") from exc
        except Exception as exc:
            raise LlmClientError("llm_error", f"LLM call failed: {exc}") from exc

        try:
            data = json.loads(raw)
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
            input_tokens = int(usage.get("prompt_tokens") or 0)
            output_tokens = int(usage.get("completion_tokens") or 0)
            model_used = str(data.get("model") or self.model)
        except Exception as exc:
            raise LlmClientError(
                "llm_bad_response",
                f"Unexpected LLM response envelope: {exc}",
            ) from exc

        # Log token usage only — never log prompt or payload at info level.
        logger.info(
            "llm_compose_usage model=%s input_tokens=%d output_tokens=%d",
            model_used,
            input_tokens,
            output_tokens,
        )
        return LlmResponse(
            content=str(content or ""),
            model=model_used,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
