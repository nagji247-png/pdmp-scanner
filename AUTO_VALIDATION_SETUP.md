# TRINETRA Auto Validation setup

## GitHub Actions
The master controller runs every 15 minutes, on manual dispatch, and after the listed production workflows complete. Its report is uploaded as the `trinetra-auto-validation-report` artifact for 90 days.

Readiness requires:
- A successful PDMP Scan no older than 45 minutes.
- A successful Verify Published Pages Data Freshness run no older than 45 minutes.
- Repository `data.json` updated within 45 minutes.
- On weekdays, the PDMP Scan Watchdog must have a recent successful heartbeat even when `data.json` is fresh. This catches a silently inactive schedule before a recovery is needed. The controller uses a 15-minute freshness window during 08:30–16:55 IST and a 40-minute window outside that period, matching the watchdog's 5-minute / 30-minute schedule. On weekends, the weekday watchdog gate is not required.

The watchdog check is diagnostic and read-only: it reports a missing or stale recovery run as a blocker but does not dispatch workflows or change production data.

A BLOCKED report does not modify or replace the last published production score. Even READY_FOR_REVIEW is only a freshness-gate result; this read-only controller always sets `score_update_allowed` to false. The existing production scoring and publication pipeline remains separate and unchanged. Experimental research workflows are monitored separately and do not automatically promote experimental components.

## Cloudflare Worker health check
The repository does not contain the Worker source or its deployment configuration. Do not add account tokens or KV credentials to source files.

After the existing `trinetra-drawing-api` Worker exposes a public, read-only health endpoint that verifies both the Worker and its `DRAWINGS` KV binding, add this GitHub Actions repository variable:

- Name: `CLOUDFLARE_HEALTH_URL`
- Value: the exact HTTPS URL of that health endpoint.

The endpoint must return HTTP 200 and JSON:
```json
{"status":"ok","kv":"ok"}
```

The controller reports `NOT_CONFIGURED` until the variable is set. It reports `HEALTHY` only when both Worker and KV checks pass. Cloudflare drawing storage is ancillary to market-data scoring, so its outage is reported but does not by itself authorize or block a market score update.

Never place a Cloudflare API token in this variable. If a future deployment workflow needs an API token, store it as a GitHub Actions secret and use the minimum required permissions.


### Watchdog cadence audit

When published data is stale on a weekday, the controller checks both the latest successful Watchdog run and the number of successful scheduled-event Watchdog runs in the preceding 60 minutes. The rolling-hour minimum is 8 during the 08:30–16:55 IST market window and 2 outside it. Manual dispatches and recovery-triggered runs do not count as proof of cron cadence. A single recent run therefore cannot make the watchdog gate pass. This remains read-only and never dispatches workflows or changes production scores.
