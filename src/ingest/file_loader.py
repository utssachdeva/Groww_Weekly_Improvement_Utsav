"""Path A file ingest: load public JSON/CSV dumps under data/raw/.

Compliance: public exports / public clients only. Never login scrape,
cookies-from-browser, Play Console private APIs, or HTML scrape workarounds.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.ingest.adapters import SOURCE_PLAY_PUBLIC_EXPORT, map_rows

SUPPORTED_SUFFIXES = frozenset({".json", ".csv"})
BRACE_RE = re.compile(r"\{([^}]+)\}")
SIDECAR_SUFFIX = ".ingest.json"


class IngestError(Exception):
    """Base error for file ingest failures."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


class EmptyIngestError(IngestError):
    def __init__(self, message: str = "No review records found in raw dumps") -> None:
        super().__init__("empty_ingest", message)


class UnsupportedFormatError(IngestError):
    def __init__(self, path: Path) -> None:
        super().__init__(
            "unsupported_format",
            f"Unsupported raw file type (expected .json or .csv): {path}",
        )


class ParseError(IngestError):
    def __init__(self, path: Path, detail: str) -> None:
        super().__init__(
            "parse_error",
            f"Failed to parse {path}: {detail}",
        )


@dataclass
class IngestFileMeta:
    original_filename: str
    path: str
    ingested_at: str
    source: str = SOURCE_PLAY_PUBLIC_EXPORT
    record_count: int = 0
    sidecar_path: str | None = None


@dataclass
class IngestResult:
    records: list[dict[str, Any]] = field(default_factory=list)
    files: list[IngestFileMeta] = field(default_factory=list)


def expand_brace_pattern(pattern: str) -> list[str]:
    """Expand a single `{a,b}` brace group (used by ingest.raw_glob)."""
    match = BRACE_RE.search(pattern)
    if not match:
        return [pattern]
    start, end = match.span()
    return [
        pattern[:start] + part.strip() + pattern[end:]
        for part in match.group(1).split(",")
        if part.strip()
    ]


def expand_raw_glob(pattern: str, *, base_dir: Path | None = None) -> list[Path]:
    """Expand ingest.raw_glob, including brace forms like *.{json,csv}."""
    root = base_dir if base_dir is not None else Path.cwd()
    raw = pattern.replace("\\", "/")
    paths: set[Path] = set()

    for sub in expand_brace_pattern(raw):
        paths.update(_glob_one(sub, root))

    return sorted(
        p
        for p in paths
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    )


def _glob_one(pattern: str, root: Path) -> list[Path]:
    path = Path(pattern)
    if path.is_absolute():
        parent = path.parent
        return list(parent.glob(path.name)) if parent.exists() else []
    return list(root.glob(pattern))


def load_raw_file(path: Path) -> list[dict[str, Any]]:
    """Parse one JSON or CSV dump into a list of row dicts (pre-adapter)."""
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise UnsupportedFormatError(path)

    if suffix == ".json":
        return _load_json(path)
    return _load_csv(path)


def _load_json(path: Path) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ParseError(path, str(exc)) from exc

    if not text.strip():
        return []

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ParseError(path, f"invalid JSON ({exc})") from exc

    if data is None:
        return []
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        for key in ("reviews", "data", "items", "results"):
            nested = data.get(key)
            if isinstance(nested, list):
                rows = nested
                break
        else:
            # Single-object dump
            rows = [data]
    else:
        raise ParseError(path, f"expected JSON array or object, got {type(data).__name__}")

    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ParseError(path, f"row {i} is not an object")
        out.append(row)
    return out


def _load_csv(path: Path) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ParseError(path, str(exc)) from exc

    if not text.strip():
        return []

    try:
        reader = csv.DictReader(text.splitlines())
        if reader.fieldnames is None:
            return []
        return [dict(row) for row in reader]
    except csv.Error as exc:
        raise ParseError(path, f"invalid CSV ({exc})") from exc


def write_ingest_sidecar(
    raw_path: Path,
    *,
    ingested_at: str,
    record_count: int,
    source: str = SOURCE_PLAY_PUBLIC_EXPORT,
) -> Path:
    """Write immutable ingest metadata next to the raw dump (does not alter dump)."""
    sidecar = raw_path.with_name(raw_path.name + SIDECAR_SUFFIX)
    payload = {
        "original_filename": raw_path.name,
        "path": str(raw_path),
        "ingested_at": ingested_at,
        "source": source,
        "record_count": record_count,
    }
    sidecar.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return sidecar


def ingest_files(
    raw_glob: str = "data/raw/*.{json,csv}",
    *,
    base_dir: Path | None = None,
    write_sidecars: bool = True,
    now: datetime | None = None,
) -> IngestResult:
    """Load all matching raw dumps, adapt columns, optionally write sidecars."""
    root = base_dir if base_dir is not None else Path.cwd()
    files = expand_raw_glob(raw_glob, base_dir=root)
    # Skip our own sidecars if someone globs *.json broadly.
    files = [p for p in files if not p.name.endswith(SIDECAR_SUFFIX)]

    if not files:
        raise EmptyIngestError(
            f"No JSON/CSV files matched {raw_glob!r} under {root}. "
            "Drop a public Play Store export into data/raw/."
        )

    ingested_at = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = IngestResult()

    for path in files:
        rows = load_raw_file(path)
        adapted = map_rows(rows)
        sidecar_path: str | None = None
        if write_sidecars:
            sidecar = write_ingest_sidecar(
                path,
                ingested_at=ingested_at,
                record_count=len(adapted),
            )
            sidecar_path = str(sidecar)

        meta = IngestFileMeta(
            original_filename=path.name,
            path=str(path),
            ingested_at=ingested_at,
            source=SOURCE_PLAY_PUBLIC_EXPORT,
            record_count=len(adapted),
            sidecar_path=sidecar_path,
        )
        result.files.append(meta)
        result.records.extend(adapted)

    return result
