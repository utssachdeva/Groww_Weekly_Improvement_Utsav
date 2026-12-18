# Groww Review Pulse — Architecture

## 1. Intent

Build a **weekly, agent-orchestrated pipeline** that turns public Groww Play Store reviews into a scannable one-page pulse, then delivers it through **Google Docs** and a **Gmail draft**—using **MCP** for Google surfaces, not custom OAuth/REST clients.

| Concern | Decision |
|---------|----------|
| Primary runtime | Python pipeline (agent or scripted stages) |
| Review source | Public-only ingest (CSV/JSON export **or** public Play Store client libraries—no login scrape) |
| Insight engine | **Rule-based theme classifier** (fixed ≤5 taxonomy) + code-selected quotes + **one small LLM call** for theme summaries, 3 actions, and email headline (template fallback); strict JSON contracts |
| Delivery | MCP servers for Docs + Gmail |
| Artifacts | Local data lake (raw → cleaned → insights) + Doc + draft email |

---

## 2. Design principles

1. **Separate facts from generation** — Code labels, ranks, and selects verbatim quotes. The LLM only *writes* summaries and actions from those facts and is checked for invented numbers, themes, or quotes.
2. **MCP-first delivery** — Docs/Gmail auth and HTTP stay inside MCP; the app only calls tools.
3. **Privacy by construction** — Strip reviewer identity before theme assignment or any published artifact.
4. **Bounded cognition** — ≤5 themes total; pulse shows top 3; ≤250 words; fixed quote/action counts.
5. **Reproducible weeks** — Every run is keyed by an ISO week (`2026-W11`) with versioned intermediate files.
6. **Fail closed on PII / empty quotes** — Prefer no pulse over an invented or privacy-leaking one.
7. **Token-frugal insight** — Theme assignment is offline (rules / optional local embeddings); no per-review LLM clustering. Exactly one LLM call per run, on a ~600-token summary payload.

---

## 3. System context

```text
┌──────────────────────┐     public export /     ┌─────────────────────┐
│  Google Play Store   │──── public client ─────►│  Ingest & Normalize │
│  com.nextbillion.groww│                        └──────────┬──────────┘
└──────────────────────┘                                    │
                                                            ▼
                                                 ┌─────────────────────┐
                                                 │  Privacy scrubber   │
                                                 └──────────┬──────────┘
                                                            │
                                                            ▼
                                                 ┌─────────────────────┐
                                                 │  Theme engine       │
                                                 │  rules → ≤5 themes  │
                                                 └──────────┬──────────┘
                                                            │
                                                            ▼
                                                 ┌─────────────────────┐
                                                 │  Pulse composer     │
                                                 │  3Q code + 1 LLM    │
                                                 └──────────┬──────────┘
                                                            │
                              ┌─────────────────────────────┼─────────────────────────────┐
                              ▼                             ▼                             ▼
                     ┌────────────────┐          ┌────────────────┐          ┌────────────────┐
                     │ Local artifacts│          │ Google Docs MCP│          │  Gmail MCP     │
                     │ markdown/JSON  │          │ create/update  │          │  draft email   │
                     └────────────────┘          └────────────────┘          └────────────────┘
```

**Actors**

| Actor | Role |
|-------|------|
| Operator (you) | Triggers weekly run; reviews Doc + sends draft |
| Product / Growth / Support / Leadership | Read Doc pulse |
| Cursor / agent runtime | Orchestrates stages + MCP tool calls |
| Theme / pulse code | Rule-based labeling, severity rank, quote pick, grounding checks, template fallback |
| LLM provider | One compose call per run: theme summaries, 3 actions, email headline |
| Docs / Gmail MCP | Persist pulse and create draft |

---

## 4. High-level components

```text
groww-review-pulse/
├── data/
│   ├── raw/                 # immutable ingest dumps
│   ├── cleaned/             # PII-scrubbed, schema-normalized
│   └── runs/{week_id}/      # themes.json, pulse.json, pulse.md
├── src/
│   ├── ingest/              # fetch or load public reviews
│   ├── normalize/           # schema + date window filter
│   ├── privacy/             # PII redaction
│   ├── theme/               # rule classifier + rank (≤5)
│   ├── pulse/               # compose weekly note (≤250 words)
│   ├── llm/                 # client for the single compose call
│   ├── deliver/             # MCP Docs + Gmail adapters
│   └── pipeline.py          # stage orchestration
├── prompts/                 # pulse_compose.md (versioned)
├── configs/                 # app id, window, recipient, taxonomy, MCP names
└── docs/                    # problem + architecture
```

### Component responsibilities

| Component | Responsibility | Non-responsibility |
|-----------|----------------|--------------------|
| **Ingest** | Load ~8–12 weeks of public reviews into `data/raw` | Store login, Play Console private APIs |
| **Normalize** | Map to canonical schema; filter date window; drop empty text | Theme or summarize |
| **Privacy** | Remove/usernames, emails, phone-like strings, device IDs | Decide product themes |
| **Theme engine** | Assign each review to a fixed ≤5 taxonomy via rules (optional local embeddings later); score volume/severity | Call an LLM; invent week-specific theme labels |
| **Pulse composer** | Pick top 3 themes and 3 verbatim quotes in code; one LLM call for summaries/actions/headline; grounding checks; template fallback; enforce length | Let the LLM pick quotes or see the full review set; call Google APIs directly |
| **Deliver** | Call Docs MCP + Gmail MCP with prepared payloads | Re-cluster reviews |
| **Pipeline** | Ordered stages, week_id, logging, validation gates | Business copy inventiveness |

---

## 5. End-to-end data flow

```mermaid
flowchart LR
  A[Public reviews] --> B[Raw JSON/CSV]
  B --> C[Canonical Review]
  C --> D[Scrubbed Review]
  D --> E[ThemeAssignment]
  E --> F[ThemeSummary x≤5]
  F --> G[PulseDraft]
  G --> H{Validate}
  H -->|pass| I[pulse.md + pulse.json]
  H -->|fail| J[Retry / abort]
  I --> K[Docs MCP]
  I --> L[Gmail MCP]
  K --> M[Google Doc URL]
  M --> L
```

### Stage contracts

| Stage | Input | Output | Gate |
|-------|-------|--------|------|
| 1. Ingest | Package ID + lookback weeks | `raw/{timestamp}.json` | ≥ N reviews with text |
| 2. Normalize | Raw dump | `cleaned/{week_id}.json` | Dates in window; required fields present |
| 3. Privacy | Cleaned reviews | Same + `pii_flags` | Zero unsanitized identity fields in payload |
| 4. Theme | Scrubbed reviews | `themes.json` (≤5) | Every review mapped or `other` folded into ≤5 |
| 5. Pulse | Themes + reviews | `pulse.json` + `pulse.md` | Exactly 3 themes, 3 quotes, 3 actions; ≤250 words; quotes ⊆ source text |
| 6. Docs | `pulse.md` | Doc ID / URL | Non-empty document created/updated |
| 7. Gmail | Pulse + Doc URL | Draft ID | Draft exists; To = configured self/alias |

---

## 6. Canonical data models

### 6.1 Review (after normalize + privacy)

```json
{
  "review_id": "hash_or_store_id",
  "package_id": "com.nextbillion.groww",
  "rating": 1,
  "title": "optional short title",
  "text": "scrubbed review body",
  "submitted_at": "2026-01-15T00:00:00Z",
  "locale": "en_IN",
  "source": "play_public_export"
}
```

**Never stored in cleaned/run artifacts:** reviewer name, avatar URL, email, Google account id, device id, IP, or reply metadata that identifies a person.

### 6.2 Theme set (≤5)

```json
{
  "week_id": "2026-W11",
  "themes": [
    {
      "theme_id": "support_resolution",
      "label": "Support & resolution failures",
      "review_ids": ["…"],
      "count": 42,
      "avg_rating": 2.1,
      "severity_score": 0.86
    }
  ]
}
```

**Preferred taxonomy (locked ≤5):** `support_resolution`, `trading_reliability`, `charges_fees`, `fo_margins`, `investing_ux` — plus fold leftovers into `other` only when needed, still inside the cap.

**Severity heuristic (example):** weight low ratings + recency + count, then rank. Pulse uses **top 3 by severity** (or `count × (5 − avg_rating)`).

### 6.3 Pulse (output contract)

```json
{
  "week_id": "2026-W11",
  "title": "Groww Weekly Review Pulse — 2026-W11",
  "headline": "one sentence for the email intro (not counted in the 250 words)",
  "compose_mode": "llm | template_fallback",
  "top_themes": [
    { "label": "…", "summary": "1–2 sentences", "count": 42, "avg_rating": 2.1 }
  ],
  "quotes": [
    { "text": "verbatim scrubbed snippet", "theme_id": "support_resolution", "rating": 1, "review_id": "…" }
  ],
  "actions": [
    { "title": "…", "rationale": "tied to theme X", "owner_hint": "Product|Support|Growth" }
  ],
  "word_count": 210,
  "doc_url": null
}
```

**Hard rules in validator**

- `len(top_themes) == 3`
- `len(quotes) == 3` and each `text` is a substring of the cited review’s `text`
- `len(actions) == 3`
- `word_count ≤ 250`
- No PII patterns in rendered markdown
- If `compose_mode` is `llm`: summaries/actions passed the grounding checks in §8

---

## 7. Ingest strategy (compliance-aware)

Problem constraints: **public review exports only**; no store-login scrape; no ToS-violating automation.

### Recommended dual-path ingest

| Path | When to use | Mechanism |
|------|-------------|-----------|
| **A. File import (preferred for audits)** | You already have a CSV/JSON dump of public reviews | Drop into `data/raw/`; pipeline loads it |
| **B. Public client library** | Automated weekly run | Library that hits **public** Play Store review listings (no Google account). Cache raw response under `data/raw/` |

**Config knobs**

```yaml
app:
  package_id: com.nextbillion.groww
  locale: en_IN
  lookback_weeks: 10   # within 8–12
ingest:
  mode: file | public_client
  raw_glob: data/raw/*.json
```

**Windowing:** Keep reviews with `submitted_at` in `[now − lookback_weeks, now]`. If volume is huge, optionally sample **stratified by rating** before theming, but always keep enough text-bearing reviews for quote selection.

---

## 8. Theme engine design

### Why rules-first (not LLM clustering)

Groww reviews reuse a stable product vocabulary (support, crash, brokerage, F&O, SIP/KYC). A **fixed ≤5 taxonomy** plus keyword/priority rules assigns themes with **zero API tokens**, runs offline in CI, and stays deterministic week to week. LLM chunked clustering on ~1k reviews is expensive and unnecessary once the taxonomy is locked.

**Optional later upgrade (not required for P3):** local embeddings (`sentence-transformers`) or a small classical classifier for ambiguous leftovers — still no paid LLM for theming.

### Algorithm

1. **Lexicon score** — For each scrubbed review, score against the five taxonomy lexicons (case-insensitive token/phrase match). Multi-hit reviews keep per-theme scores.
2. **Assign** — Pick the highest-scoring `theme_id`. On ties, apply a fixed priority: `support_resolution` > `trading_reliability` > `charges_fees` > `fo_margins` > `investing_ux`. No match → `other`.
3. **Cap** — Taxonomy already ≤5; if `other` would push past the cap after fold rules, merge lowest-count non-top themes into nearest neighbor or `other` until ≤5 (**hard cap in code**).
4. **Rank** — Severity `count × (5 − avg_rating)` (optional recency weight); select top 3 for the pulse.
5. **Quote pick (code)** — For top themes, choose short, vivid, **verbatim** substrings; prefer 1–2★; ideally one quote per top theme; never invent text.
6. **Compose (one LLM call)** — Send a small payload (top 3 theme aggregates + top lexicon terms + the 3 selected quotes) and get back 3 summaries, 3 actions, and an email headline. See §8.1.
7. **Grounding + fallback** — Check the LLM output; on failure retry twice, then fall back to template summaries/actions keyed by `theme_id`.

```text
Lexicon score → Assign → ≤5 ThemeSet → Rank top 3 → Quote pick (code)
     → Compose payload → 1 LLM call → Grounding checks ─ pass → Pulse
                                                     └ fail ×3 / no key → Template fallback → Pulse
```

### Classification discipline

- Themes come only from the committed taxonomy + `other`; do not invent week-specific labels (“SEBI fine”, named outage) unless you later promote them into the taxonomy after a corpus re-audit.
- Quotes must cite `review_id`; validator checks contiguous substring of scrubbed `text`.
- Keyword rules **are** the classifier (not optional LLM features). Re-audit lexicons when `data/cleaned/` is replaced.
- Keep assignment pure functions so fixtures produce stable `theme_id`s without network or API keys.

### 8.1 Pulse compose (single LLM call)

**Why one LLM call here and nowhere else:** themes and quotes are facts code can produce exactly. Action ideas and readable summaries are writing — templates produce generic actions that look the same every week. One call on a tiny payload gets week-specific actions for a few hundred tokens.

| Aspect | Decision |
|--------|----------|
| Calls per run | Exactly 1 |
| Input | `week_id`, window stats, top 3 themes (`theme_id`, label, count, avg ★, share of 1–2★, top lexicon terms), 3 selected quotes (text, theme, rating) |
| Never sent | Full review set, `review_id`s, reviewer fields, any review text beyond the 3 quotes |
| Output | `headline`, 3 `summaries` (one per top theme), 3 `actions` (`theme_id`, `title`, `rationale`, `owner_hint`) |
| Budget | ≈600 input tokens, `max_output_tokens` 400, temperature ≈0.3, JSON mode |
| Prompt | `prompts/pulse_compose.md`, versioned; “use only payload facts; no new numbers, features, incidents, or quotes” |

**Grounding checks (code, before use):** valid schema with exactly 3 summaries and 3 actions; every `theme_id` is one of the top 3; `owner_hint` ∈ `Product | Support | Growth`; every number in the output appears in the payload; any quoted text is a substring of a payload quote; each field within its word budget.

**Failure handling:** invalid JSON or failed check → retry up to 2× with the failure reason. Still failing, key missing, or `compose_mode: template` in config → template fallback. Record `compose_mode` and reason in `pulse.json` and the manifest. Fallback is a valid pulse; only P3.7 validator failures block delivery.

---

## 9. Pulse document shape

Target audience skim time: **under 2 minutes**. Structure:

```markdown
# Groww Weekly Review Pulse — {week_id}
Window: {start} → {end} · N reviews · avg rating R

## Top themes
1. **Label** — one-line insight (count, avg ★)
2. …
3. …

## What users said
> "quote 1"
> "quote 2"
> "quote 3"

## Three actions
1. …
2. …
3. …
```

Render this markdown locally **and** as the Docs body. Keep prose tight so total ≤250 words (excluding title/metadata if you define it that way—pick one rule and enforce in validator).

---

## 10. Delivery architecture (MCP-first)

```text
                    ┌─────────────────────────────────────┐
                    │         Pipeline (Python)           │
                    │  deliver/docs.py  deliver/gmail.py  │
                    └──────────────┬──────────────────────┘
                                   │ tool calls only
                    ┌──────────────▼──────────────────────┐
                    │     MCP Host (Cursor / agent)       │
                    └───────┬───────────────────┬─────────┘
                            │                   │
                   ┌────────▼────────┐ ┌────────▼────────┐
                   │ Google Docs MCP │ │   Gmail MCP     │
                   └────────┬────────┘ └────────┬────────┘
                            │                   │
                      Google Doc           Gmail draft
```

### Docs MCP

| Operation | Purpose |
|-----------|---------|
| Create document (or copy from template) | New weekly pulse |
| Write/replace body | Insert rendered pulse markdown/plain text |
| Return URL | Feed into email |

**Idempotency:** Prefer `Groww Review Pulse — {week_id}` as title. If a Doc for that week exists, update body instead of duplicating (if MCP allows search/list; else create dated docs).

### Gmail MCP

| Operation | Purpose |
|-----------|---------|
| Create **draft** (not send) | Email to self/alias |
| Body | Short intro + full pulse **or** link to Doc |
| Subject | `Groww Weekly Pulse — {week_id}` |

**Config:** `email.to: you@domain` (or alias). Never auto-send unless explicitly extended later.

### Why not direct Google APIs

Course requirement and ops simplicity: MCP owns OAuth, token refresh, and REST. Application code stays portable across MCP hosts.

---

## 11. Orchestration models

Two viable runtimes; same stage graph.

### Option A — Scripted pipeline (recommended core)

`python -m src.pipeline --week auto`

- Deterministic stages, easy to test, CI-friendly.
- Final stage prints MCP tool payloads **or** invokes MCP via host bridge if available.
- Best for grading reproducibility.

### Option B — Agent-orchestrated (recommended delivery glue)

A Cursor agent reads `data/runs/{week_id}/pulse.md` and:

1. Calls Docs MCP to publish.
2. Calls Gmail MCP to create draft with Doc link.

**Hybrid (best fit for this brief):** Python owns ingest → pulse artifacts; agent owns MCP delivery. That matches “MCP-first” without forcing Google SDK code into the repo.

```text
[Python] ingest → clean → theme → pulse.md/json
                ↓
[Agent + MCP]  create/update Doc → create Gmail draft
```

---

## 12. Configuration & secrets

| Item | Where | Notes |
|------|-------|-------|
| Package ID, locale, lookback | `configs/default.yaml` | Safe to commit |
| Email recipient | `configs/default.yaml` or env | Not a secret, but env is fine |
| Google credentials | MCP server config only | Not in app code |
| LLM API key + model | `.env` (gitignored) | Used only by the single compose call; missing key → template fallback |

---

## 13. Privacy & safety architecture

```text
Raw (may contain names) → Scrubber → theme / pulse / Doc / email
                              ↑
                         only path forward

LLM sees only: aggregates + 3 already-scrubbed quotes (no ids, no full reviews)
```

**Scrubber rules (minimum)**

- Drop reviewer display name / userName fields at normalize time.
- Redact emails, phone numbers, long numeric IDs in review **text**.
- Replace with `[redacted]` so quotes stay grammatical.
- Run a second PII regex pass on `pulse.md` before delivery.

**Logging:** Log counts and theme labels, not full review dumps, at info level.

---

## 14. Validation & quality gates

| Gate | Check |
|------|-------|
| Volume | Enough reviews with non-empty text in window |
| Theme cap | `len(themes) ≤ 5` |
| Pulse shape | 3 themes, 3 quotes, 3 actions |
| Verbatim | Quote ⊆ cited review text |
| Length | Word count ≤ 250 |
| Privacy | PII regex clean on pulse |
| Delivery | Doc URL present; Gmail draft id present |

Failed gates → abort delivery; write `data/runs/{week_id}/errors.json`.

---

## 15. Observability

Per run, emit:

- `manifest.json` — timestamps, review counts, taxonomy/lexicon version, `compose_mode`, model name, prompt version, token counts, Doc URL, draft id  
- Stage timings  
- Theme histogram  

This makes weekly diffs explainable (“support_resolution jumped from 12 → 40”).

---

## 16. Suggested tech stack

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Language | Python 3.11+ | Fast data munging |
| Config | YAML + pydantic settings | Clear bootcamp-friendly config |
| Theme engine | Keyword/priority rules (+ optional local embeddings later) | Zero-token, offline, deterministic |
| Pulse | Code quote pick + one LLM compose call + template fallback | Week-specific actions at minimal token cost |
| LLM | Any course-standard chat model via API | JSON mode / schema; one call per run |
| Storage | Local JSON (+ optional SQLite later) | No infra required |
| Delivery | Google Docs MCP + Gmail MCP | Requirement |
| CLI | `typer` or `argparse` | One-command weekly run |
| Tests | `pytest` on scrubber, classifier, validator, quote substring, grounding (mocked LLM) | Protect constraints; CI needs no key |

---

## 17. Repository layout (target)

```text
Groww - Review/
├── configs/
│   └── default.yaml
├── data/
│   ├── raw/.gitkeep
│   ├── cleaned/.gitkeep
│   └── runs/.gitkeep
├── docs/
│   ├── problemstatement.md
│   └── architecture.md
├── prompts/
│   └── pulse_compose.md
├── src/
│   ├── __init__.py
│   ├── pipeline.py
│   ├── ingest/
│   ├── normalize/
│   ├── privacy/
│   ├── theme/               # taxonomy, lexicon, assign, rank
│   ├── pulse/               # quotes, compose payload, grounding, fallback, render, validate
│   ├── llm/                 # client for the single compose call
│   ├── deliver/
│   └── models.py
├── tests/
├── .env.example
├── requirements.txt
└── README.md
```

---

## 18. Build sequence (implementation phases)

| Phase | Scope | Exit criteria |
|-------|-------|---------------|
| **P0 — Skeleton** | Repo layout, config, models, CLI stub | `pipeline --help` works |
| **P1 — Ingest + normalize** | File import (+ optional public client), 8–12w filter | `cleaned/{week}.json` exists |
| **P2 — Privacy** | Scrubber + tests | No username/email fields downstream |
| **P3 — Theme + pulse** | Rule-based ≤5 themes, code quotes, one LLM compose call + fallback, validators | `pulse.md` passes gates |
| **P4 — MCP delivery** | Docs create/update + Gmail draft via agent/MCP | Checklist items in problem statement all checked |
| **P5 — Hardening** | Manifest, retries, taxonomy versioning, README | Re-runnable weekly |

---

## 19. Risk register

| Risk | Mitigation |
|------|------------|
| Public client blocked / rate-limited | Fall back to file import; cache raw aggressively |
| Quote not verbatim / invented | Substring validator; fail closed (quotes picked in code from review text) |
| >5 themes drift | Fixed taxonomy + hard merge/cap in code; schema maxItems |
| Keyword misses / false positives | Re-audit lexicon on new cleaned dumps; optional local embeddings later |
| LLM invents numbers/features in actions | Grounding checks → retry → template fallback |
| LLM down / key missing | Template fallback; pulse still valid |
| Pulse >250 words | Truncate summaries; regenerate with word budget |
| MCP auth missing | Fail delivery stage with clear operator instructions |
| PII in free text | Regex scrub + pre-delivery scan |
| Sparse weeks | Widen window slightly within 8–12; note low-N in pulse header |

---

## 20. Mapping to problem-statement checklist

| Requirement | Architecture coverage |
|-------------|----------------------|
| Pull recent Play reviews | §7 Ingest |
| Cluster ≤5 themes | §8 Theme engine |
| One-page note: top 3 + 3 quotes + 3 actions | §6.3, §9 |
| Google Docs delivery | §10 Docs MCP |
| Gmail draft to self | §10 Gmail MCP |
| Public exports only | §7 dual-path |
| ≤250 words | §14 validator |
| No PII | §13 privacy pipeline |
| MCP-first, no bespoke Google REST | §10, §11 hybrid |

---

## 21. Default runtime sketch (weekly)

```bash
# 1. Produce local pulse artifacts
python -m src.pipeline run --lookback-weeks 10

# 2. In Cursor: ask agent to publish
# "Publish data/runs/2026-W11/pulse.md to Google Docs via MCP,
#  then create a Gmail draft to me with the Doc link."
```

That split keeps data science testable and Google integration aligned with course MCP tooling.
