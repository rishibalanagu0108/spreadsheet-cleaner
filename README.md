# Spreadsheet Cleaner

A private, single-owner Excel review tool. Upload an .xlsx workbook, select a worksheet, confirm its source, review proposed edits and download a new copy. Check **Remember rule** on a text edit to reuse it on later uploads.

## Run locally

Use Python 3.13 or 3.14 in a virtual environment.

```sh
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8785 --no-access-log
```

Open http://127.0.0.1:8785. Rules live in data/rules.db by default. Set CLEANER_DB to choose a different location.

## RecallDesk

Register a dedicated agent in your personal RecallDesk account and issue a Read + Write key. Set RECALLDESK_API_KEY in the server environment. RECALLDESK_MCP_URL defaults to https://recalldesk-api.duckdns.org/mcp/http. Use HTTPS for any override.

The cleaner sends the source and worksheet names for rule discovery. Only explicitly remembered text changes send column names and before/after values. Use a stable source name across uploads. The default source is the filename stem. Keep sensitive values out of saved rules.

The cleaner verifies matches against SQLite and calls add_memories with infer false. Without a key, rules remain local. After configuring a key, use **Retry memory sync** on a pending rule. Save failures leave the export available.

## Hosted frontend

Vercel serves the static UI. The browser calls the EC2 API directly over HTTPS under /cleaner/. Caddy forwards requests from the approved public IP and production origin to the loopback service. The RecallDesk key stays on EC2. Anyone sharing the approved public IP can use the cleaner.

For a new deployment, use the production origin in deploy/Caddyfile and the matching API URL in static/app.js. Replace REPLACE_WITH_OWNER_IP on the server with the owner's current public IP. Validate and reload Caddy. Update the server config when the public IP changes. Keep the generated configuration outside Git.

## Private deployment

The app has no account registration. Bind the published port to loopback only. Keep the environment file outside the repository with mode 0600. Create a persistent data directory owned by UID 1000.

```sh
docker build -t spreadsheet-cleaner .
docker run -d --name spreadsheet-cleaner --restart unless-stopped \
  --env-file "$HOME/.config/spreadsheet-cleaner.env" \
  -v "$HOME/spreadsheet-cleaner-data:/data" \
  -p 127.0.0.1:8785:8785 spreadsheet-cleaner
ssh -N -L 8785:127.0.0.1:8785 ubuntu@your-host
```

Open http://127.0.0.1:8785 through the tunnel. Back up the SQLite database before changing hosts.

## Tests

Install pytest and playwright alongside the runtime dependencies. The browser test uses locally installed Chrome.

```sh
python -m pip install pytest playwright
python -m pytest -q
```

## Workbook scope

Use plain tabular .xlsx files with unique headers in row one. Limits are 10 MB compressed, 50 MB expanded and 250,000 cells. The cleaner rejects several unsupported features including macros, drawings, tables and merged cells. Review complex workbooks separately. Row deletion is blocked when formulas exist. Dates and duplicate removals require explicit choices.
