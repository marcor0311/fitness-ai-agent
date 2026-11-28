import { authorized, clock, errorStatus, json, limitedBody, UUID } from "./http.ts";
import { latestPulse } from "./pulse.ts";
import type { Env, ExecutionContext } from "./types.ts";

async function smallJson(request: Request): Promise<{ workoutId?: unknown; cursor?: unknown }> {
  if (!request.headers.get("Content-Type")?.toLowerCase().startsWith("application/json")) {
    throw { status: 415 };
  }
  return JSON.parse(await limitedBody(request, 4096, 1500));
}

// Each delivery is persisted before the webhook is acknowledged.
export async function processWorkout(env: Env, workoutId: string, hevyFetch = fetch) {
  const now = clock();
  const token = crypto.randomUUID();
  const claimed = await env.DB.prepare(`
    UPDATE webhook_events SET status = 'processing', attempts = attempts + 1,
      lease_until = ?, lease_token = ?
    WHERE workout_id = ? AND (
      (status = 'pending' AND next_attempt_at <= ?) OR
      (status = 'processing' AND lease_until <= ?)
    ) RETURNING attempts
  `).bind(now + 120, token, workoutId, now, now).first<{ attempts: number }>();
  if (!claimed) return;
  let failure = "hevy_unavailable";
  try {
    if (!env.HEVY_API_KEY) { failure = "missing_hevy_api_key"; throw new Error(); }
    const response = await hevyFetch(`https://api.hevyapp.com/v1/workouts/${workoutId}`, {
      method: "GET", headers: { "api-key": env.HEVY_API_KEY, "Accept": "application/json" },
      // Workers supports manual/follow only. The !ok check below rejects 3xx
      // without forwarding the API key to a redirect destination.
      redirect: "manual", signal: AbortSignal.timeout(12000),
    });
    if (!response.ok) { failure = `hevy_http_${response.status}`; throw new Error(); }
    failure = "invalid_hevy_response";
    const data = await response.json() as (Partial<{ workout: unknown }> & Record<string, unknown>) | null;
    const workout = (data?.workout || data) as Record<string, unknown> | null;
    if (!workout || typeof workout.id !== "string" || workout.id.toLowerCase() !== workoutId
        || typeof workout.title !== "string" || !Array.isArray(workout.exercises)) throw new Error();
    // Heart rate is only public while this is the profile's latest workout: ask now, once.
    // A failure never blocks the workout; it is stored without it.
    const enrichment = await latestPulse(env, workoutId, hevyFetch);
    if (enrichment) workout.enrichment = enrichment;
    failure = "storage_write_failed";
    // Fence stale consumers: a worker whose lease expired cannot overwrite a newer result.
    await env.DB.batch([
      env.DB.prepare(`INSERT INTO workouts (id, payload_json, stored_at)
        SELECT ?, ?, ? WHERE EXISTS (
          SELECT 1 FROM webhook_events WHERE workout_id = ? AND lease_token = ? AND status = 'processing'
        ) ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json, stored_at = excluded.stored_at
      `).bind(workoutId, JSON.stringify(workout), clock(), workoutId, token),
      env.DB.prepare(`UPDATE webhook_events SET status = 'processed', processed_at = ?, lease_until = 0,
        lease_token = NULL, last_error = NULL WHERE workout_id = ? AND lease_token = ?
      `).bind(clock(), workoutId, token),
    ]);
  } catch {
    // Hevy counts requests in fixed 5-minute windows and answers 429 without Retry-After:
    // retrying inside the window only adds to the count, so wait at least one full window.
    const backoff = Math.min(3600, 30 * 2 ** Math.min(claimed.attempts - 1, 7));
    const delay = failure === "hevy_http_429" ? Math.max(300, backoff) : backoff;
    await env.DB.prepare(`UPDATE webhook_events SET status = 'pending', next_attempt_at = ?,
      lease_until = 0, lease_token = NULL, last_error = ?
      WHERE workout_id = ? AND lease_token = ?
    `).bind(clock() + delay, failure, workoutId, token).run();
  }
}

export async function drain(env: Env) {
  const now = clock();
  const { results } = await env.DB.prepare(`SELECT workout_id FROM webhook_events WHERE
    (status = 'pending' AND next_attempt_at <= ?) OR (status = 'processing' AND lease_until <= ?)
    ORDER BY received_at LIMIT 5
  `).bind(now, now).all<{ workout_id: string }>();
  for (const row of results) await processWorkout(env, row.workout_id);
}

export async function handleWorkouts(request: Request, env: Env, ctx: ExecutionContext, url: URL) {
  const isWebhook = url.pathname === "/webhooks/hevy";
  const isAck = url.pathname === "/api/workouts/ack";
  const method = isWebhook || isAck ? "POST" : "GET";
  if (request.method !== method) return json({ error: "method_not_allowed" }, 405, { Allow: method });
  const secret = isWebhook ? env.HEVY_WEBHOOK_AUTH : env.READ_API_AUTH;
  if (!secret || secret.length < 32 || !env.DB) return json({ error: "not_configured" }, 503);
  if (!await authorized(request, secret)) return json({ error: "unauthorized" }, 401);
  try {
    if (isWebhook) {
      let payload;
      try { payload = await smallJson(request); }
      catch (error) { return json({ error: "invalid_body" }, errorStatus(error)); }
      if (typeof payload?.workoutId !== "string" || !UUID.test(payload.workoutId)) return json({ error: "invalid_workout_id" }, 400);
      const id = payload.workoutId.toLowerCase();
      await env.DB.prepare(`INSERT INTO webhook_events (workout_id, received_at) VALUES (?, ?)
        ON CONFLICT(workout_id) DO NOTHING`).bind(id, clock()).run();
      // Durable insert above is awaited. waitUntil is just the fast path; cron recovers it.
      ctx.waitUntil(processWorkout(env, id).catch(() => console.error("hevy_background_failed")));
      return json({ ok: true }); // Exactly 200; no Hevy/AI calls on the acknowledgement path.
    }
    if (isAck) {
      // The agent saved everything up to this cursor locally; the full copy no longer needs to live here.
      let payload;
      try { payload = await smallJson(request) as { cursor?: unknown }; }
      catch (error) { return json({ error: "invalid_body" }, errorStatus(error)); }
      if (typeof payload?.cursor !== "string" || !/^\d{1,15}$/.test(payload.cursor)) return json({ error: "invalid_cursor" }, 400);
      const { results } = await env.DB.prepare("DELETE FROM workouts WHERE sequence <= ? RETURNING sequence")
        .bind(Number(payload.cursor)).all();
      return json({ deleted: results.length });
    }
    const cursor = url.searchParams.get("cursor") || "0";
    if (!/^\d{1,15}$/.test(cursor)) return json({ error: "invalid_cursor" }, 400);
    const { results } = await env.DB.prepare(`SELECT sequence, payload_json FROM workouts
      WHERE sequence > ? ORDER BY sequence LIMIT 51
    `).bind(Number(cursor)).all<{ sequence: number; payload_json: string }>();
    const page = results.slice(0, 50);
    const last = page.at(-1);
    const next = last ? String(last.sequence) : cursor;
    return json({ workouts: page.map(row => JSON.parse(row.payload_json)), cursor: next, has_more: results.length > 50 });
  } catch {
    // Never acknowledge a webhook that could not be persisted, and never log secrets or payloads.
    console.error("hevy_storage_unavailable");
    return json({ error: "storage_unavailable" }, 503);
  }
}
