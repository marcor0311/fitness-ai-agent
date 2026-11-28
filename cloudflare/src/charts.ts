import { authorized, clock, errorStatus, json, limitedBody, UUID } from "./http.ts";
import type { Env } from "./types.ts";

const CHART_LIMIT = 512 * 1024;
const CHART_TOKEN = /^[A-Za-z0-9_-]{43}$/;
export const CHART_HEADERS = {
  "Content-Type": "text/html; charset=utf-8",
  "Cache-Control": "private, no-store",
  "X-Robots-Tag": "noindex, nofollow, noarchive",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  // Inline script and styles are the page itself; it may only load exercise thumbnails over HTTPS.
  "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    + "img-src https: data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
};

function chartToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function uploadChart(request: Request, env: Env, workoutId: string, origin: string) {
  if (!request.headers.get("Content-Type")?.toLowerCase().startsWith("text/html")) {
    return json({ error: "invalid_body" }, 415);
  }
  let html;
  try { html = await limitedBody(request, CHART_LIMIT, 5000); }
  catch (error) { return json({ error: "invalid_body" }, errorStatus(error)); }
  if (!html.trim()) return json({ error: "invalid_body" }, 400);
  const now = clock();
  const row = await env.DB.prepare(`INSERT INTO charts (token, workout_id, html, created_at, updated_at)
    VALUES (?, ?, ?, ?, ?) ON CONFLICT(workout_id) DO UPDATE SET html = excluded.html, updated_at = excluded.updated_at
    RETURNING token`).bind(chartToken(), workoutId, html, now, now).first<{ token: string }>();
  if (!row) throw new Error("Missing chart token");
  return json({ url: `${origin}/hr/${row.token}` });
}

async function serveChart(env: Env, token: string) {
  const row = CHART_TOKEN.test(token)
    ? await env.DB.prepare("SELECT html FROM charts WHERE token = ?").bind(token).first<{ html: string }>()
    : null;
  if (!row) return new Response("No encontrado", { status: 404, headers: { ...CHART_HEADERS, "Content-Type": "text/plain; charset=utf-8" } });
  return new Response(row.html, { headers: CHART_HEADERS });
}

export async function handleCharts(request: Request, env: Env, url: URL) {
    if (url.pathname.startsWith("/hr/")) {
      if (request.method !== "GET") return json({ error: "method_not_allowed" }, 405, { Allow: "GET" });
      if (!env.DB) return json({ error: "not_configured" }, 503);
      try { return await serveChart(env, url.pathname.slice(4)); }
      catch { console.error("chart_storage_unavailable"); return json({ error: "storage_unavailable" }, 503); }
    }
    const chart = url.pathname.match(/^\/api\/charts\/([^/]+)$/);
    if (chart) {
      if (request.method !== "PUT") return json({ error: "method_not_allowed" }, 405, { Allow: "PUT" });
      if (!env.CHART_UPLOAD_AUTH || env.CHART_UPLOAD_AUTH.length < 32 || !env.DB) return json({ error: "not_configured" }, 503);
      if (!await authorized(request, env.CHART_UPLOAD_AUTH)) return json({ error: "unauthorized" }, 401);
      const workoutId = chart[1];
      if (!UUID.test(workoutId)) return json({ error: "invalid_workout_id" }, 400);
      try { return await uploadChart(request, env, workoutId.toLowerCase(), url.origin); }
      catch { console.error("chart_storage_unavailable"); return json({ error: "storage_unavailable" }, 503); }
    }
  return json({ error: "not_found" }, 404);
}
