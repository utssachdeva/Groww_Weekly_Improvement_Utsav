# Deployment Guide — Groww Review Pulse

This document covers deploying **Groww Review Pulse** with:

- **Backend (Python API + Pipeline):** [Render](https://render.com)
- **Frontend (Web UI):** [Vercel](https://vercel.com)
- **MCP Delivery Server (`gmail-gdoc-mcp`):** Already deployed on Vercel (`https://gmail-gdoc-mcp.vercel.app/mcp`) — see [`docs/mcp-delivery.md`](docs/mcp-delivery.md)

> **Current repo note:** The core Python pipeline (`src/pipeline.py`, `src/ingest/`, `src/normalize/`, `src/privacy/`, `src/theme/`, `src/pulse/`, `src/deliver/`) and the read-only FastAPI HTTP API (`src/api/main.py`, `src/api/analytics.py`) are implemented. When you add the web UI (`frontend/`), point it at the endpoints below.

### Implemented Backend API Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Render health check (`{"status": "ok"}`) |
| `GET /api/weeks` | Lists available weekly runs (`data/runs/{week_id}/`) newest-first for the week selector dropdown |
| `GET /api/weeks/{week_id}` | Returns `pulse.json`, all ≤5 theme summaries, window stats, and MCP delivery status from `manifest.json` |
| `GET /api/analytics/themes?weeks={X}` | Per-ISO-week frequency & avg rating for each of the 5 fixed themes over the last `X` weeks (`1..52`) |
| `GET /api/weeks/{week_id}/themes/{theme_id}` | One-level-deeper theme drill-down: lexicon sub-topic breakdown, 1★–5★ rating distribution, and paginated PII-scrubbed reviews (supports `rating`, `rating_group`, `subtopic`, `page`, `limit`) |

---

## 1. Architecture Overview

```text
┌──────────────────────────┐        HTTPS (JSON)        ┌────────────────────────────────┐
│   Frontend (Vercel)      │ ─────────────────────────► │   Backend API (Render)         │
│   Next.js / Vite React   │ ◄───────────────────────── │   FastAPI + src/pipeline.py    │
└──────────────────────────┘                            └───────────┬────────────────────┘
                                                                    │
                                           ┌────────────────────────┴────────────────────────┐
                                           ▼                                                 ▼
                              ┌─────────────────────────┐                     ┌──────────────────────────┐
                              │  Groq LLM API           │                     │  gmail-gdoc-mcp (Vercel) │
                              │  openai/gpt-oss-120b    │                     │  Google Docs & Gmail MCP │
                              └─────────────────────────┘                     └──────────────────────────┘
```

---

## 2. Prerequisites

- Code pushed to a GitHub repository connected to both **Render** and **Vercel**.
- **Groq API Key** (`GROQ_API_KEY`) for LLM pulse composition (if omitted, `compose_mode` falls back to template mode).
- **Target Google Doc ID / URL** (`PULSE_DOC_ID`) and **recipient email** (`PULSE_EMAIL_TO`).
- **`MCP_API_KEY`** matching the deployed `gmail-gdoc-mcp` Vercel project (if the backend triggers MCP delivery directly).

---

## 3. Backend Deployment on Render

### 3.1 Create a Render Web Service

1. In the [Render Dashboard](https://dashboard.render.com), click **New +** → **Web Service**.
2. Connect your GitHub repository and select the branch to deploy (e.g., `main`).
3. Configure the service:

| Setting | Value |
|---|---|
| **Name** | `groww-review-backend` |
| **Region** | Choose closest to your users (e.g., Singapore for `en_IN`) |
| **Root Directory** | `.` (repo root, or `backend` if you move Python code there) |
| **Runtime** | `Python 3` |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `uvicorn src.api.main:app --host 0.0.0.0 --port $PORT` |
| **Health Check Path** | `/health` |

> Make sure `fastapi` and `uvicorn[standard]` are added to `requirements.txt` once you add the HTTP API layer.

### 3.2 Backend Environment Variables (Render)

Add these under **Service → Environment → Environment Variables** (never commit `.env`):

| Variable | Required | Example / Default | Notes |
|---|---|---|---|
| `PYTHON_VERSION` | Recommended | `3.11.9` | Pins Python runtime on Render (3.11+) |
| `GROQ_API_KEY` | Yes (for LLM) | `gsk_...` | Either `GROQ_API_KEY` or `LLM_API_KEY` works |
| `LLM_MODEL` | No | `openai/gpt-oss-120b` | Overrides `configs/default.yaml` |
| `LLM_BASE_URL` | No | `https://api.groq.com/openai/v1` | OpenAI-compatible Groq endpoint |
| `PULSE_EMAIL_TO` | Yes | `you@example.com` | Recipient for `deliver_gmail.json` |
| `PULSE_DOC_ID` | Yes | `<Google Doc ID or URL>` | Target Doc for `deliver_docs.json` |
| `MCP_SERVER_URL` | Optional | `https://gmail-gdoc-mcp.vercel.app/mcp` | Only needed if backend calls MCP over HTTP |
| `MCP_API_KEY` | Optional | `<same key as MCP Vercel>` | Bearer token for `gmail-gdoc-mcp` |
| `CORS_ORIGINS` | Yes | `https://your-app.vercel.app` | Comma-separated list of allowed frontend origins |
| `DATA_DIR` | No | `data` | Path to local/mounted data directory (`runs/`, `cleaned/`) |

### 3.3 Persistent Storage for `data/`

Render's default filesystem is **ephemeral** — files written to `data/raw/`, `data/cleaned/`, and `data/runs/` are lost on every deploy or restart.

- **Option A (Simplest on Render):** Attach a **Render Persistent Disk** (requires a paid Starter instance or above) mounted at `/opt/render/project/src/data` (or point your app's data dir to the mount path, e.g., `/var/data`).
- **Option B (Stateless / Free tier):** Store run artifacts (`pulse.md`, `pulse.json`, `themes.json`, `manifest.json`) in external storage (e.g., Supabase / S3 / Cloudflare R2) or treat each run as on-demand.

### 3.4 Optional: Weekly Scheduled Run (Render Cron Job)

To run the pipeline automatically every week without manual triggers:

1. In Render, click **New +** → **Cron Job** connected to the same repo.
2. Set **Schedule** (e.g., `0 4 * * 1` for Mondays at 04:00 UTC / 09:30 IST).
3. Set **Build Command:** `pip install -r requirements.txt`
4. Set **Command:** `python -m src.pipeline run --lookback-weeks 10`
5. Attach the same environment variables as the Web Service.

### 3.5 Optional: Infrastructure as Code (`render.yaml`)

You can optionally commit a `render.yaml` at the repo root for one-click Blueprint deploys:

```yaml
services:
  - type: web
    name: groww-review-backend
    runtime: python
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn src.api.main:app --host 0.0.0.0 --port $PORT
    healthCheckPath: /health
    envVars:
      - key: PYTHON_VERSION
        value: 3.11.9
      - key: LLM_MODEL
        value: openai/gpt-oss-120b
      - key: LLM_BASE_URL
        value: https://api.groq.com/openai/v1
      - key: GROQ_API_KEY
        sync: false
      - key: PULSE_EMAIL_TO
        sync: false
      - key: PULSE_DOC_ID
        sync: false
      - key: CORS_ORIGINS
        sync: false
```

---

## 4. Frontend Deployment on Vercel

### 4.1 Create a Vercel Project

1. In the [Vercel Dashboard](https://vercel.com/new), click **Add New…** → **Project**.
2. Import the same GitHub repository.
3. Configure the project:

| Setting | Value |
|---|---|
| **Framework Preset** | `Next.js` or `Vite` (auto-detected) |
| **Root Directory** | `frontend` |
| **Build Command** | `npm run build` (default) |
| **Output Directory** | `.next` (Next.js) or `dist` (Vite) |
| **Install Command** | `npm install` (default) |

### 4.2 Frontend Environment Variables (Vercel)

Add under **Project → Settings → Environment Variables** (for Production, Preview, and Development):

| Variable | Framework | Value |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | Next.js | `https://groww-review-backend.onrender.com` |
| `VITE_API_URL` | Vite / React | `https://groww-review-backend.onrender.com` |

> Do **not** include a trailing slash in the API URL, and never put `GROQ_API_KEY` or `MCP_API_KEY` in frontend env vars — keep all secrets on Render.

### 4.3 Wire Up CORS

After your first Vercel deploy:

1. Copy your production URL (e.g., `https://groww-review.vercel.app`).
2. Add it to `CORS_ORIGINS` in Render's Environment Variables (include `http://localhost:3000` or `http://localhost:5173` if you test locally against Render).
3. Save and let Render redeploy.

---

## 5. MCP Delivery Server (Already Deployed)

The Google Docs & Gmail MCP server is deployed separately on Vercel:

- **Endpoint:** `https://gmail-gdoc-mcp.vercel.app/mcp`
- **Health:** `https://gmail-gdoc-mcp.vercel.app/health` → `{"status":"ok"}`
- **Runbook:** See [`docs/mcp-delivery.md`](docs/mcp-delivery.md) for token rotation (`TOKEN_BLOB_B64`), allowlists (`ALLOWED_DOC_IDS`, `ALLOWED_RECIPIENT_DOMAINS`), and dry-run delivery steps.

---

## 6. Post-Deployment Verification Checklist

- [ ] **Backend health:** `curl https://<your-render-service>.onrender.com/health` returns `200 OK`.
- [ ] **MCP server health:** `curl https://gmail-gdoc-mcp.vercel.app/health` returns `{"status":"ok"}`.
- [ ] **Frontend loads:** Open `https://<your-vercel-app>.vercel.app` with no console/CORS errors.
- [ ] **Pipeline run works:** Trigger a weekly run from the UI (or API) and confirm `pulse.md`, `pulse.json`, and `themes.json` are generated with no `errors.json`.
- [ ] **Privacy gate intact:** Confirm no reviewer names, emails, phones, or PAN/IDs appear in the rendered pulse.
- [ ] **Delivery dry-run:** Preview the Gmail payload (`dry_run: true`) before approving any live send.

---

## 7. Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| First API request takes 30–60s or times out | Render Free tier spins down after 15 min of inactivity | Retry after wake-up, or upgrade to Render Starter |
| `public_client` ingest times out over HTTP | Scraping `fetch_count: 8000` Play Store reviews exceeds HTTP timeout | Run ingest as a background task / job on Render, or lower `ingest.fetch_count` in `configs/default.yaml` |
| Browser shows CORS error | Frontend Vercel URL missing from `CORS_ORIGINS` on Render | Add exact Vercel origin (including `https://`, no trailing slash) to `CORS_ORIGINS` and redeploy Render |
| Past `data/runs/` disappear after deploy | Render default disk is ephemeral | Mount a Render Persistent Disk or persist run artifacts to external storage |
| Pulse uses template instead of LLM | `GROQ_API_KEY` / `LLM_API_KEY` not set on Render | Add `GROQ_API_KEY` in Render Environment Variables and redeploy |
| `401` from `gmail-gdoc-mcp` | `MCP_API_KEY` mismatch | Match `MCP_API_KEY` to the value configured on the `gmail-gdoc-mcp` Vercel project |
