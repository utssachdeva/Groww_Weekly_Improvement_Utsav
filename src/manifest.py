"""Per-run manifest (P5.1): timings, counts, histograms, compose metadata, gates.

Counts, ids, and versions only — never review text (XC-08).
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.models import Review, RunManifest, Theme

logger = logging.getLogger(__name__)

RUN_FIELDS = frozenset(RunManifest.model_fields)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rating_histogram(reviews: list[Review]) -> dict[str, int]:
    counts = Counter(r.rating for r in reviews)
    return {str(star): counts.get(star, 0) for star in range(1, 6)}


def theme_rows(themes: list[Theme]) -> list[dict[str, Any]]:
    return [
        {
            "theme_id": t.theme_id,
            "label": t.label,
            "count": t.count,
            "avg_rating": t.avg_rating,
            "severity_score": t.severity_score,
        }
        for t in themes
    ]


def prompt_version(path: Path) -> dict[str, str | None]:
    """Short content hash so a manifest pins the exact compose prompt used."""
    if not path.is_file():
        return {"path": path.as_posix(), "sha256": None}
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return {"path": path.as_posix(), "sha256": digest}


class RunRecorder:
    """Collects observability for one `pipeline run` and writes manifest.json."""

    def __init__(
        self,
        week_id: str,
        *,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.week_id = week_id
        self.started_at = utc_now_iso()
        self._clock = clock
        self._t0 = clock()
        self.status = "ok"
        self.error: dict[str, Any] | None = None
        self.stages: dict[str, dict[str, Any]] = {}
        self.gates: dict[str, dict[str, Any]] = {}
        self.fields: dict[str, Any] = {}

    @contextmanager
    def stage(self, name: str) -> Iterator[dict[str, Any]]:
        """Time a stage; callers add counts to the yielded dict."""
        info: dict[str, Any] = {}
        start = self._clock()
        try:
            yield info
        finally:
            info["duration_ms"] = int(round((self._clock() - start) * 1000))
            self.stages[name] = info
            logger.info(
                "stage=%s %s",
                name,
                " ".join(f"{k}={v}" for k, v in info.items()),
            )

    def gate(self, name: str, passed: bool, **details: Any) -> None:
        self.gates[name] = {"passed": passed, **details}

    def fail(self, stage: str, code: str, message: str) -> None:
        self.status = "failed"
        self.error = {"stage": stage, "code": code, "message": message}

    def set(self, **fields: Any) -> None:
        self.fields.update(fields)

    def build(self) -> RunManifest:
        return RunManifest(
            week_id=self.week_id,
            status=self.status,
            error=self.error,
            started_at=self.started_at,
            finished_at=utc_now_iso(),
            duration_ms=int(round((self._clock() - self._t0) * 1000)),
            stages=self.stages,
            gates=self.gates,
            **self.fields,
        )

    def write(self, runs_dir: Path | str = Path("data/runs")) -> Path:
        """Write manifest.json, keeping delivery fields from `pipeline deliver`."""
        out_dir = Path(runs_dir) / self.week_id
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / "manifest.json"

        delivery: dict[str, Any] = {}
        if path.is_file():
            try:
                existing = json.loads(path.read_text(encoding="utf-8")) or {}
            except json.JSONDecodeError:
                existing = {}
            delivery = {k: v for k, v in existing.items() if k not in RUN_FIELDS}

        data = {**self.build().model_dump(), **delivery}
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return path
