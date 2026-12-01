# TRINETRA External Watchdog

This is a **separate** Cloudflare Worker. It does not read, modify, or bind to
`trinetra-drawing-api` or `TRINETRA_DRAWING_LINKS`.

## What it does

- Cloudflare Cron invokes this Worker every five minutes.
- The Worker sends the GitHub `external-watchdog-heartbeat` repository event.
- A separate GitHub relay workflow dispatches the existing
  `PDMP Scan Watchdog` workflow.
- The existing Watchdog remains responsible for deciding whether a recovery
  PDMP scan is actually needed. The external relay does not run a market scan
  itself and does not call Google Trends directly.

## Required configuration

Cloudflare Worker secrets/settings:

- `GH_REPOSITORY_TOKEN`: a GitHub fine-grained token restricted to
  `nagji247-png/pdmp-scanner`, with **Contents: read and write** permission
  (repository_dispatch requires repository contents write access).
- `GITHUB_REPOSITORY`: set in `wrangler.toml`; no secret required.

GitHub Actions deployment configuration:

- Secret `CLOUDFLARE_API_TOKEN`: Cloudflare API token limited to this account's
  Workers Scripts edit/deploy permissions.
- Variable `CLOUDFLARE_ACCOUNT_ID`: the Cloudflare account ID.

Run the **Deploy TRINETRA External Watchdog Worker** workflow manually after
these settings are configured. The deployment workflow sets the GitHub token
as a Worker secret; it is not written to source or logs.

## Validation

- `GET /health` returns a minimal service status and does not expose secrets.
- Cron is configured for every five minutes.
- GitHub Actions records each accepted external heartbeat as a dedicated
  `repository_dispatch` run.
- Auto Validation must independently verify those successful heartbeat runs.
- No production score, dashboard file, existing Worker, or existing KV binding
  is changed by this component.

## Operational limits

Cloudflare Cron is an independent scheduler from GitHub Actions, but it is
still an external service dependency. If Cloudflare or its Worker is unavailable,
the existing GitHub scheduled Watchdog remains as the secondary path.
