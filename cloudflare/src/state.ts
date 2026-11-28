import { authorized, clock, errorStatus, json, limitedBody, UUID } from "./http.ts";
import type { Env } from "./types.ts";

const DAY = 24 * 60 * 60;
export const REPORT_RETENTION = 30 * DAY; // Same as the signed report link.
export const EVENT_RETENTION = 7 * DAY; // Long enough to absorb Hevy redeliveries.
const STATES = new Set(["analyzed", "sending", "sent", "uncertain", "failed"]);
const ID = /^[A-Za-z0-9-]{1,64}$/;
const BATCH = 100;

type Row = Record<string, unknown>;
const text = (value: unknown, max = 64) => typeof value === "string" && value.length > 0 && value.length <= max;
const object = (value: unknown): value is Row => typeof value === "object" && value !== null && !Array.isArray(value);

class BadBody { status: number; constructor(status: number) { this.status = status; } }

async function body(request: Request, limit: number): Promise<Row> {
  try {
    if (!/^application\/json(?:\s*;|$)/i.test(request.headers.get("Content-Type") || "")) throw { status: 415 };
    const parsed = JSON.parse(await limitedBody(request, limit, 10000));
    if (!object(parsed)) throw { status: 400 };
    return parsed;
  } catch (error) { throw new BadBody(errorStatus(error)); }
}

async function upsertAll(env: Env, statements: ReturnType<Env["DB"]["prepare"]>[]) {
  for (let i = 0; i < statements.length; i += BATCH) await env.DB.batch(statements.slice(i, i + BATCH));
}

/** Private state the local agent keeps in the cloud. Every route requires the upload credential. */
export async function handleState(request: Request, env: Env, url: URL) {
  if (!env.DB || !env.CHART_UPLOAD_AUTH || env.CHART_UPLOAD_AUTH.length < 32) return json({ error: "not_configured" }, 503);
  if (!await authorized(request, env.CHART_UPLOAD_AUTH)) return json({ error: "unauthorized" }, 401);
  const now = clock();
  try {
    const delivery = url.pathname.match(/^\/api\/deliveries\/([^/]+)$/);
    if (delivery) {
      const id = delivery[1].toLowerCase();
      if (!UUID.test(id)) return json({ error: "invalid_workout_id" }, 400);
      if (request.method === "GET") {
        const row = await env.DB.prepare("SELECT status, gmail_message_id, updated_at FROM deliveries WHERE workout_id = ?")
          .bind(id).first();
        return json({ delivery: row ?? null });
      }
      if (request.method !== "PUT") return json({ error: "method_not_allowed" }, 405, { Allow: "GET, PUT" });
      const payload = await body(request, 2048);
      const message = payload.gmail_message_id ?? null;
      if (!STATES.has(payload.status as string) || (message !== null && !text(message, 256))) {
        return json({ error: "invalid_delivery" }, 400);
      }
      // A delivery that left the machine never goes back to a retryable state.
      const row = await env.DB.prepare(`INSERT INTO deliveries (workout_id, status, gmail_message_id, updated_at)
        VALUES (?, ?, ?, ?) ON CONFLICT(workout_id) DO UPDATE SET status = excluded.status,
          gmail_message_id = COALESCE(excluded.gmail_message_id, deliveries.gmail_message_id), updated_at = excluded.updated_at
        WHERE deliveries.status NOT IN ('sent', 'uncertain') OR excluded.status IN ('sent', 'uncertain')
        RETURNING status`).bind(id, payload.status as string, message as string | null, now).first<{ status: string }>();
      const current = row ?? await env.DB.prepare("SELECT status FROM deliveries WHERE workout_id = ?").bind(id)
        .first<{ status: string }>();
      return json({ delivery: { status: current?.status ?? null } });
    }
    if (request.method !== "PUT") return json({ error: "method_not_allowed" }, 405, { Allow: "PUT" });
    if (url.pathname === "/api/summaries") {
      const items = (await body(request, 2 * 1024 * 1024)).summaries;
      if (!Array.isArray(items) || items.length > 5000 || !items.every(item => object(item)
        && text(item.workout_id) && UUID.test(item.workout_id as string) && text(item.start_time, 40)
        && (item.routine_id == null || text(item.routine_id)) && object(item.summary))) {
        return json({ error: "invalid_summaries" }, 400);
      }
      await upsertAll(env, items.map(item => env.DB.prepare(`INSERT INTO workout_summaries
          (workout_id, routine_id, start_time, summary_json, updated_at) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(workout_id) DO UPDATE SET routine_id = excluded.routine_id, start_time = excluded.start_time,
          summary_json = excluded.summary_json, updated_at = excluded.updated_at`)
        .bind((item.workout_id as string).toLowerCase(), (item.routine_id as string) ?? null, item.start_time as string,
          JSON.stringify(item.summary), now)));
      return json({ stored: items.length });
    }
    if (url.pathname === "/api/exercise-templates") {
      const items = (await body(request, 2 * 1024 * 1024)).templates;
      if (!Array.isArray(items) || items.length > 5000 || !items.every(item => object(item) && text(item.id)
        && ID.test(item.id as string))) return json({ error: "invalid_templates" }, 400);
      await upsertAll(env, items.map(item => env.DB.prepare(`INSERT INTO exercise_templates (id, payload_json, updated_at)
        VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at`)
        .bind(item.id as string, JSON.stringify(item), now)));
      return json({ stored: items.length });
    }
    const baseline = url.pathname.match(/^\/api\/baselines\/([^/]+)$/);
    if (baseline) {
      const routine = decodeURIComponent(baseline[1]);
      const payload = await body(request, 512 * 1024);
      const workout = payload.workout;
      if (!ID.test(routine) || !object(workout) || !text(workout.id) || !UUID.test(workout.id as string)
        || !text(workout.start_time, 40) || workout.routine_id !== routine
        || (payload.order != null && !object(payload.order))) return json({ error: "invalid_baseline" }, 400);
      // Only a newer session replaces the baseline, so an old report cannot roll it back.
      await env.DB.prepare(`INSERT INTO routine_baselines (routine_id, workout_id, start_time, payload_json, order_json, updated_at)
        VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(routine_id) DO UPDATE SET workout_id = excluded.workout_id,
          start_time = excluded.start_time, payload_json = excluded.payload_json, order_json = excluded.order_json,
          updated_at = excluded.updated_at WHERE excluded.start_time >= routine_baselines.start_time`)
        .bind(routine, (workout.id as string).toLowerCase(), workout.start_time as string, JSON.stringify(workout),
          payload.order == null ? null : JSON.stringify(payload.order), now).run();
      return json({ stored: true });
    }
    return json({ error: "not_found" }, 404);
  } catch (error) {
    if (error instanceof BadBody) return json({ error: "invalid_body" }, error.status);
    throw error;
  }
}

/** Cron retention: reports expire with their link; processed events only need to absorb redeliveries. */
export async function cleanup(env: Env, now = clock()) {
  await env.DB.batch([
    env.DB.prepare("DELETE FROM workout_reports WHERE updated_at < ?").bind(now - REPORT_RETENTION),
    env.DB.prepare("DELETE FROM webhook_events WHERE status = 'processed' AND COALESCE(processed_at, received_at) < ?").bind(now - EVENT_RETENTION),
  ]);
}
