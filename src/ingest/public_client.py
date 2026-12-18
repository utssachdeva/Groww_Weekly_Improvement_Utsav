"""Path B: public Play Store review client (no Google account).

Uses an optional public client library when installed. Never implements
login, cookies-from-browser, Play Console private APIs, or bespoke HTML scrape.

Supported path for this repo is Path A (file export). Path B falls back to
file mode on rate-limit / block / empty / missing library / any fetch error.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.ingest.adapters import map_rows
from src.ingest.file_loader import (
    IngestError,
    IngestFileMeta,
    IngestResult,
    expand_raw_glob,
    ingest_files,
    write_ingest_sidecar,
)

logger = logging.getLogger(__name__)

SOURCE_PLAY_PUBLIC_CLIENT = "play_public_client"
DEFAULT_PACKAGE_ID = "com.nextbillion.groww"
DEFAULT_LOCALE = "en_IN"
FALLBACK_HINT = (
    "Path A (file) is the supported ingest path. "
    "Drop a public Play Store export into data/raw/ "
    "or install google-play-scraper for Path B."
)


class PublicClientError(IngestError):
    """Public client fetch failed and file fallback was not possible."""

    def __init__(self, message: str) -> None:
        super().__init__("public_client_failed", message)


class PublicClientUnavailable(PublicClientError):
    """Optional public client library is not installed."""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or FALLBACK_HINT)


FetchFn = Callable[[str, str, int], list[dict[str, Any]]]


def locale_to_lang_country(locale: str) -> tuple[str, str]:
    """Map app locale (e.g. en_IN) to public client lang/country."""
    parts = locale.replace("-", "_").split("_", 1)
    lang = (parts[0] or "en").lower()
    country = (parts[1] if len(parts) > 1 else "in").lower()
    return lang, country


def fetch_play_reviews(
    package_id: str = DEFAULT_PACKAGE_ID,
    locale: str = DEFAULT_LOCALE,
    count: int = 8000,
) -> list[dict[str, Any]]:
    """Fetch public reviews via google-play-scraper when installed.

    Raises PublicClientUnavailable if the library is missing.
    Raises PublicClientError on empty or transport failures.
    Does not log in, use browser cookies, or call Play Console APIs.

    The library paginates in ~200-review batches up to ``count``. Play Store
    may return fewer than requested for a given lang/country.
    """
    try:
        from google_play_scraper import Sort, reviews  # type: ignore[import-untyped]
    except ImportError as exc:
        raise PublicClientUnavailable(
            "google-play-scraper is not installed. " + FALLBACK_HINT
        ) from exc

    lang, country = locale_to_lang_country(locale)
    try:
        result, _continuation = reviews(
            package_id,
            lang=lang,
            country=country,
            sort=Sort.NEWEST,
            count=max(1, int(count)),
        )
    except Exception as exc:  # library may raise varied network/HTTP errors
        raise PublicClientError(
            f"Public Play client fetch failed ({type(exc).__name__}: {exc}). "
            + FALLBACK_HINT
        ) from exc

    if not result:
        raise PublicClientError(
            "Public Play client returned no reviews (empty/blocked). " + FALLBACK_HINT
        )
    return list(result)


def write_raw_client_dump(
    reviews_payload: list[dict[str, Any]],
    *,
    raw_dir: Path,
    package_id: str,
    locale: str,
    now: datetime | None = None,
) -> Path:
    """Persist full raw client response under data/raw/{timestamp}.json before parse."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    path = raw_dir / f"{stamp}.json"
    envelope = {
        "fetched_at": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "package_id": package_id,
        "locale": locale,
        "source": SOURCE_PLAY_PUBLIC_CLIENT,
        "reviews": reviews_payload,
    }
    path.write_text(json.dumps(envelope, indent=2, default=str) + "\n", encoding="utf-8")
    return path


def _raw_files_exist(raw_glob: str, base_dir: Path) -> bool:
    files = expand_raw_glob(raw_glob, base_dir=base_dir)
    return any(not p.name.endswith(".ingest.json") for p in files)


def _ingest_cached_dump(
    path: Path,
    *,
    now: datetime | None = None,
    write_sidecars: bool = True,
) -> IngestResult:
    """Parse a just-written client dump (reviews key) into adapted records."""
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text)
    rows: list[dict[str, Any]]
    if isinstance(data, dict) and isinstance(data.get("reviews"), list):
        rows = data["reviews"]
    elif isinstance(data, list):
        rows = data
    else:
        raise PublicClientError(f"Unexpected raw client dump shape in {path}")

    adapted = map_rows(rows)
    for row in adapted:
        row["source"] = SOURCE_PLAY_PUBLIC_CLIENT

    ingested_at = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sidecar_path: str | None = None
    if write_sidecars:
        sidecar = write_ingest_sidecar(
            path,
            ingested_at=ingested_at,
            record_count=len(adapted),
            source=SOURCE_PLAY_PUBLIC_CLIENT,
        )
        sidecar_path = str(sidecar)

    meta = IngestFileMeta(
        original_filename=path.name,
        path=str(path),
        ingested_at=ingested_at,
        source=SOURCE_PLAY_PUBLIC_CLIENT,
        record_count=len(adapted),
        sidecar_path=sidecar_path,
    )
    return IngestResult(records=adapted, files=[meta])


def ingest_public_client(
    *,
    package_id: str = DEFAULT_PACKAGE_ID,
    locale: str = DEFAULT_LOCALE,
    raw_dir: Path | str = Path("data/raw"),
    raw_glob: str = "data/raw/*.{json,csv}",
    base_dir: Path | None = None,
    count: int = 8000,
    write_sidecars: bool = True,
    now: datetime | None = None,
    fetch_fn: FetchFn | None = None,
) -> IngestResult:
    """Fetch via public client, cache raw dump, parse; fall back to Path A on failure.

    EC-P1-17 / EC-P1-18: rate-limit, empty, exception, or missing library →
    fall back to file ingest if dumps exist; otherwise fail with a clear message.
    """
    root = base_dir if base_dir is not None else Path.cwd()
    raw_path = Path(raw_dir)
    if not raw_path.is_absolute():
        raw_path = root / raw_path

    fetch = fetch_fn or fetch_play_reviews
    try:
        payload = fetch(package_id, locale, count)
        if not payload:
            raise PublicClientError(
                "Public Play client returned no reviews (empty/blocked). "
                + FALLBACK_HINT
            )
        dump_path = write_raw_client_dump(
            payload,
            raw_dir=raw_path,
            package_id=package_id,
            locale=locale,
            now=now,
        )
        logger.info("Cached public client dump at %s (%s reviews)", dump_path, len(payload))
        return _ingest_cached_dump(dump_path, now=now, write_sidecars=write_sidecars)
    except Exception as exc:
        # Includes PublicClientUnavailable, PublicClientError, and unexpected errors.
        logger.error("public_client ingest failed: %s", exc)
        if _raw_files_exist(raw_glob, root):
            logger.error("Falling back to file ingest (Path A) from %s", raw_glob)
            return ingest_files(
                raw_glob,
                base_dir=root,
                write_sidecars=write_sidecars,
                now=now,
            )

        raise PublicClientError(
            f"{exc} No usable files matched {raw_glob!r}. "
            "Drop a public Play Store export into data/raw/."
        ) from exc
