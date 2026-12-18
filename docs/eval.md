# Groww Review Pulse — Phase Evaluation

Use this document to **pass or fail each phase** before starting the next. Criteria come from [`problemstatement.md`](problemstatement.md), [`architecture.md`](architecture.md), and [`implementation-plan.md`](implementation-plan.md).

A phase **passes** only if every **Must** item is Pass. **Should** items affect quality score, not the go/no-go gate. **Could** items are ignored for phase pass.

---

## How to evaluate

| Verdict | Meaning |
|---------|---------|
| **Pass** | Must criteria met; evidence attached; safe to start the next phase |
| **Fail** | Any Must missed; fix before proceeding |
| **Conditional** | Must met with a documented exception (e.g. Path B stubbed); next phase allowed only if the exception is listed in the scorecard |

**Roles:** Operator (you) runs checks. Reviewer (teammate/instructor) confirms evidence.

**Evidence pack per phase:** commands run, test output, artifact paths, screenshots only where this doc asks (P4).

**Scoring (optional, for bootcamp grading):** each phase 0–5 quality points on Should items. Project score = phase gates (all Pass) + quality average. **Do not** trade a failed Must for extra Should points.

```text
Evaluate P_n → all Must Pass? ──no──► Fail (stay on P_n)
                         │
                        yes
                         ▼
              Record Should scores + exceptions
                         ▼
                    Unlock P_n+1
```

**Always-on constraints (any phase can Fail the whole project if violated):**

- No store-login scrape / Play Console private APIs / ToS-violating automation
- No Google OAuth/REST client as the primary Docs/Gmail path
- No reviewer PII in committed or delivered artifacts
- No invented review quotes

---

## Scorecard template (copy per phase)

```markdown
## Eval — P#
Date:
Evaluator:
Git / commit (if any):
Week_id (if applicable):

Must: Pass / Fail
Should score: /5
Exceptions:
Evidence:
Notes:
```

---

## P0 — Skeleton

**Unlocks P1 only if this section Passes.**

### Must

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P0-M1 | Layout matches plan | Tree vs architecture §17 / implementation P0.1 | `configs/`, `src/` packages, `data/*/.gitkeep`, `tests/`, `.env.example`, `.gitignore`, `requirements.txt` exist |
| P0-M2 | CLI runs | `python -m src.pipeline --help` | Exit code 0; help text visible |
| P0-M3 | Config loads | Load `configs/default.yaml` | `package_id=com.nextbillion.groww`, `locale=en_IN`, `lookback_weeks=10` |
| P0-M4 | Lookback clamped | Unit test or manual invalid config | Values **7** and **13** rejected; 8–12 accepted |
| P0-M5 | Models exist | Inspect `src/models.py` | `Review` has required fields; identity fields not part of cleaned model |
| P0-M6 | Secrets not committed | Inspect `.gitignore` + git status | `.env` ignored; `.env.example` has empty placeholders only |
| P0-M7 | Data dumps ignored | `.gitignore` | `data/raw/*`, `data/cleaned/*`, `data/runs/*` ignored except `.gitkeep` |
| P0-M8 | Tests collect | `pytest` | Collection succeeds (tests may be few) |

### Should

| ID | Check | 5 = excellent |
|----|--------|----------------|
| P0-S1 | CLI flags `--lookback-weeks`, `--week`, `--ingest-mode`, `--config` | All present and documented in `--help` |
| P0-S2 | README stub explains how to install | Clone → venv → pip in ≤5 lines |
| P0-S3 | `run` computes `week_id` even if stages are stubs | ISO week printed |

### Automated

```bash
python -m src.pipeline --help
pytest -q
```

### Fail examples

- Live API keys in the repo
- `lookback_weeks: 6` accepted
- Missing `src/pipeline.py`

### P0 sign-off

- [x] All Must Pass
- [x] Should score: 5 / 5
- [x] **Pass**

Date: 2026-12-14  
Evidence: `python -m src.pipeline --help` (exit 0); `python -m src.pipeline run --lookback-weeks 10` prints `week_id=2026-W50` and `not implemented`; `pytest -q` → 35 passed.  
Should: flags in `--help` (P0-S1), README setup (P0-S2), ISO `week_id` on stub `run` (P0-S3).

---

## P1 — Ingest + normalize

**Problem statement:** import ~8–12 weeks of public reviews.

### Must

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P1-M1 | File ingest works | Run pipeline or ingest module on fixture/export | `data/cleaned/{week_id}.json` written |
| P1-M2 | Canonical schema | Open cleaned JSON | Each record has `review_id`, `package_id`, `rating`, `title`, `text`, `submitted_at`, `locale`, `source` |
| P1-M3 | Window | Spot-check dates vs lookback | All `submitted_at` in `[now − lookback, now]` (or explicit `--week` window) |
| P1-M4 | Empty text dropped | Fixture with blank body | Not in cleaned output |
| P1-M5 | Ratings valid | Fixture with 0 / 6 / `"five"` | Invalid skipped or coerced only if 1–5 |
| P1-M6 | Identity dropped | Messy fixture with `userName` / `author` | Those keys absent in cleaned JSON |
| P1-M7 | Volume gate | Tiny fixture `< min_reviews_with_text` | Non-zero exit; `errors.json` with `insufficient_volume` |
| P1-M8 | Public-only | Code review of `src/ingest/` | No login, cookies-from-browser, Play Console, or HTML scrape workaround |
| P1-M9 | Tests | `pytest` for ingest/normalize | Mapping, window, dedupe, identity drop, volume gate covered |

### Should

| ID | Check | 5 = excellent |
|----|--------|----------------|
| P1-S1 | Path B public client **or** explicit stub + file fallback | Clear error; no silent empty success |
| P1-S2 | Raw dump cached under `data/raw/` before parse | Timestamped file exists after public_client run |
| P1-S3 | Column adapter handles `content`/`score`/`at` aliases | CSV and JSON fixtures both work |
| P1-S4 | Dedupe by `review_id` / stable hash | Duplicates collapsed |

### Manual

- Confirm fixture **or** real public export is used; synthetic fixture is OK to pass P1 tests, but **demo/final ingest** needs a real public export (record exception if still synthetic).

### Automated

```bash
pytest tests/ -k "ingest or normalize" -q
python -m src.pipeline run --lookback-weeks 10 --ingest-mode file
```

Inspect `data/cleaned/{week_id}.json` count and date min/max.

### Fail examples

- Reviews older than 12 weeks kept with default lookback
- `userName` still in cleaned JSON
- Selenium/login scrape

### P1 sign-off

- [ ] All Must Pass
- [ ] Real public export used: Yes / No (exception: __)
- [ ] Should score: __ / 5
- [ ] **Pass / Fail / Conditional**

---

## P2 — Privacy

**Problem statement:** no PII in any artifact.

### Must

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P2-M1 | Scrubber on path | Pipeline order | Normalize → **privacy** → (no LLM yet / theme) |
| P2-M2 | Emails redacted | Fixture `"email me at a@b.com"` | Token `[redacted]` (or config token); no raw email |
| P2-M3 | Phones redacted | Fixture with mobile-like number | Redacted |
| P2-M4 | Name fields gone | `userName` in raw | Absent downstream |
| P2-M5 | Clean text unchanged | Fixture without PII | Identical `text` |
| P2-M6 | Re-scan hook | Function callable on a string / markdown | `pii_in_pulse` (or equivalent) when email injected into fake `pulse.md` |
| P2-M7 | Tests | `pytest` privacy | Email, phone, name, clean-text, mixed language |
| P2-M8 | Logging | Info log sample | No full review bodies at info level |

### Should

| ID | Check | 5 = excellent |
|----|--------|----------------|
| P2-S1 | Long numeric / account-like IDs redacted | Conservative patterns without wiping all numbers (ratings, dates OK) |
| P2-S2 | Hindi/English mixed review keeps non-PII words | Readable after scrub |
| P2-S3 | `pii_flags` recorded | Sidecar or wrapper lists which rules fired |
| P2-S4 | Grammatical redaction | `"Call me at [redacted]"` not empty string |

### Manual

- Open one cleaned file and search for `@`, `userName`, 10+ digit runs. Any hit → Fail unless justified (e.g. order id already redacted).

### Automated

```bash
pytest tests/ -k "privacy or pii or scrub" -q
```

### Fail examples

- LLM called on unscrubbed reviews
- Emails in `data/cleaned/`
- Re-scan hook missing

### P2 sign-off

- [x] All Must Pass
- [x] Spot-check cleaned file: no PII
- [x] Should score: 5 / 5
- [x] **Pass** (2026-12-17 re-run on live n=1115; `pytest` privacy/edge P2; `privacy.json` audit; cleaned spot-check no emails/`userName`; only `@groww` brand mentions)

---

## P3 — Theme + pulse

**Problem statement:** ≤5 themes; pulse with top 3, 3 verbatim quotes, 3 actions, ≤250 words.

Evaluate **P3a / P3b / P3c** together; all Must must Pass.

### Must — themes (P3a)

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P3-M1 | Artifact | Path | `data/runs/{week_id}/themes.json` exists |
| P3-M2 | Cap | Count themes | `len(themes) ≤ 5` **in code**, not only in the prompt |
| P3-M3 | Coverage | Every `review_id` | Mapped to a theme (including `other`) |
| P3-M4 | Scrubbed input only | Client wrapper / logs | LLM payload has no identity fields; text already scrubbed |
| P3-M5 | Merge cap | Unit test 8 labels → 5 | Hard merge works with **mocked** LLM |

### Must — pulse (P3b)

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P3-M6 | Artifacts | Paths | `pulse.json` and `pulse.md` exist |
| P3-M7 | Shape | Parse JSON | Exactly **3** `top_themes`, **3** `quotes`, **3** `actions` |
| P3-M8 | Template | Read `pulse.md` | Sections: Top themes, What users said, Three actions; week_id in title |
| P3-M9 | Owners | Actions | `owner_hint` ∈ {Product, Support, Growth} |
| P3-M10 | Prompts committed | `prompts/` | `theme_cluster.md`, `theme_merge.md`, `pulse_compose.md` with no-invent-quotes rule |

### Must — validators (P3c)

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P3-M11 | Verbatim | Each quote vs cited review | Quote is a **contiguous substring** of that review’s scrubbed `text` |
| P3-M12 | Length | Word count rule | Body ≤250 words **including** headings and quotes, **excluding** H1 and metadata line |
| P3-M13 | Privacy scan | Inject email into pulse | Validator fails `pii_in_pulse`; delivery must not run |
| P3-M14 | Fail closed | Invented quote / 2 actions / 251 words | Tests expect rejection; `errors.json`; **non-zero** exit; no pretend success |
| P3-M15 | CI without network | `pytest` mocked LLM | Green without live API |

### Should

| ID | Check | 5 = excellent |
|----|--------|----------------|
| P3-S1 | Quotes span different top themes | Ideally 1 per theme |
| P3-S2 | Prefer 1–2★ pain quotes | Not only 5★ marketing |
| P3-S3 | Actions grounded | No facts absent from themes/quotes |
| P3-S4 | Keyword hints only as features | Themes not hardcoded solely from keywords |
| P3-S5 | Scannable | Leadership can read in &lt;2 minutes; no walls of text |
| P3-S6 | One length regenerate then abort | Documented retry |

### Quality rubric for the written pulse (human, 1–5)

Score only if Must pass.

| Question | 1 | 3 | 5 |
|----------|---|---|---|
| Themes reflect Groww (KYC, withdrawals, SIP/IPO, app bugs, etc.) | Generic (“bad app”) | Mix of specific + vague | Specific, distinct, ranked |
| Quotes feel real and useful | Truncated nonsense | OK | Vivid, fair, attributed via `review_id` only |
| Actions are concrete | “Improve UX” | Somewhat actionable | Owner + next step a team could start this week |

Average of three rows → contribution to P3 Should score.

### Automated

```bash
pytest tests/ -k "theme or pulse or validat" -q
python -m src.pipeline run --lookback-weeks 10
```

Then mechanically check:

- `len(themes) ≤ 5`
- pulse shape 3/3/3
- word count
- substring quotes (script or pytest)

### Manual

- Read `pulse.md` once as Leadership: can you name the three issues and three next steps without scrolling twice?
- Confirm quotes were not paraphrased.

### Fail examples

- Six themes in `themes.json`
- Quote not in source text
- Pulse 300 words marked successful
- Live API required for unit tests

### P3 sign-off

- [ ] All Must Pass
- [ ] Pulse quality (human): __ / 5
- [ ] Should score: __ / 5
- [ ] **Pass / Fail**

---

## P4 — MCP delivery

**Problem statement:** Google Docs via MCP; Gmail **draft** to self/alias via MCP.

This phase is **mostly manual**. Automated checks cover payloads and “no Google SDK” only.

### Must

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P4-M1 | Payloads | `deliver_docs.json` / `deliver_gmail.json` (or equivalent) | Title `Groww Review Pulse — {week_id}`; Gmail subject prefix + week; body = pulse or placeholder for URL |
| P4-M2 | Recipient | Config / env | `PULSE_EMAIL_TO` required; empty → fail payload build |
| P4-M3 | No Google REST in repo | `requirements.txt` + `src/deliver/` | No `google-api-python-client`, no custom OAuth |
| P4-M4 | Runbook | `docs/mcp-delivery.md` or README | Copy-paste agent prompt; draft-not-send; MCP-only |
| P4-M5 | Docs MCP | Open the Doc | Non-empty; content matches `pulse.md`; created/updated **via MCP** |
| P4-M6 | Gmail MCP | Gmail UI | Message in **Drafts**, not Sent; To = configured address |
| P4-M7 | Pointer | Draft body | Full pulse **or** working Doc link |
| P4-M8 | PII | Read Doc + draft | No usernames, emails of reviewers, device IDs |
| P4-M9 | Split CLI | `pipeline run` vs deliver | Successful pulse does not crash if MCP is disconnected; operator told how to retry delivery |
| P4-M10 | Manifest ids | `manifest.json` | `doc_url` and `gmail_draft_id` (or recorded by hand once) |

### Should

| ID | Check | 5 = excellent |
|----|--------|----------------|
| P4-S1 | Idempotent week title | Re-run updates same Doc instead of duplicates (if MCP allows search) |
| P4-S2 | Draft is skimmable | Short intro + link; not a broken dump |
| P4-S3 | Auth-missing message | Explicit “connect Docs and Gmail MCP…” |

### Evidence required (attach)

1. Screenshot or URL of Google Doc (title visible)
2. Screenshot of Gmail **Drafts** (subject + To visible; not Sent)
3. Note: MCP server names used (Docs, Gmail)
4. Confirmation: no send was triggered by the agent

### Automated

```bash
pytest tests/ -k "deliver or payload or gmail or docs" -q
```

Grep/review `requirements.txt` for Google API clients.

### Fail examples

- Email **sent** automatically
- Doc filled via a handmade Google API script as the primary path
- Draft missing To / missing link and missing pulse body
- PII in the Doc

### P4 sign-off

- [ ] All Must Pass
- [ ] Evidence attached (Doc + Drafts)
- [ ] Problem-statement checklist ticked
- [ ] Should score: __ / 5
- [ ] **Pass / Fail**

---

## P5 — Hardening

**Goal:** a teammate can re-run weekly without you.

### Must

| ID | Check | How to verify | Pass if |
|----|--------|---------------|---------|
| P5-M1 | Manifest | `data/runs/{week_id}/manifest.json` | Timestamps, counts, theme histogram, model/prompt version, gate results |
| P5-M2 | Week isolation | Two runs different `--week` or week_ids | Separate dirs; no silent overwrite of the other week |
| P5-M3 | README | Read as a new operator | Setup, public export, `pipeline run`, MCP link, constraints, definition of done |
| P5-M4 | Tests offline | `pytest` with network disabled or no keys | Green |
| P5-M5 | No secrets in git | Status + `.gitignore` | `.env` and dumps untracked |
| P5-M6 | Fail closed still holds | Re-run P3 validator tests | Still reject invented quotes / PII |

### Should

| ID | Check | 5 = excellent |
|----|--------|----------------|
| P5-S1 | LLM JSON retries (2) | Code + test or log |
| P5-S2 | Quote retry then abort | Code path exists |
| P5-S3 | Public client → file fallback | Documented and/or tested |
| P5-S4 | Info logs are counts-only | Sample log file |
| P5-S5 | Golden fixture test | Frozen input → validator pass with mock LLM |

### Manual

Hand README + fixture (or anonymized export) to a teammate (or yourself on a clean venv). Time to first valid `pulse.md`. **Pass bar:** they succeed without Slack-thread archaeology.

### Fail examples

- Second run deletes the first week’s `pulse.md`
- README missing MCP steps
- Tests need a live LLM key

### P5 sign-off

- [ ] All Must Pass
- [ ] Teammate dry-run: Yes / No
- [ ] Should score: __ / 5
- [ ] **Pass / Fail**

---

## End-to-end (project) evaluation

Run **after P4 Pass** (P5 can be in progress). This is the problem-statement definition of done.

| ID | Requirement | Evidence | Pass |
|----|-------------|----------|------|
| E2E-1 | Reviews ~8–12 weeks, public only | Cleaned JSON date range + ingest code review | ☐ |
| E2E-2 | ≤5 themes; pulse top 3 | `themes.json` + `pulse.md` | ☐ |
| E2E-3 | 3 verbatim quotes, 3 actions, ≤250 words, scannable | Validator + human read | ☐ |
| E2E-4 | No PII in cleaned, pulse, Doc, email | Spot search + Doc/draft read | ☐ |
| E2E-5 | Pulse in Google Docs via MCP | Doc URL | ☐ |
| E2E-6 | Gmail draft to self/alias via MCP | Drafts screenshot | ☐ |
| E2E-7 | MCP-first; no bespoke Google REST | `requirements.txt` + `src/deliver/` | ☐ |
| E2E-8 | Fail closed | Tests for bad quotes / PII / volume | ☐ |

**Project Pass:** all E2E boxes checked **and** P0–P4 Must Pass. P5 Must Pass required for **handoff Pass**; without P5 the demo may still Pass E2E with a **Conditional** (undocumented ops).

### Human acceptance (audiences)

Read the Doc as each audience; 1–5.

| Audience | Question | Score |
|----------|----------|-------|
| Product / Growth | Can I pick a fix from the three actions? | |
| Support | Do quotes match language I should use? | |
| Leadership | One-page health check without raw reviews? | |

Average ≥ 3 recommended for demo quality (Should, not Must).

---

## Regression pack (run every phase after P1)

Minimum commands:

```bash
pytest -q
python -m src.pipeline --help
```

After P3, also:

```bash
python -m src.pipeline run --lookback-weeks 10
```

Confirm no `errors.json` **or** that failures are intentional gate tests.

**Never regress:**

- Identity fields in cleaned JSON
- Quotes not substring-matched
- Auto-send email
- Lookback outside 8–12 without error

---

## Master sign-off

| Phase | Date | Must | Should /5 | Verdict |
|-------|------|------|-----------|---------|
| P0 Skeleton | 2026-12-14 | Pass | 5 | Pass |
| P1 Ingest | | | | |
| P2 Privacy | 2026-12-17 | Pass | 5 | Pass |
| P3 Theme + pulse | | | | |
| P4 MCP delivery | | | | |
| P5 Hardening | | | | |
| E2E | | — | — | |

**Final:** Pass / Fail / Conditional  

**Exceptions:**  

**Evaluator:**  
