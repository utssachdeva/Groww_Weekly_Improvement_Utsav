"""Ingest public Groww Play Store reviews (Path A file + Path B public client).

Public-only policy: no store login, no cookies-from-browser, no Play Console
private APIs, no HTML scrape workarounds. Path A (file export) is the supported
default; Path B uses an optional public client and falls back to Path A.
"""

from src.ingest.adapters import SOURCE_PLAY_PUBLIC_EXPORT, map_row, map_rows
from src.ingest.file_loader import (
    EmptyIngestError,
    IngestError,
    IngestFileMeta,
    IngestResult,
    ParseError,
    UnsupportedFormatError,
    expand_raw_glob,
    ingest_files,
    load_raw_file,
    write_ingest_sidecar,
)
from src.ingest.public_client import (
    FALLBACK_HINT,
    SOURCE_PLAY_PUBLIC_CLIENT,
    PublicClientError,
    PublicClientUnavailable,
    fetch_play_reviews,
    ingest_public_client,
)

__all__ = [
    "FALLBACK_HINT",
    "SOURCE_PLAY_PUBLIC_CLIENT",
    "SOURCE_PLAY_PUBLIC_EXPORT",
    "EmptyIngestError",
    "IngestError",
    "IngestFileMeta",
    "IngestResult",
    "ParseError",
    "PublicClientError",
    "PublicClientUnavailable",
    "UnsupportedFormatError",
    "expand_raw_glob",
    "fetch_play_reviews",
    "ingest_files",
    "ingest_public_client",
    "load_raw_file",
    "map_row",
    "map_rows",
    "write_ingest_sidecar",
]
