"""Template-based actions for top themes — grounded, offline, no invented facts."""

from __future__ import annotations

from src.models import Action, Theme
from src.theme.taxonomy import TAXONOMY, OTHER_THEME_ID


class ActionBuildError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict | None = None,
    ) -> None:
        self.code = code
        self.details = details or {}
        super().__init__(message)


def action_for_theme(theme: Theme, *, tight: bool = False) -> Action:
    spec = TAXONOMY.get(theme.theme_id) or TAXONOMY[OTHER_THEME_ID]
    avg = float(theme.avg_rating or 0.0)
    count = int(theme.count or 0)
    avg_s = f"{avg:.1f}"
    if tight:
        rationale = f"{count} reviews, {avg_s}★ avg — address this theme."
    else:
        rationale = spec.action_rationale_template.format(count=count, avg=avg_s)
    return Action(
        title=spec.action_title,
        rationale=rationale,
        owner_hint=spec.owner_hint,
    )


def build_actions(
    top_themes: list[Theme],
    *,
    n: int = 3,
    tight: bool = False,
) -> list[Action]:
    if len(top_themes) < n:
        raise ActionBuildError(
            "too_few_themes",
            f"Need {n} themes to build actions; got {len(top_themes)}.",
            details={"got": len(top_themes), "need": n},
        )
    return [action_for_theme(t, tight=tight) for t in top_themes[:n]]
