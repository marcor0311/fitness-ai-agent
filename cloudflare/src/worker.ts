import { json } from "./http.ts";
import { handleReports } from "./reports.ts";
import { cleanup, handleState } from "./state.ts";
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
    if (/^\/api\/(?:deliveries\/|summaries$|exercise-templates$|baselines\/)/.test(url.pathname)) {
      try { return await handleState(request, env, url); }
      catch { console.error("state_storage_unavailable"); return json({ error: "storage_unavailable" }, 503); }
    }
    if (url.pathname === "/webhooks/hevy" || url.pathname === "/api/workouts" || url.pathname === "/api/workouts/ack") {
      return handleWorkouts(request, env, ctx, url);
    }
    return json({ error: "not_found" }, 404);
  },
  async scheduled(_event: unknown, env: Env) { await drain(env); await cleanup(env); },
};
