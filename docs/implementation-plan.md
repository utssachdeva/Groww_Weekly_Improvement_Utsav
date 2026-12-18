# Groww Review Pulse — Phase-wise Implementation Plan

This plan turns [`problemstatement.md`](problemstatement.md) and [`architecture.md`](architecture.md) into ordered work. Follow phases **P0 → P5** in order. Do not start a later phase until the previous phase’s **exit criteria** pass — proven by a **Pass** on that phase in [`eval.md`](eval.md) **and** **S1/S2 Handled** in [`edgecase.md`](edgecase.md), not by finishing the task list alone.

**Runtime split (locked):** Python owns ingest → pulse artifacts. Cursor agent + MCP owns Google Docs + Gmail draft. No bespoke Google OAuth/REST in this repo.

---

## How to use this document

| Term | Meaning |
|------|---------|
| **Must** | Required for problem-statement definition of done |
| **Should** | Architecture quality; do it in the same phase unless blocked |
| **Could** | Optional polish; defer to P5 or later |
| **Gate** | Automated or manual check; failing it blocks delivery |

Each task lists **files**, **behavior**, **tests**, and **done when**. Tick boxes as you complete them.

**Suggested command after P0:**

```bash
python -m src.pipeline run --lookback-weeks 10
```

---

## How and when to use [`eval.md`](eval.md)

[`eval.md`](eval.md) is the **phase gate**. This file says *what to build*; eval says *whether it is good enough to continue*. Copy the scorecard in eval for every phase. A phase is done only when eval records **Must: Pass**.

| When | What to do with eval.md |
|------|-------------------------|
| **Before starting a phase** | Open that phase’s section in eval. Build to the **Must** IDs (e.g. P1-M1…), not only the task titles here. Note **Should** items so you do not skip easy quality wins. |
| **While implementing** | After each testable slice (CLI, ingest, scrubber, validators), run the **Automated** commands in that eval section. Do not wait until the whole phase is “felt done.” |
| **When the phase task list looks complete** | Run the full eval for that phase: Must table, Should score, fail-example scan, sign-off checkboxes. Attach evidence (commands, artifact paths; Doc + Drafts screenshots for P4). |
| **Before starting the next phase** | Require eval verdict **Pass** (or **Conditional** with a written exception). **Fail** means stay on this phase and fix. Do not start P2 on a Failed P1. |
| **After P1, on every later phase** | Run eval’s **Regression pack** (`pytest -q`, CLI help, and after P3 a full `pipeline run`) so new work does not break ingest, privacy, or fail-closed validators. |
| **After first successful P4** | Complete eval **End-to-end (project) evaluation** (E2E-1…E2E-8) plus the audience skim of the Doc. That is problem-statement “done,” independent of P5 polish. |
| **After P5** | Fill eval **Master sign-off**. Handoff Pass needs P5 Must as well as E2E. |

**Must vs Should (same meaning as eval):**

- **Must** fail → phase **Fail**; do not unlock the next phase.
- **Should** → 0–5 quality; never compensates for a failed Must.
- **Conditional** → allowed only if eval lists the exception (example: P1 still on synthetic fixture; Path B stubbed).

**Always-on (eval can fail the project in any phase):** no login scrape, no custom Google REST as the Docs/Gmail path, no reviewer PII in artifacts, no invented quotes.

```text
Build phase Pn (this plan)
    → edgecase.md IDs for Pn (S1/S2) + eval Pn Must + regression pack
    → Pass / Conditional and edges Handled?  yes → start P(n+1)
                                              no  → fix Pn
After P4 Pass → eval E2E + edgecase E2E IDs
After P5      → eval master sign-off
```

Keep a running copy of eval’s **Master sign-off** table as you go so you do not reconstruct verdicts at the end.

---

## How and when to use [`edgecase.md`](edgecase.md)

[`edgecase.md`](edgecase.md) is the **hostile-path checklist**. Eval covers the intended weekly run; edge cases cover empty dumps, bad ratings, PII in free text, invented quotes, MCP down, and “please send the email.”

**Do not treat eval Pass as complete if any S1 edge for that phase is Unhandled.** Unhandled S1 = stay on the phase (same as eval Fail).

| When | What to do with edgecase.md |
|------|-----------------------------|
| **Before starting a phase** | Open that phase’s table in edgecase. Note **S1/S2** IDs you will fixture (e.g. P1: empty file, bad ratings, window bounds). Write tests **from those IDs** where the plan already says TDD (especially P3 validators). |
| **While implementing a slice** | After ingest, scrubber, merge, or validator code compiles, run the matching **EC-P\*-xx** rows — not only a happy JSON. Prefer pytest names like `test_ec_p3_11_invented_quote`. |
| **When adding a fixture** | Put it under `tests/fixtures/edge/` as listed in edgecase (P1 minimum set, P3 mock battery). One fixture can cover several IDs; record the IDs in the test docstring. |
| **Before eval sign-off for the phase** | Tick edgecase **Phase sign-off**: all S1 and S2 for that phase **Handled**. Then run eval Must. Order: **edges first, then eval** — eval on a pipeline that crashes on `[]` is a false Pass. |
| **Before starting the next phase** | Same gate as eval: if EC-P2-01 (email in body) is Unhandled, **do not start P3**. Cross-cutting XC-03…XC-05 stay in force once P2/P3 exist. |
| **After P1, every later phase** | Re-run edge tests you already have (`pytest tests/ -k edge` or the whole suite). New theme code must not revive `userName` in cleaned JSON (EC-P1-13) or skip the volume gate. |
| **P3 specifically** | Implement **P3.7 validators against edgecase quote/length/shape IDs first**, then the rule classifier. Live assignment is not a substitute for EC-P3-01 (8→5 merge) and EC-P3-11 (invented quote). |
| **P4 specifically** | Automate payload edges (empty `PULSE_EMAIL_TO`, no Google SDK). **Manually** walk EC-P4-01 (MCP off), EC-P4-06/07 (draft not send), EC-P4-08 (Doc matches pulse). Attach the same screenshots eval asks for. |
| **After first P4 success** | Run edgecase **E2E** rows (sparse week, Hindi+English, all-1★) on a real or fixture dump before calling the project done. |
| **When something weird happens in a real run** | Add a new ID to edgecase.md, a fixture, and a test — do not only hotfix. |

**Severity cheat sheet (full table in edgecase):** S1 blocker → phase cannot pass; S2 must fail closed (`errors.json`, no publish); S3/S4 do not block eval but should be listed if skipped.

**Always-on edges (XC-01…XC-08):** invalid lookback, empty raw, PII in text, invented quotes, publish-after-failed-gate, Gmail **send**, PII in git, full review bodies in info logs.

---

## Global constraints (apply in every phase)

- Package: `com.nextbillion.groww` · locale: `en_IN`
- Lookback: **8–12 weeks** (default **10**)
- Clustering: **≤5 themes**; pulse shows **top 3**
- Pulse: **3 verbatim quotes**, **3 actions**, **≤250 words**, scannable
- Reviews: **public exports / public clients only** — no store login, no Play Console private APIs, no ToS-violating scrape
- Text quality (normalize): strip emojis from review text; discard reviews with **&lt; 8 words** after strip; discard reviews that are **not English**
- Privacy: no usernames, emails, device IDs, or other reviewer PII in cleaned data, theme inputs, `pulse.md`, Docs, or email
- Themes: **rule-based** fixed ≤5 taxonomy (no per-review LLM clustering)
- LLM budget: **exactly one small LLM call per run**, only for the 3 theme summaries, 3 action ideas, and an email headline. Input is aggregates + the 3 already-selected quotes — never the full review set
- Quotes: must be **substrings** of cited review text; never invented; selected in code, never by the LLM
- Fail closed: if gates fail, write `data/runs/{week_id}/errors.json` and **do not** publish

**Week identity:** ISO week `YYYY-Www` (example `2026-W11`). All run artifacts live under `data/runs/{week_id}/`.

**Word-count rule (lock in P3):** Count words in the pulse body **including** section headings and quotes, **excluding** the H1 title and the one-line window/metadata line. Enforce this in the validator so it never drifts.

---

## Dependency graph

```text
P0 Skeleton
 └── P1 Ingest + normalize
      └── P2 Privacy
           └── P3 Theme + pulse (+ validators)
                ├── P4 MCP delivery (Docs → Gmail draft)
                └── P5 Hardening (can overlap late P4)
```

P1 and P2 can share fixtures; **do not** run theme assignment until P2 scrubber is on the path.

Eval and edgecase follow the same graph: you may not evaluate P3 until P2 sign-off is Pass **and** P2 S1 edges (email/phone/name in text and fields) are Handled.

---

## Phase 0 — Skeleton

**Goal:** Empty-but-runnable repo that matches architecture layout, config, models, and CLI.

**Depends on:** nothing  
**Unlocks:** P1  
**Eval:** [`eval.md` → P0 — Skeleton](eval.md#p0--skeleton) — run before unlocking P1.  
**Edge cases:** [`edgecase.md` → P0](edgecase.md#p0--skeleton) — lookback junk, missing config, `.env` not committed.

### P0.1 Repository layout

Create:

```text
configs/default.yaml
data/raw/.gitkeep
data/cleaned/.gitkeep
data/runs/.gitkeep
src/__init__.py
src/models.py
src/pipeline.py
src/ingest/__init__.py
src/normalize/__init__.py
src/privacy/__init__.py
src/theme/__init__.py
src/pulse/__init__.py
src/llm/__init__.py
src/deliver/__init__.py
prompts/.gitkeep
tests/__init__.py
.env.example
.gitignore
requirements.txt
README.md   # stub is enough; full ops README in P5
```

`.gitignore` **must** ignore `.env`, `data/raw/*` (keep `.gitkeep`), `data/cleaned/*`, `data/runs/*`. Do not commit live review dumps.

### P0.2 Config

`configs/default.yaml`:

```yaml
app:
  package_id: com.nextbillion.groww
  locale: en_IN
  lookback_weeks: 10          # clamp 8–12 in settings
ingest:
  mode: file                  # file | public_client
  raw_glob: data/raw/*.{json,csv}
  min_reviews_with_text: 20
  min_words: 8                # after emoji strip; shorter reviews dropped
  english_only: true          # discard non-English review text
privacy:
  redaction_token: "[redacted]"
theme:
  max_themes: 5
  top_n_for_pulse: 3
  taxonomy_version: "groww-v1"   # bump when lexicons change
  tie_break_priority:            # highest first on score ties
    - support_resolution
    - trading_reliability
    - charges_fees
    - fo_margins
    - investing_ux
pulse:
  max_words: 250
  quotes: 3
  actions: 3
  compose_mode: llm           # llm | template
  fallback_to_template: true  # missing key / bad output → template compose
email:
  to: ""                      # set via env PULSE_EMAIL_TO
  subject_prefix: "Groww Weekly Pulse"
llm:
  model: ""                   # from env LLM_MODEL
  temperature: 0.3
  max_output_tokens: 400
  json_mode: true
  max_retries: 2
```

Load with pydantic-settings. `lookback_weeks` outside 8–12 → error. Email and API key from env, not committed secrets. The LLM key is used **only** by the single pulse-compose call (P3.5); themes never need it.

`.env.example`:

```text
LLM_API_KEY=
LLM_MODEL=
PULSE_EMAIL_TO=you@example.com
```

### P0.3 Canonical models (`src/models.py`)

Pydantic models matching architecture §6:

- `Review`
- `Theme`, `ThemeSet`
- `Quote`, `Action`, `Pulse`
- `RunManifest` (can be a stub until P5)
- `PipelineError`

Required `Review` fields: `review_id`, `package_id`, `rating`, `title`, `text`, `submitted_at`, `locale`, `source`.  
Forbidden on cleaned/run models: reviewer name, avatar, email, account id, device id.

### P0.4 CLI stub

`python -m src.pipeline --help` and `python -m src.pipeline run --lookback-weeks 10` must run.

For P0, `run` may print `not implemented` after loading config and computing `week_id`. Wire real stages in later phases.

Use `argparse` (stdlib; avoids Click/Typer metavar breakage). Flags: `--lookback-weeks`, `--week` (`auto` or `2026-W11`), `--ingest-mode`, `--config`.

### P0.5 Dependencies

Pin in `requirements.txt` (adjust versions as needed):

- `pydantic`, `pydantic-settings`
- `pyyaml`
- `typer` (if used)
- `pytest`
- Optional: `langdetect` / `lingua` for English filter (P1)
- Optional public Play client library only in P1.2
- LLM SDK of the course — used only by `src/llm/` for the P3.5 compose call (themes never import it)

### P0 tests

- Config loads; default lookback is 10; 7 and 13 are rejected
- `Review` model rejects extra identity fields or at least does not serialize them
- CLI `--help` exit code 0

### P0 exit criteria

- [x] Layout matches architecture §17
- [x] `python -m src.pipeline --help` works
- [x] Config + models exist; secrets only via `.env`
- [x] `pytest` runs (even if few tests)

**Eval gate:** Complete P0 Must (P0-M1…M8) in [`eval.md`](eval.md#p0--skeleton). Record Should score. **Do not start P1** until P0 sign-off is Pass.

**Edge gate:** Handle P0 S1/S2 in [`edgecase.md`](edgecase.md#p0--skeleton) (at least EC-P0-02, EC-P0-04, EC-P0-05, XC-01) before P1.

---

## Phase 1 — Ingest + normalize

**Goal:** Get ~8–12 weeks of public Groww reviews into canonical JSON under `data/cleaned/{week_id}.json`.

**Depends on:** P0  
**Unlocks:** P2  
**Problem mapping:** “Import reviews from roughly the last 8–12 weeks”  
**Eval:** [`eval.md` → P1 — Ingest + normalize](eval.md#p1--ingest--normalize) — also start the **Regression pack** from this phase onward.  
**Edge cases:** [`edgecase.md` → P1](edgecase.md#p1--ingest--normalize) — empty/malformed dumps, window bounds, identity columns, volume gate, public-client fallback. Add `tests/fixtures/edge/` as listed there.

### P1.1 File ingest (must — Path A)

- [x] Read `data/raw/` JSON or CSV (`ingest.raw_glob`)
- [x] Accept messy store-export column names; map via an adapter table, e.g. `reviewId`/`review_id`, `content`/`text`/`body`, `score`/`rating`, `at`/`date`/`submitted_at`
- [x] Write **immutable** copy metadata: original filename + ingest timestamp in the raw dump sidecar or manifest
- [x] `source`: `play_public_export`

**If no real dump yet:** add `tests/fixtures/raw_reviews_sample.json` (synthetic, **no real names**) so P1–P3 can proceed. Replace with a real public export before claiming ingest done.

**Done (2026-12-14):** `src/ingest/file_loader.py` + `adapters.py`; sidecars as `{file}.ingest.json`; fixture `tests/fixtures/raw_reviews_sample.json`; CLI `run` invokes Path A.

### P1.2 Public client ingest (should — Path B)

- [x] Optional `ingest.mode: public_client`
- [x] Use a **public** Play Store review client (no Google account)
- [x] Target `com.nextbillion.groww`, `hl=en_IN`
- [x] Persist **full raw response** to `data/raw/{timestamp}.json` before parsing
- [x] On rate-limit / block / empty: log error and **fall back to file mode** if files exist; otherwise fail with a clear message
- [x] Never implement login, cookies-from-browser, or Play Console APIs

If a suitable library is unavailable in the environment, document Path A as the supported path and keep Path B as a stub that raises `NotImplementedError` with the fallback message. Do not scrape HTML as a workaround.

**Done (2026-12-15):** `src/ingest/public_client.py` — optional `google-play-scraper` fetch; cache raw dump; file fallback (EC-P1-17/18). Path A remains the supported default when the library is missing.

### P1.3 Normalize

`src/normalize/`:

1. Map each record → `Review`
2. Drop empty / whitespace-only `text`
3. **Strip emojis** from `text` (and `title` if present); re-trim. If text becomes empty after strip → drop. (Emoji-only reviews are discarded.)
4. **Drop short reviews:** after emoji strip, count whitespace-separated words; if **&lt; 8 words**, discard. (Config knob: `ingest.min_words` default `8`.)
5. **English-only:** detect language of cleaned `text`; discard if not English. Prefer a small offline detector (e.g. `langdetect` / `lingua`); do not call an LLM for this. Ambiguous / failed detection → discard (fail closed). Store-locale `en_IN` is **not** a substitute for per-review language detection.
6. Coerce `rating` to 1–5 int; skip invalid
7. Parse dates to UTC ISO-8601
8. Filter `submitted_at` in `[now − lookback_weeks, now]` (or week-bounded window if `--week` is explicit)
9. Deduplicate by `review_id` (stable hash of text+date+rating if store id missing)
10. Set `package_id` and `locale` from config
11. **Drop** identity fields here even before P2 (defense in depth): `userName`, `userImage`, `author`, etc.

Write `data/cleaned/{week_id}.json` as a list of `Review`. Cleaned `text` must be emoji-free; short / non-English rows must not appear.

**Done (2026-12-15):** `src/normalize/normalize.py` + `dates.py` + `text_quality.py`; CLI `run` writes cleaned JSON; identity drop + package filter + dedupe; emoji strip + `min_words` + English-only (`langdetect`).

### P1.4 Volume gate

If count of text-bearing reviews in window `< ingest.min_reviews_with_text`:

- Write `errors.json` with code `insufficient_volume`
- Exit non-zero
- Optionally note that operator may widen lookback **within 8–12**

**Done (2026-12-15):** `enforce_volume_gate` + `write_errors_json` → `data/runs/{week_id}/errors.json`; non-zero exit.

### P1 tests

- [x] Fixture CSV/JSON maps to `Review` list
- [x] Empty text dropped; out-of-window dates dropped
- [x] Duplicate ids collapsed
- [x] Identity columns from a messy fixture do not appear in cleaned JSON
- [x] Volume gate fires on tiny fixture
- [x] Lookback 10 weeks includes a date 9 weeks ago and excludes 13 weeks ago
- [x] Emoji characters removed from kept reviews; emoji-only → dropped
- [x] Review with 7 words dropped; 8 words kept (after emoji strip)
- [x] Non-English (e.g. Hindi-only) dropped; clear English kept

Edge fixtures under `tests/fixtures/edge/` (empty, bad, alias_columns, pii_fields, ratings_invalid, dates_window, dupes, below_min, wrong_package, hindi_bom, short_text, emoji_mixed, non_english).

**Note:** EC-P1-08 / EC-P1-21…23 and E2E Hindi retention updated in [`edgecase.md`](edgecase.md) (emoji-only → drop; non-English → drop).

### P1 exit criteria

- [x] File ingest produces `data/cleaned/{week_id}.json`
- [x] Window is 8–12 weeks; required fields present
- [x] Public-only policy documented in code comments / README stub
- [x] Volume gate works
- [x] Path B implemented **or** explicit stub + file fallback
- [x] Emoji strip + min-8-words + English-only applied on the normalize path

**Eval gate:** Complete P1 Must (P1-M1…M9). If the dump is still synthetic, mark **Conditional** and the exception in eval — a final demo still needs a real public export. **Do not start P2** until Pass or Conditional.

**Edge gate:** All P1 **S1** IDs Handled (empty file, bad ratings, dates, `userName` drop, volume, no scrape fallback). Re-run these tests in every later phase.

---

## Phase 2 — Privacy

**Goal:** No reviewer PII reaches theme assignment, pulse, Doc, or email.

**Depends on:** P1  
**Unlocks:** P3  
**Problem mapping:** “Do not include PII”  
**Eval:** [`eval.md` → P2 — Privacy](eval.md#p2--privacy) — Must pass before theme assignment in P3.  
**Edge cases:** [`edgecase.md` → P2](edgecase.md#p2--privacy) — emails/phones in **body**, mixed Hindi, re-scan on `pulse.md`, over-redaction of amounts.

### P2.1 Scrubber (`src/privacy/`)

Run on every review **after** normalize, **before** any theme assignment.

| Rule | Action |
|------|--------|
| Display name / username fields | Already dropped in P1; assert absent |
| Emails in `title`/`text` | Replace with `[redacted]` |
| Phone-like sequences | Redact |
| Long numeric IDs (PAN-like, account-like, Aadhaar-like patterns — be conservative) | Redact |
| URLs with user tokens / emails | Redact or strip query |
| Remaining `userName`-style keys | Strip if present |

Keep quotes grammatical: `"Call me at [redacted]"` not empty holes.

Attach `pii_flags` (list of rule names that fired) on a wrapper or sidecar; do not need to persist flags in the pulse.

### P2.2 Second-pass scan

Same regex pack over `pulse.md` in P3/P4 **before** delivery. If match: fail `pii_in_pulse`.

### P2.3 Logging policy

Info logs: counts, ratings histogram, theme labels.  
Do **not** log full review text at info. Debug log of text only locally, never in committed files.

### P2 tests

- Email, phone, and name-field fixtures are scrubbed
- Clean text unchanged
- Unicode / Hindi mixed reviews still keep non-PII content
- Assertion helper `assert_no_identity_fields(review_dict)`

### P2 exit criteria

- [x] Scrubber on the pipeline path
- [x] Tests cover email/phone/name
- [x] Cleaned artifacts used downstream have no identity fields
- [x] Re-scan hook exists (even if pulse composer is still stubbed)
- [x] Privacy audit sidecar written to `data/runs/{week_id}/privacy.json` (flags/counts only)

**Done (2026-12-17, re-run on live corpus):** Scrubber + pulse re-scan already on path; added `write_privacy_audit`. Re-ran normalize→privacy on 8k public dump → **1115** cleaned reviews; `privacy_scrubbed=0` (no email/phone/PAN/long-id hits); spot-check: no `userName`, no emails; two `@groww` brand mentions only (not emails). `pytest tests/ -k "privacy or pii or scrub"` Pass.

**Eval gate:** Complete P2 Must (P2-M1…M8), including a manual spot-search of cleaned JSON for `@` / `userName`. **Do not start P3** until Pass — unscrubbed reviews must never reach theme assignment.

**Edge gate:** EC-P2-01…04, 07, 10, 11 Handled. P3 is blocked if PII can still reach theme/pulse inputs.

---

## Phase 3 — Theme engine + pulse composer

**Goal:** `themes.json`, `pulse.json`, `pulse.md` that pass architecture §14 gates — **rule-based themes** (zero tokens) plus **one small LLM call** that writes the 3 theme summaries, 3 action ideas, and an email headline.

**Depends on:** P2  
**Unlocks:** P4  
**Problem mapping:** cluster ≤5; top 3 themes; 3 quotes; 3 actions; ≤250 words  
**Eval:** [`eval.md` → P3 — Theme + pulse](eval.md#p3--theme--pulse) — evaluate P3a/P3b/P3c together; all Must must Pass.  
**Edge cases:** [`edgecase.md` → P3](edgecase.md#p3--theme--pulse) — 8→5 merge, &lt;3 themes, invented quotes, 251 words, bad owners, LLM invalid JSON / ungrounded actions. A missing `LLM_API_KEY` is **not** a P3 blocker: compose falls back to templates and records `compose_mode: template_fallback`.

Do this phase as **P3a (themes) → P3b (pulse) → P3c (validators)** so classification can be tested without copy polish. After each sub-slice, run the matching eval Must IDs **and** the matching edge IDs (theme cap, pulse shape, then validators) rather than waiting for a single end-of-phase review. **P3.7 should be implemented against edgecase quote/length/shape rows first.**

### P3 design lock (rules-first themes + one LLM compose call)

| Stage | Approach | Why |
|-------|----------|-----|
| Theme assign | Keyword/lexicon scores + tie-break priority → fixed ≤5 taxonomy | Stable Groww vocabulary; LLM clustering of ~1115 reviews would cost ~14 chunked calls |
| Rank | `count × (5 − avg_rating)` in code | Deterministic; no model |
| Quotes | Code picks verbatim substrings | Removes invent-quote risk at the source |
| Theme summaries + 3 actions + email headline | **One LLM call** on a tiny payload (top 3 aggregates + 3 selected quotes) | Week-specific, readable actions; ~600 input / ~300 output tokens per run |
| Fallback | Template tables keyed by `theme_id` | Offline CI, missing key, or LLM output that fails grounding |
| Optional later | Local embeddings or classical ML for ambiguous leftovers | Still no paid LLM for theming; defer past P3 |

**Token budget per weekly run:** one compose call, ≈600 input + ≤400 output tokens. No other LLM calls anywhere in the pipeline.

### P3 corpus notes (from `data/cleaned/2026-W51.json`)

Live public-client Groww window after P1+P2: **n = 1115** scrubbed reviews (emoji-stripped, ≥8 words, English-only, no identity fields).  
Window ≈ **2026-10-13 → 2026-12-15** · avg rating **≈ 3.01** · rating mix ≈ **1★×444 / 2★×56 / 3★×83 / 4★×110 / 5★×422** (polarized: ~500 at ≤2★ and ~532 at ≥4★). Avg length ≈ **28 words**.

Keyword/severity audit on this file (severity ≈ `count × (5 − avg_rating)`; overlapping hits allowed in discovery, exclusive assign used for ranking):

| Signal in cleaned text | Approx hits | Avg ★ | Severity rank |
|------------------------|------------:|------:|---------------|
| Support / customer care / chat / unresolved tickets | ~150–180 | ~1.6–1.7 | **#1** |
| App/trading reliability (crash, freeze, lag, stuck orders) | ~125–150 | ~1.9–2.1 | **#2** |
| Charges / brokerage / DP / “hidden” fees | ~90–135 | ~2.5–2.6 | **#3–4** |
| F&O / options / margins / square-off / intraday | ~95–145 | ~2.6–3.0 | **#3–4** |
| Investing UX (SIP/MF, portfolio, charts, watchlist, IPO, UPI, KYC, withdrawals) | ~110–180 | ~3.2–3.5 | mid (praise pulls avg up) |
| Standalone KYC / demat / e-sign | ~60 | ~2.2 | lower this window |
| Withdrawals / payouts alone | ~50 | ~2.2 | lower this window |

**Locked ≤5 taxonomy (hard buckets for the classifier):**

| `theme_id` | What shows up in cleaned text | Typical ratings |
|------------|-------------------------------|-----------------|
| `support_resolution` | Customer care “nil”, chat/ticket unresolved, no callback, “issue not solved”, fraud/scam *complaints about handling* | mostly **1★** |
| `trading_reliability` | App crash/glitch/hang after update, lag, order stuck / slippage, sell/order controls missing or broken | **1–2★** |
| `charges_fees` | Brokerage / DP / delayed-payment charges “too high”, fee vs loss complaints, competitor fee comparisons | **1–3★** |
| `fo_margins` | F&O order preferences removed, options buy blocked, margin/square-off confusion, intraday/scalping friction | **1–3★** |
| `investing_ux` | SIP pause limits, MF/demat conversion, portfolio/charts/watchlist UX, IPO allotment, UPI/add-money, **plus smaller KYC & withdrawal motifs** this week | **mixed 1–5★** |

Former synthetic-era first-class ids `kyc_onboarding` and `payouts_withdrawals` map into **`investing_ux`** (or `support_resolution` when the complaint is “support won’t fix KYC/withdrawal”). Promote them into the ≤5 set only after a future dump’s severity warrants a taxonomy version bump.

**Implications for P3:**

1. **Single offline theme pass** — n=1115 is fine in one process; no chunking, no merge prompts. The only API use is the P3.5 compose call on the top-3 summary payload.
2. **Taxonomy is code + config** — do **not** invent week-specific labels (“SEBI fine”, “outage on 12 Dec”) unless you re-audit and bump `taxonomy_version`.
3. **Severity will likely surface** `support_resolution`, `trading_reliability`, and either `charges_fees` or `fo_margins` as the pulse **top 3**. Praise-heavy `investing_ux` often ranks 4th/5th.
4. **Polarized corpus** — almost as many 5★ as 1★. Rules must keep product-specific labels (not one “good app / bad app” bucket). If &lt;3 distinct themes after assign, fail `too_few_themes` (do not pad).
5. **Quote pool is strong on 1★ support + reliability + fees** — pick in code; never invent.
6. **CI fixture ≠ full dump** — small fixture (≥3 taxonomy ids, including fees or F&O) for unit tests; optional full-dump test loads `data/cleaned/2026-W51.json` **offline**.
7. **Re-audit lexicons** whenever `data/cleaned/` is replaced; keep the ≤5 hard cap and severity formula unchanged.

### P3.0 Taxonomy + labels (must)

`src/theme/taxonomy.py` (or config-backed module):

- Commit the five `theme_id`s + human `label` + one-line default `summary` template per id
- Include `other` as overflow only (counts toward ≤5)
- Expose `TAXONOMY_VERSION` (matches `theme.taxonomy_version` in config)
- Fold map: e.g. `kyc` / `withdraw` lexicon hits → `investing_ux` unless support tokens also dominate

No `src/theme/llm.py` and no `prompts/theme_*.md` — `src/theme/` must not import the LLM client.

### P3.1 Lexicon classifier (must)

`src/theme/lexicon.py` + `src/theme/assign.py` — **primary** theme engine. Tuned to `data/cleaned/2026-W51.json`:

| Lexicon tokens (match in text, case-insensitive) | `theme_id` |
|--------------------------------------------------|------------|
| `support`, `customer care`, `customer support`, `customer service`, `helpline`, `chat`, `ticket`, `no response`, `complaint`, `fraud`, `scam` | `support_resolution` |
| `order`, `order pad`, `market order`, `sell button`, `crash`, `freeze`, `frozen`, `lag`, `glitch`, `hang`, `bug`, `not working`, `doesn't work`, `slow` | `trading_reliability` |
| `brokerage`, `fee`, `fees`, `charge`, `charges`, `commission`, `hidden`, `dp charge`, `amc`, `expensive`, `costly` | `charges_fees` |
| `f&o`, `fno`, `futures`, `option`, `options`, `margin`, `square off`, `square-off`, `intraday`, `leverage`, `scalping` | `fo_margins` |
| `sip`, `mutual fund`, `mf`, `ipo`, `allotment`, `portfolio`, `watchlist`, `chart`, `alert`, `upi`, `mandate`, `otp`, `login`, `kyc`, `aadhaar`, `aadhar`, `demat`, `e-sign`, `esign`, `withdraw`, `withdrawal`, `payout` | `investing_ux` |

**Assign algorithm:**

1. Score each review: count lexicon hits per `theme_id` (phrase matches weight ≥ single tokens if you implement both).
2. Choose max score. On ties, use `theme.tie_break_priority` from config.
3. Score 0 → `other`.
4. Prefer multi-word phrases over short ambiguous tokens where practical (`customer care` before bare `care` if you add stop-lists).

Keywords **are** the classifier (not optional LLM features). EC-P3-09-style “hint vs LLM” no longer applies — document that rules win by design.

### P3.2 Build `ThemeSet` + hard cap (must)

1. Assign every scrubbed review (`id`, `rating`, `text`) via P3.1.
2. Aggregate into themes: `review_ids`, `count`, `avg_rating`, `severity_score`.
3. If more than `max_themes` (5) after including `other`: merge lowest-count into nearest sibling or `other` until ≤5 (**hard cap in code**). Nearest sibling examples: fees↔charges already one id; orphan custom ids should not appear under rules-first.
4. Every `review_id` mapped; unknown → `other`.

Write `data/runs/{week_id}/themes.json` (`ThemeSet`).

### P3.3 Rank top 3

Severity (architecture): `count × (5 − avg_rating)` and/or recency weight.  
Sort descending; take `top_n_for_pulse` (3).  
On the current **1115-review** dump, expect **`support_resolution`** and **`trading_reliability`** to lead; third slot likely **`charges_fees`** or **`fo_margins`**. `investing_ux` often ranks lower because 4–5★ SIP/MF/portfolio praise offsets KYC/withdrawal pain inside the same bucket.  
If fewer than 3 themes exist (sparse data), **prefer fail `too_few_themes`** — do not pad. If only 4–5 exist, top 3 is a subset. If &lt;3 distinct themes, abort (fail closed) *or* document a rare fallback; default = abort.

### P3.4 Quote selection (code, must)

- Exactly 3 quotes
- Prefer 1–2★, short, vivid, **diverse across top themes** (ideally one per top theme)
- From the current cleaned set, good verbatim *styles* (only if that review’s theme is in the top 3): support “issue was not solved” / “customer care is zero”; reliability crash/glitch/order stuck; charges “brokerage too high”; F&O “order preferences” / margin friction — **never invent**; copy substrings only
- Skip generic “worst app” / “best app” lines with no product detail when a more specific quote exists
- Each quote: `{ text, theme_id, rating, review_id }`
- `text` must be a contiguous snippet of that review’s scrubbed `text` (trim length e.g. ≤200 chars if needed, still substring)

Implement ranking heuristics in `src/pulse/quotes.py` (e.g. prefer shorter 1★ with theme lexicon tokens present). **Do not** call an LLM to propose snippets. Validator still enforces substring.

### P3.5 Compose summaries + actions (one LLM call, must)

Runs **after** P3.3 (top 3 ranked) and P3.4 (3 quotes selected). Exactly **one** call per run.

**Client — `src/llm/client.py`:**

- Read `LLM_API_KEY`, `LLM_MODEL` from env; `temperature`, `max_output_tokens`, `json_mode`, `max_retries` from config
- JSON mode / response schema where the provider supports it
- Log token usage (input/output) for the manifest; never log the payload at info level

**Prompt — `prompts/pulse_compose.md` (versioned, committed):**

- System rule: *Use only the facts in the payload. Do not invent numbers, features, incidents, or quotes. Every action must be tied to one of the given `theme_id`s.*
- State the word budget: summaries ≤25 words each, action title ≤10 words, rationale ≤25 words, headline ≤25 words
- Owner rule: `owner_hint` ∈ `Product | Support | Growth`

**Input payload (`src/pulse/compose_payload.py`) — this is all the LLM sees:**

```json
{
  "week_id": "2026-W51",
  "window": { "start": "2026-10-13", "end": "2026-12-15", "n_reviews": 1115, "avg_rating": 3.01 },
  "top_themes": [
    {
      "theme_id": "support_resolution",
      "label": "Support & resolution failures",
      "count": 162, "avg_rating": 1.6, "share_1_2_star": 0.88,
      "top_terms": ["customer care", "ticket", "no response"]
    }
  ],
  "quotes": [
    { "theme_id": "support_resolution", "rating": 1, "text": "verbatim scrubbed snippet" }
  ]
}
```

No full review set, no `review_id`s, no reviewer fields. `top_terms` are the most frequent lexicon hits in that theme (computed in code).

**Expected output (validated with pydantic):**

```json
{
  "headline": "one sentence for the email intro",
  "summaries": [ { "theme_id": "support_resolution", "summary": "…" } ],
  "actions": [
    { "theme_id": "support_resolution", "title": "…", "rationale": "…", "owner_hint": "Support" }
  ]
}
```

**Grounding checks (`src/pulse/grounding.py`) — run on the LLM output before use:**

| Check | Rule |
|-------|------|
| `compose_schema` | Valid JSON; exactly 3 summaries, exactly 3 actions, headline present |
| `compose_theme_ids` | Every `theme_id` ∈ the 3 top themes; each top theme has a summary |
| `compose_owner` | `owner_hint` ∈ `Product \| Support \| Growth` |
| `compose_numbers` | Every number in the output appears in the payload (no invented counts or percentages) |
| `compose_no_new_quotes` | Any text in quotation marks must be a substring of one of the 3 payload quotes |
| `compose_length` | Each field within its word budget |

**Retry and fallback:**

1. Invalid JSON or a failed grounding check → retry (up to `llm.max_retries`, default 2) with the failure reason appended to the prompt.
2. Still failing, or `LLM_API_KEY` missing, or `pulse.compose_mode: template` → **template fallback** (`src/pulse/actions.py` + taxonomy summary templates, below). Record `compose_mode: template_fallback` and the reason in `pulse.json` and the manifest.
3. Fallback is a valid pulse, not an error — it still has to pass every P3.7 gate.

**Template fallback (kept from the rules-only version):**

- `src/pulse/actions.py`: map each top `theme_id` → default action template; fill count/avg from `ThemeSet`
- Summaries: taxonomy default summary templates filled with `{count}` / `{avg}` and the top lexicon terms
- Owner hints that fit this corpus: trading reliability / F&O controls / fee clarity in-product → **Product**; unresolved chat/tickets / callback failures → **Support**; SIP/MF education, portfolio insights, onboarding clarity → **Growth**

### P3.6 Render `pulse.md`

Theme one-liners and actions come from P3.5 (LLM output if grounded, else template fallback). Quotes always come from P3.4. The `headline` is stored in `pulse.json` for the Gmail draft intro (P4) and is **not** part of the 250-word pulse body.

Template (architecture §9):

```markdown
# Groww Weekly Review Pulse — {week_id}
Window: {start} → {end} · {n} reviews · avg rating {r}

## Top themes
1. **{label}** — {summary} ({count}, {avg}★)
2. ...
3. ...

## What users said
> "{quote1}"
> "{quote2}"
> "{quote3}"

## Three actions
1. {title} — {rationale} ({owner_hint})
2. ...
3. ...
```

Write:

- `data/runs/{week_id}/pulse.json`
- `data/runs/{week_id}/pulse.md`

### P3.7 Validators (`src/pulse/validate.py`) — must, fail closed

| Gate | Rule |
|------|------|
| `theme_cap` | `len(themes) ≤ 5` |
| `pulse_shape` | 3 themes, 3 quotes, 3 actions |
| `verbatim` | each quote ⊆ cited review text |
| `length` | word count ≤ 250 (locked rule above) |
| `privacy` | PII regex on `pulse.md` |
| `owners` | each action has allowed `owner_hint` |
| `grounding` | compose output passed the P3.5 grounding checks, or `compose_mode` is `template_fallback` |

On failure: `errors.json`, skip delivery, exit non-zero.  
On length failure: **one** tighten pass (re-ask the LLM with the remaining word budget, or shorten template fields in fallback mode), then abort.

### P3.8 Could (defer)

- Local `sentence-transformers` fallback for reviews with score 0 / near-ties
- Small labeled LogisticRegression / SVM trained offline on a hand-labeled slice of W51
- Neither is required for P3 Must; both stay offline (no API tokens)

### P3 tests

- Lexicon assign: known sentences → expected `theme_id` (incl. tie-break)
- Cap/merge: synthetic 8 labels → ≤5
- Validator rejects invented quote
- Validator rejects 251 words
- Validator rejects 2 actions
- Fixture (~30–80 scrubbed reviews spanning ≥3 taxonomy ids, including `charges_fees` or `fo_margins`) → valid `ThemeSet` + pulse **offline** in template mode
- Compose with a **mocked LLM** returning valid JSON → pulse uses LLM summaries/actions, `compose_mode: llm`
- Mocked LLM returning invalid JSON twice → template fallback, pulse still valid
- Mocked LLM inventing a number, a non-top `theme_id`, or a quote not in the payload → grounding rejects → fallback
- `LLM_API_KEY` unset → template fallback, no network call attempted
- Compose payload contains no `review_id`s, no reviewer fields, and no review text beyond the 3 selected quotes
- Optional: load `data/cleaned/2026-W51.json` (n=1115) offline — assert ≤5 themes, ≥3 distinct, every review mapped
- Optional `@pytest.mark.integration`: one live compose call (not required for CI)

### P3 exit criteria

- [x] `themes.json` has ≤5 themes; all reviews assigned
- [x] `pulse.json` / `pulse.md` exist
- [x] Top 3 + 3 quotes + 3 actions
- [x] All P3.7 gates pass on a real or fixture run
- [x] Taxonomy + lexicon versioned in code/config
- [x] `src/llm/client.py` + `prompts/pulse_compose.md` committed; exactly one compose call per run
- [x] Grounding checks reject invented numbers / theme_ids / quotes; fallback to templates works
- [x] `pulse.json` records `compose_mode` (`llm` or `template_fallback`) and the `headline`

**Done (2026-12-17):** Rules-first theme+pulse — `src/theme/` (taxonomy/lexicon/assign/build) + `src/pulse/` (quotes/actions/compose/validate). Pipeline writes `themes.json`, `pulse.json`, `pulse.md`. Validators fail closed (verbatim/length/shape/owners/privacy/theme_cap). Offline fixture + W51 (n=1115) compose OK; top themes support / investing_ux / trading_reliability. **Pending:** the P3.5 LLM compose call on top of this; the existing template path becomes the fallback.

**Eval gate:** Complete P3 Must: offline tests (template mode + mocked LLM), verbatim substring quotes, ≤250 words, grounded compose output, fail closed. Score the human pulse-quality table in eval (Should) on an `llm`-mode run. **Do not start P4** until Pass — never publish a pulse that failed validators.

**Edge gate:** P3 mock battery in edgecase (merge 8→5, 0 themes, invented quote, 251 words, 2 actions, bad owner, PII in pulse, LLM invalid JSON, LLM invented number) all **Handled**. XC-04 and XC-05 must hold. Missing LLM key must produce a template-fallback pulse, not a crash.

---

## Phase 4 — MCP delivery

**Goal:** Connect this project to the deployed `gmail_gdoc_MCP` server so each weekly pulse is appended to a shared Google Doc and emailed to self/alias via MCP.

**MCP Server (already built & deployed):**
- **GitHub repo:** [`utssachdeva/gmail_gdoc_MCP`](https://github.com/utssachdeva/gmail_gdoc_MCP)
- **Vercel deployment:** [`https://vercel.com/utsav-388e/gmail-gdoc-mcp`](https://vercel.com/utsav-388e/gmail-gdoc-mcp)
- **Transport:** Streamable HTTP (`POST /mcp`, health check `GET /health`) with `Authorization: Bearer <MCP_API_KEY>`
- **Exposed tools:**
  - `append_to_google_doc` — `document` (Doc ID or URL), `content`, `heading` (Heading 2), `add_timestamp`, `separator` (`none` | `newline` | `horizontal_rule`), `dry_run`
  - `send_email` — `to`, `subject`, `body`, `body_format` (`text` | `html`), `cc`/`bcc`, `reply_to`, `dry_run`

**Depends on:** P3 (valid `pulse.md`)  
**Unlocks:** problem-statement “done”  
**Problem mapping:** Google Docs via MCP (`append_to_google_doc`); Gmail via MCP (`send_email`, with `dry_run` preview); no custom Google REST in this repo  
**Eval:** [`eval.md` → P4 — MCP delivery](eval.md#p4--mcp-delivery) (mostly manual) then [`End-to-end`](eval.md#end-to-end-project-evaluation).  
**Edge cases:** [`edgecase.md` → P4](edgecase.md#p4--mcp-delivery) — MCP disconnected / 401 auth, blank `PULSE_EMAIL_TO` or `PULSE_DOC_ID`, `dry_run` before live send, Doc ≠ `pulse.md`.

### P4.1 Connect Cursor to deployed `gmail_gdoc_MCP`

1. Verify the Vercel deployment is healthy: `GET https://<your-vercel-domain>/health` returns `200 OK`.
2. Add the remote MCP server to Cursor MCP config (`.cursor/mcp.json` or global Cursor settings — do **not** commit `MCP_API_KEY`):

```json
{
  "mcpServers": {
    "gmail-gdoc-mcp": {
      "url": "https://<your-vercel-domain>/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_API_KEY>"
      }
    }
  }
}
```

3. Reload MCP servers in Cursor and confirm both `append_to_google_doc` and `send_email` appear as available tools.
4. Add `PULSE_DOC_ID` (the target Google Doc ID or full Docs URL, matching `ALLOWED_DOC_IDS` if set on Vercel) to `.env` (and `.env.example`), alongside `PULSE_EMAIL_TO`.

### P4.2 Delivery payloads (Python)

`src/deliver/`:

- `docs_payload.py` — builds the exact arguments for `append_to_google_doc`:
  - `document`: from config/env `PULSE_DOC_ID` (refuse if empty)
  - `heading`: `Groww Review Pulse — {week_id}`
  - `content`: `pulse.md` body
  - `add_timestamp`: `true`
  - `separator`: `"horizontal_rule"`
- `gmail_payload.py` — builds the exact arguments for `send_email`:
  - `to`: `[PULSE_EMAIL_TO]` from config/env (refuse if empty)
  - `subject`: `{subject_prefix} — {week_id}`
  - `body`: `headline` from `pulse.json` as intro + top 3 theme lines + Google Doc URL (`https://docs.google.com/document/d/{doc_id}/edit`), **or** full pulse if URL missing. No extra LLM call here — the headline was written in P3.5 (template headline in fallback mode)
  - `body_format`: `"text"`
  - `dry_run`: `true` by default in the payload so the operator/agent previews before live send
- Write `data/runs/{week_id}/deliver_docs.json` and `data/runs/{week_id}/deliver_gmail.json` so the Cursor agent has a stable, tool-ready contract
- **Do not** implement Google API clients or OAuth in this repo

Idempotency: `append_to_google_doc` appends a dated Heading 2 section (`Groww Review Pulse — {week_id}`) separated by a horizontal rule into the shared weekly pulse Google Doc, so every weekly run is cleanly archived in one document.

### P4.3 Operator / agent runbook

Add `docs/mcp-delivery.md` (or a README section) with exact steps:

1. Confirm `gmail-gdoc-mcp` is connected in Cursor (`GET /health` is 200 and tools `append_to_google_doc` + `send_email` are visible)
2. Run `python -m src.pipeline run --lookback-weeks 10` (and `python -m src.pipeline deliver` to emit payload JSONs)
3. Confirm `data/runs/{week_id}/pulse.md`, `deliver_docs.json`, and `deliver_gmail.json` exist and `errors.json` does not
4. Agent prompt (copy-paste):

```text
Using the gmail-gdoc-mcp server:
1. Read data/runs/{week_id}/deliver_docs.json and call `append_to_google_doc`
   (run with dry_run: true first if testing, then dry_run: false).
   Record the doc_id and doc_url in data/runs/{week_id}/manifest.json.
2. Read data/runs/{week_id}/deliver_gmail.json and call `send_email`
   with dry_run: true first to preview the recipient, subject, and body.
   Only call `send_email` with dry_run: false after I confirm.
   Save the email message/delivery status into manifest.json.
Do not use Google REST APIs directly.
```

5. Review the appended Google Doc section and the `dry_run` email preview
6. Confirm live `send_email` (`dry_run: false`) to self/alias (`PULSE_EMAIL_TO`) — or if `gmail_gdoc_MCP` is later extended with a `create_draft` tool, prefer creating a draft instead

### P4.4 Manifest fields (minimum)

After delivery, `data/runs/{week_id}/manifest.json` records:

```json
{
  "week_id": "2026-W11",
  "doc_url": "https://docs.google.com/document/d/.../edit",
  "doc_id": "...",
  "email_to": "you@example.com",
  "email_dry_run": false,
  "email_message_id": "..."
}
```

Python may write placeholders (`null`) after P3; the agent fills URLs/ids after MCP tool calls succeed.

### P4.5 Delivery gates (manual + recorded)

- [ ] `gmail-gdoc-mcp` connected in Cursor (`GET /health` 200, bearer auth valid)
- [ ] Google Doc section appended with Heading 2 `Groww Review Pulse — {week_id}`, non-empty, matches `pulse.md`
- [ ] No PII visible in Google Doc or email
- [ ] `send_email` previewed with `dry_run: true` before live send; recipient = configured self/alias (`PULSE_EMAIL_TO`)
- [ ] Email body contains pulse **or** clear Google Doc link

### P4.6 Failure UX

If MCP server is unreachable, returns `401` (bad/missing `MCP_API_KEY`), or returns `isError: true` (e.g. `VALIDATION_ERROR`, rate limit, or `ALLOWED_DOC_IDS` mismatch): print/runbook message “Check `gmail-gdoc-mcp` connection and env vars on Vercel, then retry delivery. Local pulse is already valid at `data/runs/{week_id}/pulse.md`.” Do not crash the Python pipeline after a successful P3 — **split CLI**:

- `pipeline run` → through pulse (default)
- `pipeline deliver` → writes `deliver_docs.json` + `deliver_gmail.json` and prints the operator reminder

Could: `pipeline run --deliver` later if a direct HTTP MCP client bridge is added; not required.

### P4 tests

- Payload builders: `append_to_google_doc` payload (`document`, `heading`, `content`, `add_timestamp`, `separator`) and `send_email` payload (`to`, `subject`, `body`, `body_format`, `dry_run=True`)
- Refuse empty `PULSE_EMAIL_TO` or empty `PULSE_DOC_ID` at deliver-payload time
- No `google-api-python-client` / OAuth modules added to `requirements.txt`

### P4 exit criteria

- [ ] Cursor connected to deployed `gmail-gdoc-mcp` on Vercel
- [ ] Valid pulse appended to Google Doc **via `append_to_google_doc` MCP tool**
- [ ] Email previewed (`dry_run: true`) and delivered to self/alias **via `send_email` MCP tool**
- [ ] Runbook (`docs/mcp-delivery.md`) exists; no custom Google REST in repo
- [ ] Problem-statement success checklist can be ticked

**Eval gate:** Complete P4 Must (P4-M1…M10) with **evidence**: Google Doc URL/screenshot and Gmail delivery/preview screenshot. Then tick eval **E2E-1…E2E-8** and the audience skim. Project demo “done” = P4 Pass + E2E Pass. P5 can overlap after that.

**Edge gate:** Walk EC-P4-01 (MCP off / 401), 03 (blank `PULSE_EMAIL_TO`/`PULSE_DOC_ID`), 06/07 (`dry_run` preview before live send — never auto-send without confirmation), 10, 11, 12. Then edgecase **E2E** (sparse week, no invented filler quotes).

---

## Phase 5 — Hardening

**Goal:** Re-runnable weekly, explainable, documented.

**Depends on:** P3; should complete after first successful P4  
**Unlocks:** maintenance  
**Eval:** [`eval.md` → P5 — Hardening](eval.md#p5--hardening) then **Master sign-off**.  
**Edge cases:** [`edgecase.md` → P5](edgecase.md#p5--hardening--ops) — two week_ids, pytest offline, stale `errors.json`.

### P5.1 Manifest & observability

Per run `data/runs/{week_id}/manifest.json`:

- timestamps (start/end, per-stage durations)
- review counts in / after filter / after scrub
- rating histogram
- theme histogram + severity scores
- taxonomy / lexicon version (`theme.taxonomy_version`)
- `compose_mode` (`llm` / `template_fallback` + reason), model name, `pulse_compose.md` version or hash, input/output token counts
- gate results
- `doc_url`, `gmail_draft_id` if present

Info-level logs for each stage name + counts only.

### P5.2 Retries and resilience

- LLM compose: invalid JSON or failed grounding → 2 retries, then template fallback
- Quote / length validation fail: 1 tighten pass (shorter summaries / trim quotes)
- Public client fail: fall back to file
- Delivery isolated from generation (already P4)

### P5.3 README (must for handoff)

Operator-facing:

- What the project is (link problem statement)
- Setup: Python 3.11+, venv, `pip install -r requirements.txt`, copy `.env.example`
- How to obtain a **public** review export into `data/raw/`
- `python -m src.pipeline run --lookback-weeks 10`
- MCP delivery steps (link P4 runbook)
- Constraints: public-only, PII, theme caps, word cap
- What “done” looks like (Doc + draft)

### P5.4 Test suite completeness

- Privacy, normalize, validators, lexicon assign, theme cap, payload builders
- One golden-file test: frozen fixture → expected theme ids **and** validator pass (fully offline; mocked LLM for compose)
- `pytest` green without network

### P5.5 Could (defer freely)

- Stratified sampling if volume is huge
- SQLite instead of JSON
- Week-over-week theme delta in pulse (“KYC 12 → 40”)
- Pulse template in Google Docs
- CI workflow

### P5 exit criteria

- [x] Second weekly-style run with `--week` or new lookback does not clobber unclear files (per-`week_id` dirs)
- [x] README + runbook sufficient for a teammate
- [x] Manifest explains the pulse
- [x] No secrets in git

**Done (2026-12-18):** `src/manifest.py` `RunRecorder` writes `data/runs/{week_id}/manifest.json` on every run (ok or failed): per-stage timings, counts, normalize drops, privacy flags, rating + theme histograms, taxonomy version, compose mode/reason/model/prompt hash/tokens, gate results, artifact paths; delivery fields from `pipeline deliver` survive re-runs. Stage logs are counts-only. P5.2 retries/fallbacks were already in place (LLM 2 retries → template, one tighten pass, public client → file). README rewritten for operators. `tests/test_p5_hardening.py`: manifest, EC-P5-01/02/03 week isolation, golden fixture (theme ids + validators, mocked LLM and template). Suite: 200 passed offline.

**Eval gate:** Complete P5 Must (P5-M1…M6), including `pytest` with no network / no LLM key (compose mocked or in template mode). Fill eval **Master sign-off**. Handoff Pass = P0–P5 Must Pass + E2E Pass.

**Edge gate:** EC-P5-01 and EC-P5-04 Handled; tick edgecase phase sign-off table.

---

## File ownership by phase

| Path | P0 | P1 | P2 | P3 | P4 | P5 |
|------|----|----|----|----|----|----|
| `configs/default.yaml` | create | tweak ingest | privacy knobs | theme/pulse knobs | email | — |
| `src/models.py` | create | — | `pii_flags` optional | Pulse/Theme | deliver ids | Manifest |
| `src/pipeline.py` | stub | ingest+normalize | +privacy | +theme+pulse | +payloads | +manifest |
| `src/ingest/` | empty | implement | — | — | — | fallback polish |
| `src/normalize/` | empty | implement | — | — | — | — |
| `src/privacy/` | empty | — | implement | used by validate | used pre-deliver | — |
| `src/theme/` | empty | — | — | taxonomy+lexicon+assign | — | taxonomy bump |
| `src/pulse/` | empty | — | — | quotes+compose payload+grounding+fallback+validate | — | length retry |
| `src/llm/` | empty | — | — | client for the one compose call | — | retries + token logging |
| `prompts/` | gitkeep | — | — | `pulse_compose.md` | — | versioning |
| `src/deliver/` | empty | — | — | — | payloads+runbook helper | — |
| `tests/` | smoke | ingest | privacy | theme/pulse | payloads | golden |
| `docs/mcp-delivery.md` | — | — | — | — | create | — |
| `README.md` | stub | — | — | — | link runbook | complete |

---

## Suggested implementation order inside each phase

Work **vertical slices** only after P0. After each numbered step, **stop**: handle that phase’s [`edgecase.md`](edgecase.md) S1/S2, then sign off in [`eval.md`](eval.md), then continue.

1. **P0** all tasks (half day) → edge P0 → eval P0
2. **P1.1 + P1.3 + tests**, then P1.4 gate, then P1.2 if time → edge P1 fixtures → eval P1; start regression pack
3. **P2** scrubber + tests, wire into pipeline → edge P2 PII cases → eval P2
4. **P3.7 validators first** (TDD **from edgecase quote/length/shape IDs**), then lexicon assign + rank, then quote pick + template compose (the fallback), then the LLM compose call + grounding checks with a mocked client → edge P3 mock battery → eval P3
5. **P4** payloads + runbook, then execute MCP once on a passing pulse → edge P4 (MCP off, draft-not-send) → eval P4 + E2E + edge E2E
6. **P5** README, manifest, retry polish → edge P5 week isolation → eval P5 + master sign-off

Validators-before-compose avoids painting a pulse that cannot pass gates. Edges-before-eval avoids a happy-path Pass that dies on `[]`. Eval-before-next-phase avoids building P4 on an illegal pulse.

---

## P6 — Web UI & Read-Only API (Single Source of Truth)

**Goal:** Provide a clean, read-only web dashboard backed by a FastAPI layer over `data/runs/` and `data/cleaned/` so stakeholders can inspect findings across multiple weeks without leaving the project's privacy and taxonomy boundaries.

### Implemented Backend (`src/api/`)
- `src/api/analytics.py` — Pure data-loading and aggregation helpers over PII-scrubbed artifacts:
  - **Week index & detail:** Lists saved weekly runs (`data/runs/{week_id}/`) and serves `pulse.json`, all ≤5 theme summaries, window metadata, and read-only MCP delivery status (`doc_url`, `email_sent_at`).
  - **Multi-week theme frequency (`last X weeks`):** Joins `themes.json` (`review_id -> theme_id`) with `submitted_at` ISO weeks in `data/cleaned/*.json` to plot per-ISO-week frequency and average rating across the 5 locked themes.
  - **One-level-deeper theme drill-down:** Uses `find_hits()` from `src/theme/lexicon.py` to break any theme into matched sub-topic phrases (e.g., `ipo`, `sip`, `kyc`, `withdrawal` inside `investing_ux`), 1★–5★ rating distribution, and paginated PII-scrubbed reviews filterable by rating or sub-topic.
- `src/api/main.py` — FastAPI app (`uvicorn src.api.main:app`) exposing `/health`, `/api/weeks`, `/api/weeks/{week_id}`, `/api/analytics/themes?weeks={X}`, and `/api/weeks/{week_id}/themes/{theme_id}` with `CORS_ORIGINS` and `DATA_DIR` env support.
- `tests/test_api.py` — Automated endpoint and analytics tests (`4 passed`).

### Frontend (`frontend/` — Next.js or Vite React on Vercel)
- **Week Selector Dropdown:** Switch between historical weekly pulses.
- **Weekly Pulse View:** Headline, top 3 themes, 3 verbatim quotes, 3 grounded actions, and read-only MCP delivery links.
- **Multi-Week Theme Frequency Chart:** Interactive range selector (`Last X weeks`) plotting the 5 fixed themes.
- **Theme Drill-Down Drawer:** Sub-topic phrase breakdown, 1★–5★ histogram, and filterable PII-scrubbed review feed.
- **Strict boundary:** No non-functional buttons, no auth/login screens, no arbitrary theme editing, and zero PII.

---

## Definition of done (project)

Prove this with [`eval.md` End-to-end](eval.md#end-to-end-project-evaluation) **and** [`edgecase.md` E2E](edgecase.md#e2e--product-edge-cases-after-p4) (especially sparse week / no invented quotes), not only the boxes below.

Matches problem-statement success checklist:

| Checklist item | Phase that proves it |
|----------------|----------------------|
| Reviews imported for ~8–12 weeks from public sources only | P1 |
| ≤5 themes clustered; top 3 in the pulse | P3 |
| One-page note: themes + 3 verbatim quotes + 3 actions (≤250 words) | P3 |
| No PII in any artifact | P2 + P3.7 + P4 review |
| Pulse written to Google Docs via MCP | P4 |
| Draft email to self/alias via Gmail MCP | P4 |

Plus architecture bar:

- [ ] No Google OAuth/REST client in this repo
- [ ] Fail closed on quote hallucination / PII / gate failure
- [ ] Week-keyed artifacts under `data/runs/{week_id}/`

---

## Risks → phase actions

| Risk | Handle in |
|------|-----------|
| No public dump yet | P1 fixture; swap real export before demo |
| Public client blocked | P1.2 fallback to file |
| Invented / non-verbatim quotes | P3.4 code pick + P3.7 `verbatim` |
| >5 themes | Fixed taxonomy + P3.2 hard cap in code |
| Keyword misses / false positives | Re-audit lexicon; optional P3.8 embeddings |
| LLM invents numbers / features / quotes in actions | P3.5 grounding checks → retry → template fallback |
| LLM unavailable or key missing | P3.5 template fallback; pulse still valid |
| Pulse >250 words | P3.7 + one tighten pass |
| MCP not connected | P4 runbook; local pulse still valid |
| PII in free text | P2 + pulse re-scan |
| Sparse weeks | P1.4; widen lookback inside 8–12 |

---

## Out of scope (do not build)

- Play Console / authenticated scraping
- Auto-**send** Gmail (draft only)
- Custom Google API client as primary integration
- Slack, Jira integrations
- More than 5 cluster themes or more than 3 pulse themes
- Storing reviewer identities “for later”

---

## First command after clone (target end state)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # then set LLM_API_KEY, LLM_MODEL, PULSE_EMAIL_TO
# place public export in data/raw/
python -m src.pipeline run --lookback-weeks 10
# then follow docs/mcp-delivery.md
```
