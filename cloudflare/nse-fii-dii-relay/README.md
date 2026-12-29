# TRINETRA NSE FII/DII diagnostic relay

This is a separate, diagnostic-only Cloudflare Worker. It is not the Google Trends relay, drawing API, or external watchdog. It never writes to GitHub or `data.json`.

## Deploy as a NEW Worker

1. In Cloudflare Dashboard, create a new Worker named `trinetra-nse-fii-dii-relay`.
2. Deploy this folder's `worker.js` (or use Wrangler with this `wrangler.toml`).
3. Add a Worker secret named `NSE_RELAY_TOKEN` with a long random value.
4. Keep the Worker URL and token private. Do not paste the token into chat or commit it.
5. First test `GET /health`. This checks only that the Worker is deployed.
6. Test the NSE endpoint using the authenticated `/proxy?url=` endpoint. The response header `x-upstream-status` is the actual NSE HTTP status. A Worker HTTP 200 is not proof of a successful NSE response.

## Diagnostic sequence

Use the same Worker URL and token to request these targets in order:
- `https://www.nseindia.in/`
- `https://www.nseindia.in/reports/fii-dii`
- `https://www.nseindia.in/api/fiidiiTradeReact`

Forward any `x-upstream-set-cookie` values from each response as `x-upstream-cookie` on the next request. Keep the same host for warm-up and API call. Record the actual upstream status, redirect location, and whether the API body is a dated JSON list containing both FII/FPI and DII values.

If NSE returns 403 from Cloudflare too, stop: this relay route is not a viable workaround. Do not write any result into production. If it returns 200 with a valid dated payload, a separate reviewed integration change is still required before production can use it.

## Safety

- Only HTTPS requests to the two NSE hostnames and three exact paths are allowed.
- No arbitrary URL proxying, no caching, no synthetic values, no GitHub credentials.
- This experiment does not alter the existing scanner or dashboard.
