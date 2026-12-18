"""Fixed ≤5 Groww theme taxonomy (rules-first; no LLM labels).

Bump TAXONOMY_VERSION / config theme.taxonomy_version when lexicons change.
"""

from __future__ import annotations

from dataclasses import dataclass

TAXONOMY_VERSION = "groww-v1"

# Overflow bucket — counts toward the ≤5 hard cap.
OTHER_THEME_ID = "other"

ALLOWED_OWNER_HINTS = frozenset({"Product", "Support", "Growth"})

DEFAULT_TIE_BREAK_PRIORITY: tuple[str, ...] = (
    "support_resolution",
    "trading_reliability",
    "charges_fees",
    "fo_margins",
    "investing_ux",
)


@dataclass(frozen=True)
class ThemeSpec:
    theme_id: str
    label: str
    summary_template: str
    owner_hint: str
    action_title: str
    action_rationale_template: str


# Locked hard buckets (architecture §8 / implementation plan P3.0).
TAXONOMY: dict[str, ThemeSpec] = {
    "support_resolution": ThemeSpec(
        theme_id="support_resolution",
        label="Support & resolution failures",
        summary_template=(
            "{count} reviews (avg {avg}★) cite unresolved chat/tickets "
            "and weak follow-through from support."
        ),
        owner_hint="Support",
        action_title="Tighten support SLA and callback loops",
        action_rationale_template=(
            "{count} reviews at {avg}★ report unresolved tickets, no callback, "
            "or issue-not-solved experiences."
        ),
    ),
    "trading_reliability": ThemeSpec(
        theme_id="trading_reliability",
        label="App & trading reliability",
        summary_template=(
            "{count} reviews (avg {avg}★) report crashes, freezes, lag, "
            "or stuck/broken order flows."
        ),
        owner_hint="Product",
        action_title="Stabilize order pad and post-update reliability",
        action_rationale_template=(
            "{count} reviews at {avg}★ describe crash/glitch/hang or order "
            "controls that fail when users need them."
        ),
    ),
    "charges_fees": ThemeSpec(
        theme_id="charges_fees",
        label="Charges & brokerage clarity",
        summary_template=(
            "{count} reviews (avg {avg}★) call out brokerage, DP, or other "
            "charges as high or poorly explained."
        ),
        owner_hint="Product",
        action_title="Surface fee clarity before trade confirm",
        action_rationale_template=(
            "{count} reviews at {avg}★ complain about brokerage/DP/hidden-style "
            "charges versus expected cost."
        ),
    ),
    "fo_margins": ThemeSpec(
        theme_id="fo_margins",
        label="F&O, margins & intraday friction",
        summary_template=(
            "{count} reviews (avg {avg}★) hit F&O preference, margin, "
            "square-off, or intraday friction."
        ),
        owner_hint="Product",
        action_title="Clarify F&O margins and order preferences",
        action_rationale_template=(
            "{count} reviews at {avg}★ cite options/futures, margin, "
            "square-off, or intraday control confusion."
        ),
    ),
    "investing_ux": ThemeSpec(
        theme_id="investing_ux",
        label="Investing UX (SIP, portfolio, KYC, payouts)",
        summary_template=(
            "{count} reviews (avg {avg}★) cover SIP/MF, portfolio/charts, "
            "IPO, UPI, KYC, or withdrawal UX."
        ),
        owner_hint="Growth",
        action_title="Simplify SIP/KYC/payout journeys in-product",
        action_rationale_template=(
            "{count} reviews at {avg}★ mention SIP/MF, portfolio tools, "
            "IPO, UPI, KYC, or withdrawal friction."
        ),
    ),
    OTHER_THEME_ID: ThemeSpec(
        theme_id=OTHER_THEME_ID,
        label="Other / uncategorized",
        summary_template=(
            "{count} reviews (avg {avg}★) did not match a primary taxonomy "
            "lexicon this window."
        ),
        owner_hint="Product",
        action_title="Sample uncategorized feedback for taxonomy gaps",
        action_rationale_template=(
            "{count} reviews at {avg}★ landed in other; spot-check for a "
            "taxonomy bump if a motif repeats."
        ),
    ),
}

# Former first-class ids fold into investing_ux (or support when support wins).
FOLD_INTO_INVESTING_UX = frozenset(
    {"kyc_onboarding", "payouts_withdrawals", "kyc", "withdraw", "withdrawal"}
)


def label_for(theme_id: str) -> str:
    spec = TAXONOMY.get(theme_id)
    if spec is not None:
        return spec.label
    return theme_id.replace("_", " ").strip().title() or theme_id


def format_summary(theme_id: str, *, count: int, avg_rating: float) -> str:
    spec = TAXONOMY.get(theme_id) or TAXONOMY[OTHER_THEME_ID]
    avg = f"{avg_rating:.1f}"
    return spec.summary_template.format(count=count, avg=avg)


def format_summary_short(theme_id: str, *, count: int, avg_rating: float) -> str:
    """Tightened one-liner for the length retry pass."""
    label = label_for(theme_id)
    return f"{label}: {count} reviews, {avg_rating:.1f}★ avg."
