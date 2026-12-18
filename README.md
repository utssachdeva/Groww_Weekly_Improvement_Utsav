# Groww Review Pulse

Weekly review pulse for the Groww Android app (`com.nextbillion.groww`, `en_IN`). It turns public Play Store reviews into a one-page note — top 3 themes, 3 verbatim quotes, 3 actions, ≤250 words — then appends it to a Google Doc and emails it via MCP.

Python owns everything up to `pulse.md`. Google Docs and Gmail are reached only through the deployed [gmail-gdoc-mcp](https://github.com/utssachdeva/gmail_gdoc_MCP) server, driven by the Cursor agent. This repo has no Google OAuth or REST code.

Background: [problem statement](docs/problemstatement.md) · [architecture](docs/architecture.md) · [implementation plan](docs/implementation-plan.md) · [eval gates](docs/eval.md) · [edge cases](docs/edgecase.md) · [deployment](deployment.md).

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
python -m src.pipeline --help
```

Fill in `.env`:

| Variable | Needed for | Notes |
|---|---|---|
| `GROQ_API_KEY` (or `LLM_API_KEY`) | LLM-written summaries/actions | Optional. Without it the pulse uses offline templates and is still valid. |
| `LLM_MODEL`, `LLM_BASE_URL` | Overriding the Groq defaults | Optional. |
| `PULSE_EMAIL_TO` | `pipeline deliver` | Your own address or alias. |
| `PULSE_DOC_ID` | `pipeline deliver` | Google Doc ID or full Docs URL. |

`MCP_API_KEY` is **not** read from `.env`; set it as an OS user environment variable (see [`docs/mcp-delivery.md`](docs/mcp-delivery.md)). `.env`, `data/raw/`, `data/cleaned/`, and `data/runs/` are git-ignored — never commit them.

## Getting public reviews into `data/raw/`

Public sources only: no store login, cookies-from-browser, Play Console private APIs, or HTML scraping workarounds.

- **Path A — file (supported default for teammates):** drop a public Play Store review export (JSON or CSV) into `data/raw/`. Common column names (`reviewId`/`content`/`score`/`at`, etc.) are mapped automatically. A synthetic example lives at `tests/fixtures/raw_reviews_sample.json`. Raw files are never modified; a `{file}.ingest.json` sidecar records when each was read.
- **Path B — public client:** `--ingest-mode public_client` fetches via `google-play-scraper` and caches the response to `data/raw/{timestamp}.json`. If the fetch is rate-limited, empty, or the library is missing, it **falls back to Path A** when files exist; otherwise it stops and asks you to drop an export in `data/raw/`.

`configs/default.yaml` sets the default ingest mode; the CLI flag overrides it.

## Weekly run

```bash
python -m src.pipeline run --lookback-weeks 10
```

| Flag | Default | Meaning |
|---|---|---|
| `--lookback-weeks N` | 10 | Window size; must be 8–12. |
| `--week` | `auto` (current ISO week) | Or `YYYY-Www`, e.g. `2026-W51`, to run a specific week. |
| `--ingest-mode` | from config | `file` or `public_client`. |
| `--config` | `configs/default.yaml` | Alternate YAML config. |

Stages: ingest → normalize (drop empty / <8-word / non-English / out-of-window / duplicate reviews and identity fields) → privacy scrub → volume gate (≥20 reviews) → themes (fixed taxonomy, ≤5) → pulse (one LLM call or template fallback) → validators.

Every artifact is keyed by week, so runs for different weeks never overwrite each other. Re-running the same week replaces only that week's files.

| Path | Contents |
|---|---|
| `data/cleaned/{week_id}.json` | Normalized, scrubbed reviews |
| `data/runs/{week_id}/privacy.json` | Redaction counts per rule |
| `data/runs/{week_id}/themes.json` | Theme set with counts, avg rating, severity |
| `data/runs/{week_id}/pulse.md` / `pulse.json` | The one-page pulse |
| `data/runs/{week_id}/manifest.json` | How this pulse was produced (below) |
| `data/runs/{week_id}/errors.json` | Only when the run failed closed |

If the run fails a gate (too few reviews, theme or quote problems, PII, over length), it exits non-zero, writes `errors.json`, and nothing can be delivered. The most common fix for `insufficient_volume` is a wider `--lookback-weeks` (up to 12) or a larger export. A later successful run for the same week deletes the stale `errors.json`.

### Reading `manifest.json`

Written on every run, success or failure. It holds counts and metadata only, never review text:

- `status`, `error` (stage + code when failed), `started_at` / `finished_at`, per-stage `duration_ms`
- `counts` (raw → after normalize → after scrub → cleaned), `normalize_drops`, `privacy_flags`, `rating_histogram`
- `themes` (count, avg rating, severity), `top_theme_ids`, `taxonomy_version`
- `compose`: `llm` or `template_fallback` plus the reason, model, prompt hash, token counts, whether the one length-tighten pass ran
- `gates`: volume, themes, pulse validation
- Delivery fields (`doc_url`, `email_message_id`, `doc_appended_at`, `email_sent_at`) added by `pipeline deliver` and the agent; re-running the same week keeps them so you can see it was already delivered.

## Delivery (Google Doc + email via MCP)

```bash
python -m src.pipeline deliver --week 2026-W51
```

This writes the exact MCP tool arguments (`deliver_docs.json`, `deliver_gmail.json`) and refuses if `PULSE_EMAIL_TO` / `PULSE_DOC_ID` are missing, the run has `errors.json`, or PII is detected. Then paste the delivery prompt from [`docs/mcp-delivery.md`](docs/mcp-delivery.md) into the Cursor agent. It appends to the Doc, shows a `dry_run` email preview, and only sends after you reply "confirm send". Delivery problems never invalidate the local pulse.

## Constraints the pipeline enforces

- **Public reviews only** (see above).
- **No PII:** identity fields dropped at normalize; emails, phones, PAN, long IDs, and URLs redacted before anything is themed or sent to the LLM; `pulse.md` and the email body are re-scanned before delivery.
- **Themes:** at most 5, top 3 in the pulse, from a fixed Groww taxonomy.
- **Quotes:** exactly 3, picked by code and verbatim from scrubbed reviews; the LLM never writes quotes.
- **Length:** pulse body ≤250 words; one automatic tighten pass, then fail closed.
- **LLM grounding:** invented numbers, quotes, or theme ids trigger up to 2 retries, then the template fallback.

## What "done" looks like each week

1. `data/runs/{week_id}/pulse.md` exists, `errors.json` does not, `manifest.json` shows `"status": "ok"`.
2. The Google Doc has a new `Groww Review Pulse — {week_id}` section matching `pulse.md`, with no reviewer names, emails, or IDs.
3. You reviewed the `dry_run` email preview, then confirmed delivery to your own address or alias; `manifest.json` records `doc_appended_at` and `email_message_id`.

## Tests

```bash
pytest -q
```

Fully offline: no network and no API key needed (the LLM is mocked or falls back to templates). Includes a golden fixture test that pins the expected theme ids and checks validators pass, plus week-isolation and manifest tests.
