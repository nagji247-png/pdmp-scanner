# Google Trends Cloudflare relay

This is an optional, authenticated edge relay for the existing real Google Trends
requests. It is **not** a data provider and cannot guarantee that Google will
accept requests from Cloudflare. The scanner must continue to validate Google
source timestamps and show unavailable when Google returns 429 or unusable data.

## Deploy

1. In Cloudflare, create or open the Worker intended for TRINETRA.
2. Replace its Hello World source with `worker.js` from this folder.
3. Add a Worker secret named `GOOGLE_TRENDS_PROXY_TOKEN` with a long random value.
4. Deploy and verify `https://<worker-host>/health` returns
   `{"ok":true,"service":"trinetra-google-trends-relay"}`.
5. Keep the token private. It will later be stored as a GitHub Actions secret named
   `GOOGLE_TRENDS_PROXY_TOKEN`; the Worker URL will be a repository variable named
   `GOOGLE_TRENDS_PROXY_URL`.

## Relay contract

- `GET /proxy?url=<URL-encoded-https://trends.google.com/trends/...>`
- `POST /proxy?url=<URL-encoded-https://trends.google.com/trends/...>`
- Caller authentication: `Authorization: Bearer <token>`
- Optional upstream headers are passed as `x-upstream-accept`,
  `x-upstream-content-type`, `x-upstream-user-agent`,
  `x-upstream-referer`, and `x-upstream-cookie`.
- Upstream status is returned in `x-upstream-status`; upstream cookies, when
  present, are relayed in `x-upstream-set-cookie`.
- Only HTTPS requests to `trends.google.com` under `/trends/` are allowed.
- Responses are never cached by this Worker.

## Important

This relay alone does not change the production scanner. The Python transport
must be integrated and tested against live Google responses before the scanner
uses it. Do not add the GitHub token or Worker URL to source code. A successful
health check proves only that the Worker is deployed—not that Google Trends
requests are accepted.
