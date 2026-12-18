from __future__ import annotations

import argparse
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from src.config import (
    DEFAULT_CONFIG_PATH,
    LookbackError,
    Settings,
    load_settings,
    validate_lookback_weeks,
)
from src.deliver import DeliverError, prepare_delivery
from src.ingest import (
    SOURCE_PLAY_PUBLIC_CLIENT,
    EmptyIngestError,
    IngestError,
    PublicClientError,
    ingest_files,
    ingest_public_client,
)
from src.manifest import RunRecorder, prompt_version, rating_histogram, theme_rows
from src.normalize import (
    VolumeGateError,
    enforce_volume_gate,
    normalize_records,
    write_cleaned_reviews,
    write_errors_json,
)
from src.privacy import scrub_reviews, write_privacy_audit
from src.pulse import (
    ActionBuildError,
    PulseValidationError,
    QuoteSelectionError,
    compose_pulse,
    write_pulse_artifacts,
)
from src.pulse.compose import PROMPT_PATH
from src.theme import ThemeBuildError, build_theme_set, write_themes_json
from src.theme.taxonomy import TAXONOMY_VERSION

ISO_WEEK_RE = re.compile(r"^(\d{4})-W(\d{2})$")
WEEK_FORMAT_HELP = "ISO format YYYY-Www (example 2026-W11)"

logger = logging.getLogger(__name__)


class WeekIdError(ValueError):
    pass


def compute_week_id(week: str = "auto", now: datetime | None = None) -> str:
    if week in ("", "auto"):
        current = now or datetime.now(timezone.utc)
        year, week_num, _ = current.isocalendar()
        return f"{year}-W{week_num:02d}"

    match = ISO_WEEK_RE.fullmatch(week)
    if not match:
        raise WeekIdError(f"Invalid --week {week!r}. Use {WEEK_FORMAT_HELP}.")
    week_num = int(match.group(2))
    if week_num < 1 or week_num > 53:
        raise WeekIdError(
            f"Invalid --week {week!r}. Week number must be 01–53. Use {WEEK_FORMAT_HELP}."
        )
    return week


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipeline",
        description=(
            "Groww weekly review pulse pipeline. "
            "Subcommand `run` loads config, computes week_id, then runs stages."
        ),
        epilog=(
            "run flags: --lookback-weeks (8–12), --week (auto or YYYY-Www), "
            "--ingest-mode (file|public_client), --config (YAML path)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command")
    run_p = sub.add_parser(
        "run",
        help="Load config, compute week_id, run pipeline stages.",
        description=(
            "Load config, compute week_id, then run ingest → normalize → privacy → "
            "volume gate → theme → pulse (Path A file / Path B public_client)."
        ),
    )
    run_p.add_argument(
        "--lookback-weeks",
        type=int,
        default=None,
        metavar="N",
        help="Lookback window in whole weeks (must be 8–12). Default: config.",
    )
    run_p.add_argument(
        "--week",
        default="auto",
        help=f"Week identity: auto (current ISO week) or {WEEK_FORMAT_HELP}.",
    )
    run_p.add_argument(
        "--ingest-mode",
        choices=("file", "public_client"),
        default=None,
        help="Ingest path: file or public_client. Default: config.",
    )
    run_p.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Path to YAML config (default: configs/default.yaml).",
    )
    deliver_p = sub.add_parser(
        "deliver",
        help="Write MCP payloads (Google Doc append + email) for a finished run.",
        description=(
            "Build deliver_docs.json / deliver_gmail.json / manifest.json for the "
            "gmail-gdoc-mcp tools append_to_google_doc and send_email. "
            "Does not call Google; the Cursor agent executes the MCP calls."
        ),
    )
    deliver_p.add_argument(
        "--week",
        default="auto",
        help=f"Week identity: auto (current ISO week) or {WEEK_FORMAT_HELP}.",
    )
    deliver_p.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Path to YAML config (default: configs/default.yaml).",
    )
    return parser


def deliver_pipeline(args: argparse.Namespace) -> int:
    try:
        settings = load_settings(Path(args.config))
        week_id = compute_week_id(args.week)
    except (FileNotFoundError, LookbackError, WeekIdError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"week_id={week_id}")
    try:
        artifacts = prepare_delivery(settings, week_id)
    except DeliverError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        print(
            "Delivery payloads not written. Local pulse (if any) is untouched at "
            f"data/runs/{week_id}/pulse.md.",
            file=sys.stderr,
        )
        return 1

    print(f"deliver_docs={artifacts.docs_path}")
    print(f"deliver_gmail={artifacts.gmail_path}")
    print(f"manifest={artifacts.manifest_path}")
    print(f"doc_url={artifacts.doc_url}")
    print(f"email_to={','.join(artifacts.gmail.to)}")
    print(f"mcp_server={settings.mcp.server_name} ({settings.mcp.url})")
    print(
        "Next: in Cursor, ask the agent to run the delivery prompt in "
        "docs/mcp-delivery.md. If gmail-gdoc-mcp is disconnected or returns 401, "
        "check MCP_API_KEY / Vercel env vars and retry; the local pulse stays valid."
    )
    return 0


def run_pipeline(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    try:
        settings = load_settings(config_path)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except LookbackError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Failed to load config {config_path}: {exc}", file=sys.stderr)
        return 1

    if args.lookback_weeks is not None:
        try:
            settings.app.lookback_weeks = validate_lookback_weeks(args.lookback_weeks)
        except LookbackError as exc:
            print(str(exc), file=sys.stderr)
            return 1

    if args.ingest_mode is not None:
        settings.ingest.mode = args.ingest_mode

    try:
        week_id = compute_week_id(args.week)
    except WeekIdError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    rec = RunRecorder(week_id)
    try:
        code = _run_stages(args, settings, week_id, rec)
    except Exception as exc:
        # Class name only: exception text can carry review content.
        rec.fail("unexpected", type(exc).__name__, "Unexpected error; see traceback.")
        rec.write()
        raise
    manifest_path = rec.write()
    print(f"manifest={manifest_path}")
    if code == 0:
        print(f"Next: python -m src.pipeline deliver --week {week_id}")
    return code


def _run_stages(
    args: argparse.Namespace,
    settings: Settings,
    week_id: str,
    rec: RunRecorder,
) -> int:
    # Explicit --week uses that ISO week's end as window end; auto uses now.
    week_for_window = None if args.week in ("", "auto") else week_id
    now = datetime.now(timezone.utc)
    runs_dir = Path("data/runs")

    print(f"week_id={week_id}")
    print(f"lookback_weeks={settings.app.lookback_weeks}")
    print(f"ingest_mode={settings.ingest.mode}")
    rec.set(
        config={
            "package_id": settings.app.package_id,
            "locale": settings.app.locale,
            "lookback_weeks": settings.app.lookback_weeks,
            "ingest_mode": settings.ingest.mode,
            "min_words": settings.ingest.min_words,
            "english_only": settings.ingest.english_only,
            "min_reviews_with_text": settings.ingest.min_reviews_with_text,
            "max_themes": settings.theme.max_themes,
            "top_n_for_pulse": settings.theme.top_n_for_pulse,
            "max_words": settings.pulse.max_words,
            "compose_mode": settings.pulse.compose_mode,
        }
    )

    with rec.stage("ingest") as st:
        try:
            if settings.ingest.mode == "public_client":
                ingest_result = ingest_public_client(
                    package_id=settings.app.package_id,
                    locale=settings.app.locale,
                    raw_dir=Path("data/raw"),
                    raw_glob=settings.ingest.raw_glob,
                    count=settings.ingest.fetch_count,
                    write_sidecars=True,
                )
            else:
                ingest_result = ingest_files(
                    settings.ingest.raw_glob, write_sidecars=True
                )
        except EmptyIngestError as exc:
            print(str(exc), file=sys.stderr)
            write_errors_json(
                week_id,
                exc.code,
                str(exc),
                details={"hint": "Drop a public Play Store export into data/raw/."},
            )
            rec.fail("ingest", exc.code, str(exc))
            return 1
        except PublicClientError as exc:
            print(f"{exc.code}: {exc}", file=sys.stderr)
            write_errors_json(week_id, exc.code, str(exc))
            rec.fail("ingest", exc.code, str(exc))
            return 1
        except IngestError as exc:
            print(f"{exc.code}: {exc}", file=sys.stderr)
            write_errors_json(week_id, exc.code, str(exc))
            rec.fail("ingest", exc.code, str(exc))
            return 1
        st.update(files=len(ingest_result.files), records=len(ingest_result.records))

    sources = {meta.source for meta in ingest_result.files}
    rec.set(
        ingest={
            "mode_requested": settings.ingest.mode,
            "fell_back_to_file": (
                settings.ingest.mode == "public_client"
                and SOURCE_PLAY_PUBLIC_CLIENT not in sources
            ),
            "files": [
                {
                    "filename": meta.original_filename,
                    "source": meta.source,
                    "records": meta.record_count,
                    "ingested_at": meta.ingested_at,
                }
                for meta in ingest_result.files
            ],
        }
    )

    print(f"ingested_files={len(ingest_result.files)}")
    print(f"raw_records={len(ingest_result.records)}")
    for meta in ingest_result.files:
        print(
            f"ingest_file={meta.original_filename} "
            f"source={meta.source} "
            f"records={meta.record_count} at={meta.ingested_at}"
        )

    with rec.stage("normalize") as st:
        norm = normalize_records(
            ingest_result.records,
            package_id=settings.app.package_id,
            locale=settings.app.locale,
            lookback_weeks=settings.app.lookback_weeks,
            now=now,
            week_id=week_for_window,
            min_words=settings.ingest.min_words,
            english_only=settings.ingest.english_only,
        )
        st.update(input=norm.stats.input_count, kept=norm.stats.kept)
    stats = norm.stats
    rec.set(
        normalize_drops={
            "empty_text": stats.dropped_empty_text,
            "short": stats.dropped_short,
            "non_english": stats.dropped_non_english,
            "bad_rating": stats.dropped_bad_rating,
            "bad_date": stats.dropped_bad_date,
            "out_of_window": stats.dropped_out_of_window,
            "wrong_package": stats.dropped_wrong_package,
            "duplicate": stats.dropped_duplicate,
        },
    )
    rec.fields["config"].update(
        window_start=norm.window_start, window_end=norm.window_end
    )
    # Info logs: counts only — never full review bodies (XC-08 / P2-M8).
    logger.info(
        "normalize kept=%s dropped_empty=%s dropped_short=%s "
        "dropped_non_english=%s dropped_rating=%s dropped_date=%s "
        "dropped_window=%s dropped_package=%s dropped_dup=%s",
        stats.kept,
        stats.dropped_empty_text,
        stats.dropped_short,
        stats.dropped_non_english,
        stats.dropped_bad_rating,
        stats.dropped_bad_date,
        stats.dropped_out_of_window,
        stats.dropped_wrong_package,
        stats.dropped_duplicate,
    )
    print(f"window_start={norm.window_start}")
    print(f"window_end={norm.window_end}")
    print(f"normalized_reviews={stats.kept}")
    print(
        "normalize_drops="
        f"empty_text:{stats.dropped_empty_text},"
        f"short:{stats.dropped_short},"
        f"non_english:{stats.dropped_non_english},"
        f"rating:{stats.dropped_bad_rating},"
        f"date:{stats.dropped_bad_date},"
        f"window:{stats.dropped_out_of_window},"
        f"package:{stats.dropped_wrong_package},"
        f"dup:{stats.dropped_duplicate}"
    )

    # P2: scrub after normalize, before volume gate / cleaned write / any LLM.
    with rec.stage("privacy") as st:
        scrub = scrub_reviews(
            norm.reviews,
            token=settings.privacy.redaction_token,
        )
        st.update(
            scrubbed=scrub.stats.scrubbed,
            kept=scrub.stats.kept,
            dropped_empty=scrub.stats.dropped_empty_after_scrub,
        )
    scrub_stats = scrub.stats
    rec.set(
        counts={
            "raw_records": len(ingest_result.records),
            "after_normalize": stats.kept,
            "after_scrub": scrub_stats.kept,
            "scrubbed": scrub_stats.scrubbed,
            "dropped_empty_after_scrub": scrub_stats.dropped_empty_after_scrub,
        },
        privacy_flags=dict(sorted(scrub_stats.flags_histogram.items())),
        rating_histogram=rating_histogram(scrub.reviews),
    )
    print(
        f"privacy_scrubbed={scrub_stats.scrubbed} "
        f"kept={scrub_stats.kept} "
        f"dropped_empty={scrub_stats.dropped_empty_after_scrub}"
    )
    if scrub_stats.flags_histogram:
        flags_parts = ",".join(
            f"{k}:{v}" for k, v in sorted(scrub_stats.flags_histogram.items())
        )
        print(f"privacy_flags={flags_parts}")

    privacy_path = write_privacy_audit(
        scrub,
        week_id,
        redaction_token=settings.privacy.redaction_token,
    )
    print(f"privacy_audit={privacy_path}")
    artifacts: dict[str, str] = {"privacy": privacy_path.as_posix()}
    rec.set(artifacts=artifacts)

    min_reviews = settings.ingest.min_reviews_with_text
    try:
        enforce_volume_gate(
            scrub.reviews,
            min_reviews_with_text=min_reviews,
            week_id=week_id,
            lookback_weeks=settings.app.lookback_weeks,
        )
    except VolumeGateError as exc:
        rec.gate("volume", False, count=len(scrub.reviews), min=min_reviews)
        err_path = write_errors_json(
            week_id, exc.code, str(exc), details=exc.details
        )
        rec.fail("volume_gate", exc.code, str(exc))
        print(f"{exc.code}: {exc}", file=sys.stderr)
        print(f"errors_json={err_path}", file=sys.stderr)
        return 1
    rec.gate("volume", True, count=len(scrub.reviews), min=min_reviews)

    cleaned_path = Path("data/cleaned") / f"{week_id}.json"
    write_cleaned_reviews(scrub.reviews, cleaned_path)
    artifacts["cleaned"] = cleaned_path.as_posix()
    rec.fields["counts"]["cleaned"] = len(scrub.reviews)
    print(f"cleaned_reviews={len(scrub.reviews)}")
    print(f"cleaned_path={cleaned_path}")

    # P3: lexicon themes → pulse (offline; no LLM).
    taxonomy_version = settings.theme.taxonomy_version or TAXONOMY_VERSION
    rec.set(taxonomy_version=taxonomy_version)
    with rec.stage("theme") as st:
        try:
            build_result, top = build_theme_set(
                scrub.reviews,
                week_id=week_id,
                max_themes=settings.theme.max_themes,
                top_n_for_pulse=settings.theme.top_n_for_pulse,
                tie_break_priority=settings.theme.tie_break_priority,
                require_top_n=True,
            )
        except ThemeBuildError as exc:
            rec.gate("themes", False, code=exc.code)
            err_path = write_errors_json(
                week_id, exc.code, str(exc), details=exc.details
            )
            rec.fail("theme", exc.code, str(exc))
            print(f"{exc.code}: {exc}", file=sys.stderr)
            print(f"errors_json={err_path}", file=sys.stderr)
            return 1
        st.update(themes=len(build_result.theme_set.themes), top=len(top))

    themes = build_result.theme_set.themes
    rec.gate(
        "themes",
        len(themes) <= settings.theme.max_themes
        and len(top) == settings.theme.top_n_for_pulse,
        themes=len(themes),
        max_themes=settings.theme.max_themes,
        top_n=len(top),
    )
    rec.set(themes=theme_rows(themes), top_theme_ids=[t.theme_id for t in top])

    themes_path = write_themes_json(
        build_result.theme_set, runs_dir / week_id / "themes.json"
    )
    artifacts["themes"] = themes_path.as_posix()
    print(f"taxonomy_version={taxonomy_version}")
    print(f"themes_count={len(build_result.theme_set.themes)}")
    print(f"themes_path={themes_path}")
    for theme in top:
        print(
            f"top_theme={theme.theme_id} count={theme.count} "
            f"avg={theme.avg_rating} severity={theme.severity_score}"
        )

    with rec.stage("compose") as st:
        try:
            pulse_result = compose_pulse(
                build_result.theme_set,
                scrub.reviews,
                week_id=week_id,
                top_n=settings.theme.top_n_for_pulse,
                n_quotes=settings.pulse.quotes,
                n_actions=settings.pulse.actions,
                max_words=settings.pulse.max_words,
                max_themes=settings.theme.max_themes,
                window_start=norm.window_start[:10] if norm.window_start else None,
                window_end=norm.window_end[:10] if norm.window_end else None,
                compose_mode=settings.pulse.compose_mode,
                llm_api_key=settings.secrets.LLM_API_KEY,
                llm_model=settings.llm.model,
                llm_base_url=settings.llm.base_url,
                llm_temperature=settings.llm.temperature,
                llm_max_output_tokens=settings.llm.max_output_tokens,
                llm_json_mode=settings.llm.json_mode,
                llm_max_retries=settings.llm.max_retries,
                llm_timeout_seconds=settings.llm.timeout_seconds,
            )
        except (
            PulseValidationError,
            QuoteSelectionError,
            ActionBuildError,
            ThemeBuildError,
        ) as exc:
            code = getattr(exc, "code", "pulse_failed")
            details = getattr(exc, "details", None)
            rec.gate(
                "pulse_validation",
                False,
                code=code,
                failed_gates=[f.gate for f in getattr(exc, "failures", [])],
            )
            err_path = write_errors_json(week_id, code, str(exc), details=details)
            rec.fail("compose", code, str(exc))
            print(f"{code}: {exc}", file=sys.stderr)
            print(f"errors_json={err_path}", file=sys.stderr)
            return 1
        st.update(
            mode=pulse_result.pulse.compose_mode,
            word_count=pulse_result.pulse.word_count,
        )

    pulse = pulse_result.pulse
    usage = pulse.llm_usage or {}
    rec.set(
        compose={
            "mode": pulse.compose_mode,
            "fallback_reason": pulse.compose_fallback_reason,
            "model_configured": settings.llm.model,
            "model_used": usage.get("model"),
            "prompt": prompt_version(PROMPT_PATH),
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "max_retries": settings.llm.max_retries,
            "tightened": pulse_result.tightened,
            "word_count": pulse.word_count,
        }
    )
    rec.gate(
        "pulse_validation",
        pulse_result.validation.ok,
        word_count=pulse_result.validation.word_count,
        max_words=settings.pulse.max_words,
    )

    pulse_json, pulse_md = write_pulse_artifacts(
        pulse_result, runs_dir=runs_dir, week_id=week_id
    )
    artifacts["pulse_json"] = pulse_json.as_posix()
    artifacts["pulse_md"] = pulse_md.as_posix()
    # Success: clear stale errors.json from a prior failed run (EC-P5-03).
    errors_path = runs_dir / week_id / "errors.json"
    if errors_path.is_file():
        errors_path.unlink()

    print(f"pulse_compose_mode={pulse.compose_mode}")
    print(f"pulse_word_count={pulse.word_count}")
    print(f"pulse_tightened={pulse_result.tightened}")
    print(f"pulse_json={pulse_json}")
    print(f"pulse_md={pulse_md}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse uses SystemExit for --help (0) and usage errors (2)
        code = exc.code
        return 0 if code is None else int(code)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "run":
        return run_pipeline(args)
    if args.command == "deliver":
        return deliver_pipeline(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    raise SystemExit(main())
