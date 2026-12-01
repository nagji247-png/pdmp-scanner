const API_ROOT = "https://api.github.com";

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ status: "ok", service: "trinetra-external-watchdog", scheduler: "cloudflare-cron" });
    }
    return json({ error: "not_found" }, 404);
  },

  async scheduled(controller, env, ctx) {
    ctx.waitUntil(sendHeartbeat(controller, env));
  },
};

async function sendHeartbeat(controller, env) {
  if (!env.GITHUB_REPOSITORY || !env.GH_REPOSITORY_TOKEN) {
    throw new Error("Missing GITHUB_REPOSITORY or GH_REPOSITORY_TOKEN Worker secret");
  }
  if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(env.GITHUB_REPOSITORY)) {
    throw new Error("GITHUB_REPOSITORY must be owner/repository");
  }

  const response = await fetch(
    `${API_ROOT}/repos/${env.GITHUB_REPOSITORY}/dispatches`,
    {
      method: "POST",
      headers: {
        "accept": "application/vnd.github+json",
        "authorization": `Bearer ${env.GH_REPOSITORY_TOKEN}`,
        "content-type": "application/json",
        "x-github-api-version": "2022-11-28",
        "user-agent": "trinetra-external-watchdog",
      },
      body: JSON.stringify({
        event_type: "external-watchdog-heartbeat",
        client_payload: {
          source: "cloudflare-cron",
          scheduled_time: new Date(controller.scheduledTime).toISOString(),
        },
      }),
    },
  );

  if (response.status !== 204) {
    const detail = (await response.text()).slice(0, 240);
    throw new Error(`GitHub repository_dispatch failed: HTTP ${response.status} ${detail}`);
  }
}
