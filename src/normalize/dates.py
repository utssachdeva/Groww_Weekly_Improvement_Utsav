"""Parse messy store-export timestamps into UTC ISO-8601."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

# DD/MM/YYYY or DD-MM-YYYY (optionally with time)
_DMY_RE = re.compile(
    r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})"
    r"(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$"
)
_YMD_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})"
    r"(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$"
)


def parse_submitted_at(value: Any) -> datetime | None:
    """Return timezone-aware UTC datetime, or None if unparseable."""
    if value is None or value == "":
        return None

    if isinstance(value, datetime):
        return _as_utc(value)

    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)

    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        return _from_unix(float(value))

    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    # Numeric string → unix seconds/ms
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        return _from_unix(float(text))

    iso = _try_iso(text)
    if iso is not None:
        return iso

    dmy = _DMY_RE.fullmatch(text)
    if dmy:
        day, month, year = int(dmy.group(1)), int(dmy.group(2)), int(dmy.group(3))
        hour = int(dmy.group(4) or 0)
        minute = int(dmy.group(5) or 0)
        second = int(dmy.group(6) or 0)
        try:
            return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
        except ValueError:
            return None

    ymd = _YMD_RE.fullmatch(text)
    if ymd:
        year, month, day = int(ymd.group(1)), int(ymd.group(2)), int(ymd.group(3))
        hour = int(ymd.group(4) or 0)
        minute = int(ymd.group(5) or 0)
        second = int(ymd.group(6) or 0)
        try:
            return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
        except ValueError:
            return None

    return None


def to_iso_utc(dt: datetime) -> str:
    return _as_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def window_bounds(
    lookback_weeks: int,
    *,
    now: datetime | None = None,
    week_id: str | None = None,
) -> tuple[datetime, datetime]:
    """Inclusive window: [end − lookback_weeks, end].

    For ``week_id`` like ``2026-W11``, ``end`` is the last instant of that ISO week
    (Monday 00:00 + 7 days). For ``auto`` / None, ``end`` is ``now``.
    """
    if week_id and week_id not in ("", "auto"):
        end = _end_of_iso_week(week_id)
    else:
        end = now or datetime.now(timezone.utc)
    end = _as_utc(end)
    start = end - timedelta(weeks=lookback_weeks)
    return start, end


def _end_of_iso_week(week_id: str) -> datetime:
    year_s, week_s = week_id.split("-W", 1)
    year, week = int(year_s), int(week_s)
    # ISO week: Monday is day 1
    monday = datetime.fromisocalendar(year, week, 1).replace(tzinfo=timezone.utc)
    return monday + timedelta(days=7)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _from_unix(value: float) -> datetime | None:
    # Heuristic: ms timestamps are >> seconds
    if value > 1e12:
        value = value / 1000.0
    elif value > 1e11:
        value = value / 1000.0
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _try_iso(text: str) -> datetime | None:
    normalized = text.replace("Z", "+00:00")
    try:
        return _as_utc(datetime.fromisoformat(normalized))
    except ValueError:
        pass
    # Space separator without offset
    if " " in text and "T" not in text.upper():
        try:
            return _as_utc(datetime.fromisoformat(text.replace(" ", "T")))
        except ValueError:
            return None
    return None
