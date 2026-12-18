"""FastAPI HTTP wrapper for Groww Review Pulse.

Run locally:
    uvicorn src.api.main:app --reload --port 8000
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.analytics import (
    ArtifactError,
    InvalidFilterError,
    NotFoundError,
    get_theme_drilldown,
    get_theme_trends,
    get_week_detail,
    list_weeks,
)

logger = logging.getLogger(__name__)

MAX_CSV_PARAM_LEN = 1000


def _data_dir() -> Path:
    return Path(os.environ.get("DATA_DIR", "data"))


def _cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app = FastAPI(
    title="Groww Review Pulse API",
    version="1.0.0",
    description="Read-only API serving weekly Groww Play Store pulses, multi-week theme trends, and theme drill-downs.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
    max_age=600,
)


@app.middleware("http")
async def _security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(NotFoundError)
async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(InvalidFilterError)
async def _invalid_filter(_: Request, exc: InvalidFilterError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(ArtifactError)
async def _artifact_error(_: Request, exc: ArtifactError) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "Saved pulse data for this week is unreadable. Re-run the pipeline for it."},
    )


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/weeks")
def api_list_weeks() -> dict[str, object]:
    return {"weeks": list_weeks(_data_dir())}


def _split_csv(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts or None


@app.get("/api/weeks/{week_id}")
def api_week_detail(
    week_id: str,
    weeks: str | None = Query(
        default=None,
        max_length=MAX_CSV_PARAM_LEN,
        description="Optional comma-separated ISO weeks to filter (e.g. 2026-W50,2026-W51)",
    ),
) -> dict[str, object]:
    return get_week_detail(_data_dir(), week_id, selected_weeks=_split_csv(weeks))


@app.get("/api/analytics/themes")
def api_theme_trends(
    weeks: int = Query(default=8, ge=1, le=52, description="Number of most recent ISO weeks to include"),
    selected_weeks: str | None = Query(
        default=None,
        max_length=MAX_CSV_PARAM_LEN,
        description="Optional comma-separated ISO weeks to include (overrides `weeks` count)",
    ),
) -> dict[str, object]:
    return get_theme_trends(
        _data_dir(),
        weeks=weeks,
        selected_weeks=_split_csv(selected_weeks),
    )


@app.get("/api/weeks/{week_id}/themes/{theme_id}")
def api_theme_drilldown(
    week_id: str,
    theme_id: str,
    rating: int | None = Query(default=None, ge=1, le=5),
    rating_group: Literal["low", "mid", "high"] | None = Query(default=None),
    subtopic: str | None = Query(default=None, max_length=100),
    weeks: str | None = Query(
        default=None,
        max_length=MAX_CSV_PARAM_LEN,
        description="Optional comma-separated ISO weeks to filter",
    ),
    page: int = Query(default=1, ge=1, le=10_000),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    return get_theme_drilldown(
        _data_dir(),
        week_id,
        theme_id,
        rating=rating,
        rating_group=rating_group,
        subtopic=subtopic,
        selected_weeks=_split_csv(weeks),
        page=page,
        limit=limit,
    )
