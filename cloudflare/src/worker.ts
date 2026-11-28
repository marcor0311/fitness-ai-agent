import { handleCharts } from "./charts.ts";
import { json } from "./http.ts";
import { handleReports } from "./reports.ts";
import type { Env, ExecutionContext } from "./types.ts";
import { drain, handleWorkouts } from "./workouts.ts";

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext) {
    const url = new URL(request.url);
    if (url.pathname === "/report" || url.pathname.startsWith("/report/") || url.pathname.startsWith("/api/reports/")) {
      try { return await handleReports(request, env, url); }
      catch { console.error("report_storage_unavailable"); return json({ error: "storage_unavailable" }, 503); }
    }
    if (request.method === "GET" && /^\/assets\/[\w.-]+\.(?:css|js)$/.test(url.pathname) && env.REPORT_ASSETS) {
      return env.REPORT_ASSETS.fetch(request);
    }
    if (url.pathname === "/health" && request.method === "GET") return json({ ok: true });
    if (url.pathname.startsWith("/hr/") || url.pathname.startsWith("/api/charts/")) {
      return handleCharts(request, env, url);
    }
    if (url.pathname === "/webhooks/hevy" || url.pathname === "/api/workouts") {
      return handleWorkouts(request, env, ctx, url);
    }
    return json({ error: "not_found" }, 404);
  },
  async scheduled(_event: unknown, env: Env) { await drain(env); },
};
