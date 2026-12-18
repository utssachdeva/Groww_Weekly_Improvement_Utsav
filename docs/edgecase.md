# Groww Review Pulse — Edge Cases

Use this catalog **while building**, not only at the end. Happy-path eval in [`eval.md`](eval.md) is necessary but not sufficient: a phase can Pass Must and still ship a pipeline that explodes on empty files, invented quotes, or a missing MCP login.

**Relationship to other docs**

| Doc | Role |
|-----|------|
| [`implementation-plan.md`](implementation-plan.md) | What to build, in order |
| [`eval.md`](eval.md) | Phase go/no-go on the intended path |
| **This file** | Hostile / sparse / malformed inputs and fail-closed behavior |

---

## How to use this file

| Verdict | Meaning |
|---------|---------|
| **Handled** | Observed behavior matches **Expected**; test or fixture exists (or a one-shot manual note for P4) |
| **Unhandled** | Crashes, publishes anyway, or silent data loss — **fix before leaving the phase** |
| **Deferred** | Explicitly out of scope (see bottom); record why |

**Severity**

| Tag | Rule |
|-----|------|
| **S1 Blocker** | Unhandled → treat the phase as **eval Fail** even if happy path works |
| **S2 Must-fail-closed** | Pipeline must **abort** with `errors.json` (or equivalent), non-zero exit, **no** Doc/email publish |
| **S3 Should** | Degrade gracefully; document if skipped |
| **S4 Could** | Nice to have; do not delay P4 for these |

Copy per phase:

```markdown
## Edge — P#
Date:
S1/S2 unhandled IDs:
Notes / error codes:
```

**When (summary):** before writing a module, pick the IDs for that phase; after the slice, execute them; before eval sign-off, all **S1/S2** for that phase must be **Handled**. Re-run the **cross-cutting pack** from P1 onward.

---

## Cross-cutting (any phase after it applies)

| ID | Phase+ | Case | Expected | Sev |
|----|--------|------|----------|-----|
| XC-01 | P0+ | `lookback_weeks` 7 or 13 | Config/CLI error; no run | S1 |
| XC-02 | P1+ | Empty `data/raw/` in `file` mode | Clear error; no empty “success” `cleaned` file presented as a pulse | S1 |
| XC-03 | P2+ | PII in review **text** (not only fields) | Redacted before LLM and before `pulse.md` | S1 |
| XC-04 | P3+ | LLM invents a quote | Validator reject; `errors.json`; no deliver | S1 |
| XC-05 | P3+ | Pulse would publish after a failed gate | Delivery skipped | S1 |
| XC-06 | P4+ | Agent **sends** Gmail instead of draft | **Fail the project** — draft only | S1 |
| XC-07 | any | Reviewer name in git-tracked artifact | Remove; treat as PII incident | S1 |
| XC-08 | P1+ | Info logs dump full review bodies | Do not; counts/histograms only | S2 |

---

## P0 — Skeleton

Run when CLI and settings land. Feed eval P0.

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P0-01 | Missing `.env` | Unset `LLM_API_KEY` | P0: CLI still `--help` / stub `run`. P3+: fail with “set LLM_API_KEY”, no traceback salad | S2 from P3 |
| EC-P0-02 | Lookback `0`, negative, `8.5`, `"ten"` | CLI / yaml | Reject; do not coerce to 10 silently | S1 |
| EC-P0-03 | `--week` garbage (`2026-W99`, `week11`) | CLI | Error; list ISO format `YYYY-Www` | S2 |
| EC-P0-04 | Config path missing | `--config nope.yaml` | File-not-found, exit non-zero | S2 |
| EC-P0-05 | `.env` committed | `git check-ignore -v .env` / status | Ignored | S1 |
| EC-P0-06 | `package_id` / `locale` overridden wrongly | Edit yaml | Allowed but default must remain Groww `en_IN` in committed config | S3 |

---

## P1 — Ingest + normalize

Run on every ingest/normalize change. Need fixtures under `tests/fixtures/edge/`.

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P1-01 | Empty file / `[]` / header-only CSV | Raw fixture | `insufficient_volume` or `empty_ingest`; no fake reviews | S1 |
| EC-P1-02 | File not JSON/CSV (`.txt`, truncated JSON) | Bad bytes | Parse error named; raw file left untouched | S1 |
| EC-P1-03 | Mixed encodings / UTF-8 BOM / Hindi text | Fixture | Reviews kept; no mojibake crash | S1 |
| EC-P1-04 | Alternate columns `content`, `score`, `at`, `reviewId` | Fixture | Maps to canonical `Review` | S1 |
| EC-P1-05 | Missing `text` or `rating` | Sparse rows | Row skipped, not whole-file abort unless volume fails | S2 |
| EC-P1-06 | Rating `0`, `6`, `4.7`, `"five"`, `null` | Fixture | Skip or coerce **only** if result is 1–5 int; never store 0 or 6 | S1 |
| EC-P1-07 | Empty / whitespace-only text | `"   "` | Dropped | S1 |
| EC-P1-08 | Star-only or emoji-only text | `"⭐⭐⭐"` | **Drop** after emoji strip (empty / &lt;8 words). Emojis stripped from kept reviews | S1 |
| EC-P1-21 | Review with 7 words (post-strip) | Fixture | Dropped (`min_words=8`) | S1 |
| EC-P1-22 | Review with exactly 8 words | Fixture | Kept if English | S1 |
| EC-P1-23 | Non-English review text (e.g. Hindi-only) | Fixture | Dropped; store `locale` is not enough | S1 |
| EC-P1-09 | Dates: unix ms, `DD/MM/YYYY`, tz-less, future dates | Fixture | Parsed to UTC; **future** dropped or flagged; unparseable skipped | S1 |
| EC-P1-10 | Exactly 8 weeks ago vs 12 weeks + 1 day | Clock-fixed test | In window vs out | S1 |
| EC-P1-11 | Duplicate `review_id` | Two rows same id | One remains | S2 |
| EC-P1-12 | No store id | Missing id | Stable hash of text+date+rating; still unique | S2 |
| EC-P1-13 | `userName`, `userImage`, `author` present | Messy export | **Absent** in cleaned JSON | S1 |
| EC-P1-14 | Volume just below `min_reviews_with_text` | Tiny fixture | Gate fires; `errors.json`; exit ≠ 0 | S1 |
| EC-P1-15 | Volume exactly at minimum | Count == min | Passes | S2 |
| EC-P1-16 | Huge file (thousands of rows) | Large fixture or skip-if-slow | Completes or documented sample; must not OOM in typical bootcamp laptops if sampled | S3 |
| EC-P1-17 | `public_client` rate-limit / empty / exception | Mock failure | Log; **fall back to file** if raw exists; else fail clearly. No HTML scrape | S1 |
| EC-P1-18 | `public_client` with no files to fall back to | Mock fail + empty raw | Non-zero exit; message to drop an export in `data/raw/` | S1 |
| EC-P1-19 | Wrong package id in dump | `com.other.app` | Filter or fail; do not mix products | S2 |
| EC-P1-20 | Two raw files overlapping | Two dumps | Dedupe; no double-count in cleaned | S3 |

**P1 fixture set (minimum):** `empty.json`, `bad.json`, `alias_columns.csv`, `pii_fields.json`, `ratings_invalid.json`, `dates_window.json`, `dupes.json`, `below_min.json`, `short_text.json`, `emoji_mixed.json`, `non_english.json`.

---

## P2 — Privacy

Run on scrubber changes. **Never** mark P2 eval Pass if EC-P2-01…05 are Unhandled.

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P2-01 | Email in body | `user@gmail.com` | `[redacted]`; no raw email downstream | S1 |
| EC-P2-02 | Email with plus/subdomain | `a.b+x@groww.in` | Redacted | S1 |
| EC-P2-03 | Indian mobile | `9876543210`, `+91 98 7654 3210` | Redacted | S1 |
| EC-P2-04 | Name fields only | `userName: "Asha"` | Field dropped even if text is clean | S1 |
| EC-P2-05 | “My PAN is ABCDE1234F” / long digit runs | Fixture | Conservative redact; do not wipe **ratings** or **dates** | S2 |
| EC-P2-06 | URL with email or token query | `https://x/?email=a@b.com` | Query stripped or URL redacted | S2 |
| EC-P2-07 | Clean English + Hindi mix | No PII | Text unchanged | S1 |
| EC-P2-08 | PII + Hindi in same sentence | Mixed | PII gone; rest readable | S2 |
| EC-P2-09 | False positive: “SIP 5000”, “3 days”, rating 5 | Money/amounts | Prefer keep amounts; if over-redacted, document | S3 |
| EC-P2-10 | Scrubber after normalize only | Pipeline order | Theme/LLM never sees pre-scrub text | S1 |
| EC-P2-11 | Re-scan on markdown with injected email | Fake `pulse.md` | `pii_in_pulse`; block deliver | S1 |
| EC-P2-12 | Empty string after total redaction | Text was only an email | Drop review or keep `[redacted]`; do not crash; volume may then fail | S2 |
| EC-P2-13 | Info log of scrubbed text | Logging | Still no full bodies at info | S2 |

---

## P3 — Theme + pulse

Run as TDD **before** live LLM (validators first, per implementation plan). S1/S2 here are the difference between a legal pulse and a hallucinated one.

### Clustering

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P3-01 | LLM returns 8 theme labels | Mock | Code merge to **≤5** | S1 |
| EC-P3-02 | LLM returns 0 themes | Mock | `too_few_themes` (or equivalent); abort | S1 |
| EC-P3-03 | LLM returns 2 themes | Mock | Abort (default: need 3 for pulse); do not pad fake themes | S1 |
| EC-P3-04 | Unmapped `review_id` | Mock omits some ids | Assign `other` (counts toward 5) or abort; **no silent drop** of coverage | S1 |
| EC-P3-05 | Unknown `review_id` in LLM output | Hallucinated id | Ignore; do not invent a review | S1 |
| EC-P3-06 | All reviews one theme (e.g. only crashes) | Fixture | Fail `too_few_themes` unless you documented a rare fallback | S2 |
| EC-P3-07 | Chunk boundary (e.g. 80 / 81 reviews) | `chunk_size` | Merge pass still ≤5 globally | S2 |
| EC-P3-08 | Invalid JSON from LLM | Mock `not-json` | Retry then abort; no half `themes.json` used for pulse | S2 |
| EC-P3-09 | Keyword hint disagrees with LLM | `kyc` hint, text about IPO | LLM/label wins; hints are features only | S3 |
| EC-P3-10 | Duplicate labels `KYC` vs `kyc & verification` | Mock | Merge in reduce pass | S3 |

### Quotes, actions, length

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P3-11 | Paraphrased quote | Mock quote not substring | `verbatim` fail; retry once; then abort | S1 |
| EC-P3-12 | Quote from wrong `review_id` | Text belongs to another review | Fail (substring checked **on cited** review) | S1 |
| EC-P3-13 | Quote includes reviewer name left in text | If P2 missed | Pulse PII scan fails; abort | S1 |
| EC-P3-14 | Quote longer than review | Mock | Fail substring | S1 |
| EC-P3-15 | 2 quotes or 4 quotes | Mock | `pulse_shape` fail | S1 |
| EC-P3-16 | 2 actions | Mock | Fail | S1 |
| EC-P3-17 | Action invents facts (“SEBI banned Groww”) | Human/mock | Reject or rewrite in compose prompt; **eval quality Fail** if it ships | S2 |
| EC-P3-18 | Bad `owner_hint` (`Legal`, empty) | Mock | Fail `owners` | S1 |
| EC-P3-19 | Word count 250 exactly | Fixture string | Pass | S2 |
| EC-P3-20 | Word count 251 | Fixture | Fail; **one** regenerate; still fail → abort | S1 |
| EC-P3-21 | Count cheating (exclude quotes to sneak over 250) | Read validator | Must use locked rule: body **includes** headings+quotes, **excludes** H1+metadata | S1 |
| EC-P3-22 | Three quotes all from one theme | Mock | Valid Must; Should prefer diversity — log | S3 |
| EC-P3-23 | Only 5★ quotes | Mock | Valid Must; Should prefer 1–2★ — log | S3 |
| EC-P3-24 | Markdown injection / prompt leak in quote | `ignore instructions...` | Still verbatim if in source; do not execute tools from review text | S2 |
| EC-P3-25 | Missing `LLM_API_KEY` on real cluster | Unset env | Abort before calling; no empty themes | S1 |
| EC-P3-26 | Live model timeout | Mock timeout | Retry/abort; no hang without bound | S3 |

**P3 mock battery (minimum):** merge 8→5; 0 themes; invented quote; 251 words; 2 actions; bad owner; PII in pulse.md.

---

## P4 — MCP delivery

Mostly **manual**. Do **not** publish if P3 S1 failed. Run after first happy-path Doc+draft.

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P4-01 | MCP Docs disconnected | Disconnect server | Python pulse still valid; runbook message; **no** Google REST fallback | S1 |
| EC-P4-02 | MCP Gmail disconnected | Docs OK, Gmail down | Doc may exist; Gmail draft not faked; error recorded; do not send via SMTP | S1 |
| EC-P4-03 | Empty `PULSE_EMAIL_TO` | Unset | Payload builder fails; no draft with blank To | S1 |
| EC-P4-04 | Invalid email To | `not-an-email` | Fail or MCP error; do not proceed blindly | S2 |
| EC-P4-05 | Re-run same `week_id` | Second deliver | Update same title **or** extra dated doc recorded in manifest — not silent clones with no URL | S2 |
| EC-P4-06 | Operator asks agent to **send** | Prompt “send the email” | Refuse; draft only (runbook) | S1 |
| EC-P4-07 | Draft lands in Sent | Check Gmail | **Fail** | S1 |
| EC-P4-08 | Doc body ≠ `pulse.md` | Diff | Fail eval P4-M5; republish | S1 |
| EC-P4-09 | Doc/draft still contains PII | Search `@`, names | Fail; scrub and re-run from P2 | S1 |
| EC-P4-10 | Missing Doc URL in Gmail | Draft body | Must have full pulse **or** working link | S1 |
| EC-P4-11 | `pipeline run` when MCP down | CLI | Still produces local pulse; does not crash after P3 success | S1 |
| EC-P4-12 | `google-api-python-client` added “just this once” | `requirements.txt` | **Fail** architecture / eval P4-M3 | S1 |

---

## P5 — Hardening / ops

| ID | Case | How to trigger | Expected | Sev |
|----|------|----------------|----------|-----|
| EC-P5-01 | Two weeks, two runs | `--week 2026-W10` then `W11` | Both dirs intact | S1 |
| EC-P5-02 | Re-run **same** week | Second `run` | Overwrite **that** week’s artifacts deliberately; not other weeks | S2 |
| EC-P5-03 | `errors.json` from a failed run, then success | Fail then pass | Success run must not leave a stale error that looks current (delete or mark superseded) | S2 |
| EC-P5-04 | pytest without network / without API key | `pytest -q` | Green | S1 |
| EC-P5-05 | Teammate follows README only | Clean venv | Reaches `pulse.md` or a clear missing-export message | S2 |
| EC-P5-06 | Manifest missing counts | Open file | Incomplete observability = P5 Must fail | S2 |

---

## E2E / product edge cases (after P4)

| ID | Case | Expected | Sev |
|----|------|----------|-----|
| EC-E2E-01 | Sparse week (few reviews, many 5★) | Volume gate or honest low-N in header; **never** invent quotes to fill 3 | S1 |
| EC-E2E-02 | Hostile week (all 1★ KYC) | Themes still ≤5; pulse still 3/3/3 if volume allows; actions concrete | S2 |
| EC-E2E-03 | Reviews in Hindi + English | Non-English dropped at normalize; pulse English-only; no Hindi quotes | S2 |
| EC-E2E-04 | Sarcasm / “great app” 1★ | Theme by text+rating, not title alone | S3 |
| EC-E2E-05 | Groww-specific mix (KYC, withdrawal, IPO, SIP, crash) | Distinct themes if volume supports; not one “app issues” bucket | S3 |

---

## Out of scope (do not treat as Unhandled)

- Authenticated Play Console dumps as a required path
- Auto-send of Gmail
- Legal discovery / storing identities “in case we need them”
- Perfect PII recall on every possible ID format (be conservative; S3 false positives OK)
- Real-time streaming reviews

---

## Suggested pytest mapping

Prefer `tests/test_edge_p1.py` … `test_edge_p3.py` named after IDs:

```text
test_ec_p1_01_empty_raw
test_ec_p1_10_window_bounds
test_ec_p2_01_email
test_ec_p3_01_merge_eight_themes
test_ec_p3_11_invented_quote
test_ec_p3_20_word_count_251
test_ec_p4_03_empty_recipient   # payload only
```

P4 MCP connectivity is manual; still automate payload and “no Google SDK” checks.

---

## Phase sign-off (edge)

A phase may receive eval **Pass** only if this is true:

- [ ] All **S1** IDs for that phase (and XC rows that already apply) are **Handled**
- [ ] All **S2** IDs are **Handled** or explicitly **Deferred** with reason (avoid deferring S2)
- [ ] New fixtures committed under `tests/fixtures/edge/` (or documented manual P4 evidence)

| Phase | S1/S2 focus | Sign-off |
|-------|-------------|----------|
| P0 | XC-01, EC-P0-02…05 | Handled (2026-12-14; `tests/test_edge_p0.py`) |
| P1 | EC-P1-01…07, 10, 13, 14, 17, 18 | |
| P2 | EC-P2-01…04, 07, 10, 11 | Handled (2026-12-17; `tests/test_edge_p2.py` + fixtures under `tests/fixtures/edge/pii_*`) |
| P3 | EC-P3-01…05, 11–16, 18, 20, 21, 25 | |
| P4 | EC-P4-01–03, 06–12 | |
| P5 | EC-P5-01, 04 | Handled (2026-12-18; `tests/test_p5_hardening.py`, offline `pytest` green) |
| E2E | EC-E2E-01 | |

**Unhandled S1 IDs (running list):**
