/**
 * TRINETRA NSE FII/DII diagnostic relay.
 * Isolated experiment only: it does not write data.json or trigger scans.
 * NSE may also block Cloudflare egress; deployment health is not upstream success.
 */
const ALLOWED_HOSTS = new Set(["www.nseindia.in", "www.nseindia.com"]);
const ALLOWED_PATHS = new Set(["/", "/reports/fii-dii", "/api/fiidiiTradeReact"]);

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff"
    }
  });
}

function allowedTarget(raw) {
  let target;
  try { target = new URL(raw); } catch { return null; }
  if (
    target.protocol !== "https:" ||
    !ALLOWED_HOSTS.has(target.hostname) ||
    target.port || target.username || target.password ||
    target.search || target.hash ||
    !ALLOWED_PATHS.has(target.pathname)
  ) return null;
  return target;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ ok: true, service: "trinetra-nse-fii-dii-relay", mode: "diagnostic_only" });
    }
    if (url.pathname !== "/proxy" || request.method !== "GET") {
      return json({ ok: false, error: "not_found" }, 404);
    }

    const expected = env.NSE_RELAY_TOKEN || "";
    const supplied = request.headers.get("x-proxy-token") ||
      (request.headers.get("authorization") || "").replace(/^Bearer\\s+/i, "");
    if (!expected || supplied !== expected) return json({ ok: false, error: "unauthorized" }, 401);

    const target = allowedTarget(url.searchParams.get("url") || "");
    if (!target) return json({ ok: false, error: "target_not_allowed" }, 400);

    const headers = new Headers();
    for (const name of ["accept", "accept-language", "user-agent", "referer", "cookie"]) {
      const value = request.headers.get("x-upstream-" + name);
      if (value) headers.set(name, value);
    }
    headers.set("user-agent", headers.get("user-agent") ||
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36");

    try {
      const upstream = await fetch(target.toString(), {
        method: "GET",
        headers,
        redirect: "manual"
      });
      const responseHeaders = new Headers({
        "cache-control": "no-store",
        "content-type": upstream.headers.get("content-type") || "application/octet-stream",
        "x-upstream-status": String(upstream.status),
        "x-upstream-host": target.hostname
      });
      const cookies = typeof upstream.headers.getSetCookie === "function"
        ? upstream.headers.getSetCookie()
        : (upstream.headers.get("set-cookie") ? [upstream.headers.get("set-cookie")] : []);
      for (const cookie of cookies) responseHeaders.append("x-upstream-set-cookie", cookie);
      const location = upstream.headers.get("location");
      if (location) responseHeaders.set("x-upstream-location", location);
      return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
    } catch (error) {
      return json({ ok: false, error: "upstream_fetch_failed", detail: String(error).slice(0, 240) }, 502);
    }
  }
};
