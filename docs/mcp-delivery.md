# MCP delivery runbook (Phase 4)

Python builds the pulse and the exact MCP tool arguments. The Cursor agent calls the deployed **gmail-gdoc-mcp** server to append the pulse to a Google Doc and email it. This repo never calls Google APIs, never stores Google OAuth tokens, and never sends mail over SMTP.

| | |
|---|---|
| MCP server source | [utssachdeva/gmail_gdoc_MCP](https://github.com/utssachdeva/gmail_gdoc_MCP) |
| Vercel project | [utsav-388e/gmail-gdoc-mcp](https://vercel.com/utsav-388e/gmail-gdoc-mcp) |
| MCP endpoint | `https://gmail-gdoc-mcp.vercel.app/mcp` (Streamable HTTP, `Authorization: Bearer <MCP_API_KEY>`) |
| Health | `https://gmail-gdoc-mcp.vercel.app/health` → `{"status":"ok"}` |
| Tools used | `append_to_google_doc`, `send_email` |

## One-time setup

1. **API key.** Set `MCP_API_KEY` (the same value configured on Vercel) as a Windows user environment variable, then restart Cursor:

   ```powershell
   [Environment]::SetEnvironmentVariable("MCP_API_KEY", "<value from Vercel>", "User")
   ```

   `.cursor/mcp.json` reads it via `${env:MCP_API_KEY}`, so the key is never committed.

2. **Enable the server.** Cursor → Settings → MCP: confirm `gmail-gdoc-mcp` is enabled and lists `append_to_google_doc` and `send_email`.

3. **Target Doc and recipient.** In `.env`:

   ```text
   PULSE_EMAIL_TO=you@example.com
   PULSE_DOC_ID=<Google Doc ID or full https://docs.google.com/document/d/.../edit URL>
   ```

   The Google account authorized on the MCP server must have edit access to that Doc. If `ALLOWED_DOC_IDS` or `ALLOWED_RECIPIENT_DOMAINS` is set on Vercel, the Doc ID and recipient must be on those lists.

## Weekly run

1. Check the server: `curl https://gmail-gdoc-mcp.vercel.app/health`
2. Build the pulse:

   ```bash
   python -m src.pipeline run --lookback-weeks 10
   ```

3. Confirm `data/runs/{week_id}/pulse.md` exists and `errors.json` does not.
4. Build the MCP payloads:

   ```bash
   python -m src.pipeline deliver --week {week_id}
   ```

   This writes, under `data/runs/{week_id}/`:

   - `deliver_docs.json`: `append_to_google_doc` arguments (heading `Groww Review Pulse — {week_id}`, content = `pulse.md`, timestamp, horizontal-rule separator)
   - `deliver_gmail.json`: `send_email` arguments (To = `PULSE_EMAIL_TO`, subject `Groww Weekly Pulse — {week_id}`, body = headline + top 3 themes + Doc link, `dry_run: true`)
   - `manifest.json`: `doc_id`, `doc_url`, `email_to`, plus `null` slots the agent fills in

   `deliver` refuses to write payloads if `PULSE_EMAIL_TO` or `PULSE_DOC_ID` is empty or invalid, the run has `errors.json`, or the pulse or email body contains PII.

5. Paste this prompt into the Cursor agent (replace `{week_id}`):

   ```text
   Deliver the Groww review pulse for {week_id} using the gmail-gdoc-mcp MCP server only.
   Do not use Google REST APIs, SMTP, or any other mail path.

   1. Read data/runs/{week_id}/deliver_docs.json and call `append_to_google_doc`
      with exactly its "arguments". On success, set "doc_appended_at" (UTC ISO time)
      in data/runs/{week_id}/manifest.json.
   2. Read data/runs/{week_id}/deliver_gmail.json and call `send_email` with exactly
      its "arguments" (dry_run: true). Show me the preview: to, subject, body.
   3. Stop and wait. Only after I reply "confirm send", call `send_email` again with
      the same arguments and dry_run: false. Record "email_dry_run": false,
      "email_message_id", and "email_sent_at" in manifest.json.
   If any tool returns isError, a 401, or the server is unreachable, stop and show me
   the error_code and hint. Do not retry through another channel.
   ```

6. Open `doc_url` from the manifest and check that the new section matches `pulse.md` and shows no reviewer names, emails, or IDs.
7. Approve the live send only after reviewing the dry-run preview. The recipient must be your own address or alias.

## When delivery fails

The pulse in `data/runs/{week_id}/pulse.md` stays valid; `pipeline run` never depends on MCP. Fix the cause and repeat step 5.

| Symptom | Likely cause | Fix |
|---|---|---|
| Tools missing in Cursor | Server disabled or `MCP_API_KEY` env var not visible to Cursor | Set the env var, restart Cursor, re-enable the server |
| `401` | Wrong or missing bearer key | Match `MCP_API_KEY` to the Vercel env var |
| `/health` not `ok` | Deployment down | Redeploy on Vercel |
| Google auth error from tool | Expired `TOKEN_BLOB_B64` on Vercel | Re-run `mcp-productivity auth` in the MCP repo, update `TOKEN_BLOB_B64`, redeploy |
| `VALIDATION_ERROR` on Doc | Doc not in `ALLOWED_DOC_IDS` or no edit access | Fix `PULSE_DOC_ID` or the allowlist |
| Rate limit error | `EMAIL_RATE_LIMIT_PER_HOUR` / `DOC_APPEND_RATE_LIMIT_PER_HOUR` hit | Wait and retry |

## Re-running the same week

`append_to_google_doc` only appends, so a second delivery adds a second dated `Groww Review Pulse — {week_id}` section. Before re-delivering, check `doc_appended_at` and `email_sent_at` in `manifest.json`; re-running `deliver` preserves those fields.
