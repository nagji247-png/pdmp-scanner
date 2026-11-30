/**
 * TRINETRA Google Trends relay. Dedicated Worker only; never replace drawing API.
 * Google may still rate-limit Cloudflare egress. Never synthesize readings.
 */
const ALLOWED_HOST = "trends.google.com";
const ALLOWED_PATH_PREFIXES = ["/trends/", "/trends/api/"];

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff" }
  });
}
function allowedTarget(raw) {
  let target;
  try { target = new URL(raw); } catch { return null; }
  if (target.protocol !== "https:" || target.hostname !== ALLOWED_HOST || target.port ||
      target.username || target.password ||
      !ALLOWED_PATH_PREFIXES.some(prefix => target.pathname.startsWith(prefix))) return null;
  return target;
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ ok: true, service: "trinetra-google-trends-relay" });
    }
    if (url.pathname !== "/proxy" || !["GET", "POST"].includes(request.method)) {
      return json({ ok: false, error: "not_found" }, 404);
    }
    const expected = env.GOOGLE_TRENDS_PROXY_TOKEN || "";
    const authorization = request.headers.get("authorization") || "";
    const bearer = authorization.replace(/^Bearer\s+/i, "");
    const supplied = request.headers.get("x-proxy-token") || bearer;
    if (!expected || supplied !== expected) return json({ ok: false, error: "unauthorized" }, 401);

    const target = allowedTarget(url.searchParams.get("url") || "");
    if (!target) return json({ ok: false, error: "target_not_allowed" }, 400);

    const headers = new Headers();
    for (const name of ["accept", "accept-language", "content-type", "user-agent", "referer", "cookie"]) {
      const value = request.headers.get("x-upstream-" + name) || request.headers.get(name);
      if (value) headers.set(name, value);
    }
    headers.set("user-agent", headers.get("user-agent") || "Mozilla/5.0 (compatible; TRINETRA/1.0)");
    try {
      const upstream = await fetch(target.toString(), {
        method: request.method,
        headers,
        body: request.method === "POST" ? await request.arrayBuffer() : undefined,
        redirect: "manual"
      });
      const responseHeaders = new Headers({
        "cache-control": "no-store",
        "content-type": upstream.headers.get("content-type") || "text/plain; charset=utf-8",
        "x-upstream-status": String(upstream.status)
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
