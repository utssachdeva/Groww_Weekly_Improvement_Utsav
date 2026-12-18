"""Rule-based theme engine (lexicon assign + ≤5 ThemeSet + severity rank)."""

from src.theme.assign import Assignment, assign_review, assign_reviews, choose_theme_id
from src.theme.build import (
    ThemeBuildError,
    ThemeBuildResult,
    build_theme_set,
    enforce_theme_cap,
    rank_top_themes,
    severity_score,
    write_themes_json,
)
from src.theme.lexicon import LEXICONS, find_hits, score_text
from src.theme.taxonomy import (
    ALLOWED_OWNER_HINTS,
    DEFAULT_TIE_BREAK_PRIORITY,
    OTHER_THEME_ID,
    TAXONOMY,
    TAXONOMY_VERSION,
    label_for,
)

__all__ = [
    "ALLOWED_OWNER_HINTS",
    "Assignment",
    "DEFAULT_TIE_BREAK_PRIORITY",
    "LEXICONS",
    "OTHER_THEME_ID",
    "TAXONOMY",
    "TAXONOMY_VERSION",
    "ThemeBuildError",
    "ThemeBuildResult",
    "assign_review",
    "assign_reviews",
    "build_theme_set",
    "choose_theme_id",
    "enforce_theme_cap",
    "find_hits",
    "label_for",
    "rank_top_themes",
    "score_text",
    "severity_score",
    "write_themes_json",
]
