# Google Trends Cloudflare relay

Dedicated optional relay for real Google Trends requests. Keep `trinetra-drawing-api` unchanged.

## Deploy
1. Open the dedicated `trinetra-google-trends` Worker.
2. Replace its code with `worker.js`, then Save and Deploy.
3. Under Settings → Variables and Secrets, add secret `GOOGLE_TRENDS_PROXY_TOKEN`.
4. Store the same token in GitHub Actions repository secrets under that name.
5. Store the Worker origin in repository variable `GOOGLE_TRENDS_PROXY_URL`.

## Endpoints
- `GET /health`: confirms Worker deployment only.
- `GET|POST /proxy?url=<URL-encoded Google Trends URL>`: authenticated with `X-Proxy-Token` or `Authorization: Bearer <token>`.
- Target must be HTTPS on `trends.google.com` and under `/trends/`.
- Standard upstream headers/cookies are forwarded using `x-upstream-*` headers; upstream status is preserved and exposed as `x-upstream-status`. Response cookies are returned as `x-upstream-set-cookie`.

No caching, no synthetic readings. Google may still return HTTP 429. Python pytrends transport integration and live acceptance testing are separate required steps; do not claim the Trends problem is fixed from a successful /health response.
