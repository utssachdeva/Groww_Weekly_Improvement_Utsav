# Groww Review Pulse — Problem Statement

## Product context

Build this for the **Groww** platform (Groww Stocks, Mutual Fund, IPO — Apps on Google Play).

| Item | Detail |
|------|--------|
| App | Groww |
| Play Store | [com.nextbillion.groww](https://play.google.com/store/apps/details?id=com.nextbillion.groww&hl=en_IN) |
| Package ID | `com.nextbillion.groww` |
| Locale | `en_IN` |

## Goal

Turn raw mobile-store feedback into a **weekly pulse** the team can scan in minutes: what users care about, what they actually said, and what to do next.

Reviews are already public. The job is to **aggregate, theme, summarize, and deliver** that insight through familiar surfaces:

- **Google Docs** — written weekly pulse
- **Gmail** — draft email you can send yourself

Do this **without** handling credentials or REST wiring yourself (use MCP).

---

## End-to-end flow (definition of done)

1. **Pull** recent Play Store reviews for Groww (within the constraints below).
2. **Cluster** them into a small set of themes and distill a one-page weekly note.
3. **Publish** that note where stakeholders can read it (Google Docs).
4. **Create** a draft email to yourself (or an alias) that contains or links to that pulse (Gmail).

---

## Deliverables

### Weekly one-page pulse

Must include:

- **Top themes** — what people are talking about most
- **Real user quotes** — verbatim snippets from reviews; no invented wording
- **Three action ideas** — concrete next steps grounded in the themes

### Email

Send yourself a **draft** email containing this weekly note (or a clear pointer to it).

### Web Dashboard (Single Source of Truth)

A clean, read-only UI backed by the local/API run artifacts so stakeholders can:

- **Switch weeks** via a dropdown to review historical weekly pulses and delivery status.
- **Track multi-week theme trends** via an analytical chart showing how frequently each of the ≤5 fixed themes occurs over a user-selected range of the last `X` weeks.
- **Drill one level deeper** into any theme to inspect matched sub-topic phrases (from the rule lexicon), 1★–5★ rating distribution, and PII-scrubbed verbatim reviews.

---

## Who this helps

| Audience | Why |
|----------|-----|
| Product / Growth | Prioritize fixes and improvements from real signals |
| Support | Align messaging with what users are actually saying |
| Leadership | One-page health check without drowning in raw reviews |

---

## What you must build

1. **Import reviews** from roughly the last **8–12 weeks** (fields such as rating, title, text, date—whatever the export provides).
2. **Group reviews** into **at most 5 themes** (examples: onboarding, KYC, payments, statements, withdrawals—pick what fits Groww).
3. **Generate a weekly one-page note** with:
   - Top **3** themes (subset of your themes as appropriate)
   - **3** user quotes
   - **3** action ideas
4. **Draft an email** with the note to yourself or an alias.

---

## Integrations: Google Docs & Gmail via MCP

Use **MCP (Model Context Protocol)** servers for Google Docs and Gmail—for example, creating or updating the pulse document and creating the draft message—rather than integrating Google APIs directly.

**Not required as the primary path:** bespoke OAuth client + REST client code.

MCP servers expose tools the agent or app can call; lean on that pattern so Docs and Gmail stay consistent with course tooling and avoid duplicating auth and HTTP plumbing.

> Choose MCP servers or connectors the environment provides for Docs and Gmail. The requirement is **MCP-first**, not “call Google APIs manually.”

---

## Key constraints

| Constraint | Rule |
|------------|------|
| Reviews | Public review exports only — no scraping behind store logins or ToS-violating automation |
| Themes | Maximum **5** themes for clustering; the written pulse highlights the **top 3** |
| Length | Keep the note scannable and **≤250 words** where applicable |
| Privacy | Do **not** include PII — no usernames, emails, device IDs, or other identifiable reviewer data in any artifact (quotes should be anonymous / stripped as needed) |

---

## Success checklist

- [ ] Reviews imported for ~8–12 weeks from public sources only
- [ ] ≤5 themes clustered; top 3 featured in the pulse
- [ ] One-page note: top themes + 3 verbatim quotes + 3 action ideas (≤250 words, scannable)
- [ ] No PII in any artifact
- [ ] Pulse written to Google Docs via MCP
- [ ] Draft email to self/alias via Gmail MCP (body or link to the Doc)
- [ ] Read-only web UI & API serving multi-week pulses, last-`X`-weeks theme frequency chart, and one-level-deeper theme drill-down (zero PII)
