import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import worker from "../src/worker.ts";
import { processWorkout } from "../src/workouts.ts";

const ID = "f1085cdb-32b2-4003-967d-53a3af8eaecb";
const AUTH = "Bearer webhook-secret-for-tests-123456789";
const READ = "Bearer separate-read-secret-for-tests-123456789";
const CHARTS = "Bearer chart-upload-secret-for-tests-123456789";
const workout = (title = "D - test") => ({ id: ID, title, exercises: [] });

// Actual SQLite queries, with the small async adapter supplied by D1 in production.
function fixture() {
  const sql = new DatabaseSync(":memory:");
  for (const migration of ["0001_webhooks.sql", "0002_charts.sql", "0003_workout_reports.sql", "0004_cloud_state.sql"]) {
    sql.exec(readFileSync(new URL(`../migrations/${migration}`, import.meta.url), "utf8"));
  }
  function statement(query, args = []) {
    return {
      bind(...values) { return statement(query, values); },
      async first() { return sql.prepare(query).get(...args) || null; },
      async all() { return { results: sql.prepare(query).all(...args) }; },
      async run() { return { success: true, meta: sql.prepare(query).run(...args) }; },
    };
  }
  const env = {
    HEVY_WEBHOOK_AUTH: AUTH, READ_API_AUTH: READ, CHART_UPLOAD_AUTH: CHARTS, HEVY_API_KEY: "test-key",
    DB: {
      prepare: statement,
      async batch(statements) {
        sql.exec("BEGIN");
        try {
          const rows = [];
          for (const stmt of statements) rows.push(await stmt.run());
          sql.exec("COMMIT");
          return rows;
        } catch (error) { sql.exec("ROLLBACK"); throw error; }
      },
    },
  };
  const pending = [];
  const ctx = { waitUntil(promise) { pending.push(promise); } };
  const send = (body = { workoutId: ID }, auth = AUTH) => worker.fetch(new Request("https://test/webhooks/hevy", {
    method: "POST", headers: { Authorization: auth, "Content-Type": "application/json" }, body: JSON.stringify(body),
  }), env, ctx);
  const read = (cursor = "0", auth = READ) => worker.fetch(new Request(`https://test/api/workouts?cursor=${cursor}`, {
    headers: { Authorization: auth },
  }), env, ctx);
  const put = (path, body, { auth = CHARTS, method = "PUT" } = {}) => worker.fetch(new Request(`https://test${path}`, {
    method, headers: { Authorization: auth, "Content-Type": "application/json" },
    body: method === "GET" ? undefined : JSON.stringify(body),
  }), env, ctx);
  const view = path => worker.fetch(new Request(`https://test${path}`), env, ctx);
  return { sql, env, ctx, pending, send, read, put, view };
}

test("acknowledges durable storage without waiting for Hevy; then saves the workout", async t => {
  const f = fixture();
  let release;
  const hevy = new Promise(resolve => { release = resolve; });
  t.mock.method(globalThis, "fetch", (url, options) => {
    assert.equal(url, `https://api.hevyapp.com/v1/workouts/${ID}`);
    assert.equal(options.method, "GET");
    assert.equal(options.headers["api-key"], "test-key");
    assert.equal(options.redirect, "manual");
    return hevy;
  });
  const response = await f.send();
  assert.equal(response.status, 200);
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM webhook_events").get().n, 1);
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM workouts").get().n, 0);
  release(Response.json(workout()));
  await Promise.all(f.pending);
  assert.equal(f.sql.prepare("SELECT status FROM webhook_events").get().status, "processed");
  assert.deepEqual((await (await f.read()).json()).workouts, [workout()]);
});

test("authentication and malformed payloads cannot create records", async () => {
  const f = fixture();
  assert.equal((await f.send(undefined, "wrong")).status, 401);
  assert.equal((await f.send({ workoutId: "invalid" })).status, 400);
  assert.equal((await f.send({ workoutId: ID, extra: "x".repeat(5000) })).status, 413);
  assert.equal((await f.read("0", AUTH)).status, 401);
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM webhook_events").get().n, 0);
});

test("database failure never returns 200", async () => {
  const f = fixture();
  f.env.DB.prepare = () => { throw new Error("database offline"); };
  assert.equal((await f.send()).status, 503);
  assert.equal(f.pending.length, 0);
});

test("duplicate notifications do not duplicate workouts or API calls", async t => {
  const f = fixture();
  const mock = t.mock.method(globalThis, "fetch", async () => Response.json({ workout: workout() }));
  await f.send();
  await Promise.all(f.pending);
  await f.send({ workoutId: ID.toUpperCase() });
  await Promise.all(f.pending);
  assert.equal(mock.mock.callCount(), 1);
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM workouts").get().n, 1);
});

test("cron recovers a saved event even if the first worker never ran its background job", async t => {
  const f = fixture();
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at) VALUES(?, 1)").run(ID);
  t.mock.method(globalThis, "fetch", async () => Response.json(workout()));
  await worker.scheduled({}, f.env);
  assert.equal(f.sql.prepare("SELECT status FROM webhook_events").get().status, "processed");
});

test("upstream failure remains durable and is retried later", async t => {
  const f = fixture();
  const mock = t.mock.method(globalThis, "fetch", async () => new Response("private upstream body", { status: 500 }));
  await f.send();
  await Promise.all(f.pending);
  const event = f.sql.prepare("SELECT * FROM webhook_events").get();
  assert.equal(event.status, "pending");
  assert.equal(event.last_error, "hevy_http_500");
  assert.equal(event.attempts, 1);
  assert.ok(event.next_attempt_at > Math.floor(Date.now() / 1000));
  f.sql.exec("UPDATE webhook_events SET next_attempt_at=0");
  mock.mock.mockImplementation(async () => Response.json(workout()));
  await worker.scheduled({}, f.env);
  assert.equal(f.sql.prepare("SELECT status FROM webhook_events").get().status, "processed");
});

test("expired leases cannot overwrite the newer consumer result", async () => {
  const f = fixture();
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at) VALUES(?, 1)").run(ID);
  let release;
  const waiting = new Promise(resolve => { release = resolve; });
  const first = processWorkout(f.env, ID, () => waiting);
  // Allow the first claim to finish and its fetch to begin.
  await Promise.resolve();
  f.sql.exec("UPDATE webhook_events SET lease_until=0");
  await processWorkout(f.env, ID, async () => Response.json(workout("new consumer")));
  release(Response.json(workout("stale consumer")));
  await first;
  assert.equal(JSON.parse(f.sql.prepare("SELECT payload_json FROM workouts").get().payload_json).title, "new consumer");
});

test("pagination handles same-time arrivals and rejects invalid cursors", async () => {
  const f = fixture();
  for (let i = 0; i < 51; i++) {
    const value = { ...workout(), id: crypto.randomUUID() };
    f.sql.prepare("INSERT INTO workouts(id,payload_json,stored_at) VALUES(?,?,1)").run(value.id, JSON.stringify(value));
  }
  const first = await (await f.read()).json();
  assert.equal(first.workouts.length, 50);
  assert.equal(first.has_more, true);
  const second = await (await f.read(first.cursor)).json();
  assert.equal(second.workouts.length, 1);
  assert.equal(second.has_more, false);
  assert.equal(new Set([...first.workouts, ...second.workouts].map(w => w.id)).size, 51);
  assert.equal((await f.read("invalid")).status, 400);
});

test("a Hevy rate limit waits a full five-minute window before retrying", async () => {
  const f = fixture();
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at) VALUES(?,1)").run(ID);
  const before = Math.floor(Date.now() / 1000);
  await processWorkout(f.env, ID, async () => new Response(null, { status: 429 }));
  const event = f.sql.prepare("SELECT status, last_error, next_attempt_at FROM webhook_events").get();
  assert.equal(event.status, "pending");
  assert.equal(event.last_error, "hevy_http_429");
  assert.ok(event.next_attempt_at >= before + 300);
});

test("an unexpected Hevy workout is not stored", async () => {
  const f = fixture();
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at) VALUES(?,1)").run(ID);
  await processWorkout(f.env, ID, async () => Response.json({ ...workout(), id: crypto.randomUUID() }));
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM workouts").get().n, 0);
  assert.equal(f.sql.prepare("SELECT last_error FROM webhook_events").get().last_error, "invalid_hevy_response");
});

test("Hevy redirects remain pending without following the redirect or forwarding credentials", async () => {
  const f = fixture();
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at) VALUES(?,1)").run(ID);
  let calls = 0;
  await processWorkout(f.env, ID, async (url, options) => {
    calls++;
    assert.equal(url, `https://api.hevyapp.com/v1/workouts/${ID}`);
    assert.equal(options.redirect, "manual");
    return new Response(null, { status: 302, headers: { Location: "https://other.example/" } });
  });
  assert.equal(calls, 1);
  assert.equal(f.sql.prepare("SELECT status FROM webhook_events").get().status, "pending");
  assert.equal(f.sql.prepare("SELECT last_error FROM webhook_events").get().last_error, "hevy_http_302");
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM workouts").get().n, 0);
});

test("reports: private signed session, stored DTO, and byte-identical chart", async t => {
  const f = fixture();
  f.env.REPORT_SIGNING_KEY = "independent-signing-key-for-private-report-tests";
  f.env.REPORT_ASSETS = { fetch: async () => new Response("<html>Report shell</html>") };
  const report = JSON.parse(readFileSync(new URL("../../frontend/src/fixture.json", import.meta.url), "utf8"));
  const chart = "<!doctype html><body>Original chart response</body>";
  const request = (path, options) => worker.fetch(new Request(`https://test${path}`, options), f.env, f.ctx);
  const write = (report, auth = CHARTS) => request(`/api/reports/${ID}`, {
    method: "PUT", headers: { Authorization: auth, "Content-Type": "application/json" },
    body: JSON.stringify({ report, chart }),
  });
  const exchange = (token, origin = "https://test") => request("/report/session", {
    method: "POST", headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
  assert.equal((await write(report, AUTH)).status, 401);
  assert.equal((await write(report, READ)).status, 401);
  assert.equal((await write({ ...report, exerciseCount: 0 })).status, 400);
  assert.ok(report.exercises[0].currentPosition > 0);
  assert.equal((await write({ ...report, exercises: [
    { ...report.exercises[0], currentPosition: report.exercises[0].totalExercises + 1 },
    ...report.exercises.slice(1),
  ] })).status, 400);
  assert.equal((await write({ ...report, cardio: { ...report.cardio, windows: [
    { ...report.cardio.windows[0], mean: 999 },
  ] } })).status, 400);

  const notice = await (await write(report)).json();
  assert.equal(notice.html.match(/<a /g).length, 1);
  assert.ok(notice.html.includes(`href="${notice.url}"`));
  assert.ok(notice.html.includes("View Workout Report"));
  assert.ok(!notice.html.includes(report.title));
  t.mock.method(globalThis, "fetch", () => { throw new Error("Report requested an upstream service"); });
  const token = new URL(notice.url).hash.slice(1);
  assert.equal((await exchange(token, "https://another.test")).status, 404);
  const tampered = token.replace(/\.([A-Za-z0-9_-]{43})$/, (_, signature) =>
    "." + (signature[0] === "A" ? "B" : "A") + signature.slice(1));
  assert.equal((await exchange(tampered)).status, 404);
  const session = await exchange(token);
  assert.equal(session.status, 200);
  assert.match(session.headers.get("Set-Cookie"), /Secure; HttpOnly; SameSite=Strict/);
  const cookie = session.headers.get("Set-Cookie").split(";")[0];
  const { path } = await session.json();
  for (const suffix of ["", "/data", "/chart"]) {
    assert.equal((await request(path + suffix)).status, 404);
    const authorized = await request(path + suffix, { headers: { Cookie: cookie } });
    assert.equal(authorized.status, 200);
    assert.equal(authorized.headers.get("Cache-Control"), "private, no-store");
    assert.equal(authorized.headers.get("Referrer-Policy"), "no-referrer");
    if (suffix === "/chart") {
      assert.equal(await authorized.text(), chart);
      assert.match(authorized.headers.get("Content-Security-Policy"), /frame-ancestors 'self'; sandbox allow-scripts/);
    }
    if (suffix === "/data") assert.deepEqual(await authorized.json(), {
      ...report, cardio: { ...report.cardio, originalChartAvailable: true },
    });
  }
  const themedPath = path + "/chart?appearance=report";
  assert.equal((await request(themedPath)).status, 404);
  const themed = await request(themedPath, { headers: { Cookie: cookie } });
  assert.equal(themed.status, 200);
  assert.match(themed.headers.get("Content-Security-Policy"), /sandbox allow-scripts/);
  const themedHtml = await themed.text();
  assert.ok(themedHtml.includes("lift-intelligence:theme"));
  assert.ok(themedHtml.includes("<body>Original chart response"));
  assert.equal((await request(path.replace(ID, "00000000-0000-0000-0000-000000000000") + "/data", {
    headers: { Cookie: cookie },
  })).status, 404);
  f.sql.prepare("UPDATE workout_reports SET owner = ? WHERE workout_id = ?").run("other", ID);
  assert.equal((await request(path + "/data", { headers: { Cookie: cookie } })).status, 404);
  assert.equal((await exchange(token)).status, 404);
  assert.equal((await write(report)).status, 404);
  f.sql.prepare("UPDATE workout_reports SET owner = ? WHERE workout_id = ?").run("primary", ID);
  t.mock.method(Date, "now", () => (Number(token.split(".")[1]) + 1) * 1000);
  assert.equal((await exchange(token)).status, 404);
  assert.equal((await request(path + "/chart", { headers: { Cookie: cookie } })).status, 404);
});

const DAY = 24 * 60 * 60;

test("ack deletes only workouts up to the saved cursor and needs the read credential", async () => {
  const f = fixture();
  for (let i = 0; i < 3; i++) {
    f.sql.prepare("INSERT INTO workouts(id, payload_json, stored_at) VALUES(?,?,1)").run(`w${i}`, JSON.stringify({ id: `w${i}` }));
  }
  const ack = (cursor, auth = READ) => worker.fetch(new Request("https://test/api/workouts/ack", {
    method: "POST", headers: { Authorization: auth, "Content-Type": "application/json" }, body: JSON.stringify({ cursor }),
  }), f.env, f.ctx);
  assert.equal((await ack("2", AUTH)).status, 401);
  assert.equal((await ack("x")).status, 400);
  assert.deepEqual(await (await ack("2")).json(), { deleted: 2 });
  assert.deepEqual(f.sql.prepare("SELECT id FROM workouts").all().map(r => r.id), ["w2"]);
  // The cursor keeps advancing: sequences are never reused after a delete.
  const page = await (await f.read("2")).json();
  assert.deepEqual(page.workouts.map(w => w.id), ["w2"]);
});

test("deliveries never go back to a retryable state once sent or uncertain", async () => {
  const f = fixture();
  const path = `/api/deliveries/${ID}`;
  assert.equal((await f.put(path, { status: "sending" }, { auth: READ })).status, 401);
  assert.equal((await f.put(path, { status: "lost" })).status, 400);
  assert.deepEqual(await (await f.put(path, null, { method: "GET" })).json(), { delivery: null });
  await f.put(path, { status: "sending" });
  await f.put(path, { status: "sent", gmail_message_id: "m1" });
  assert.deepEqual(await (await f.put(path, { status: "analyzed" })).json(), { delivery: { status: "sent" } });
  const { delivery } = await (await f.put(path, null, { method: "GET" })).json();
  assert.equal(delivery.status, "sent");
  assert.equal(delivery.gmail_message_id, "m1");
});

test("summaries, catalog and routine baselines are stored; an older session cannot replace a baseline", async () => {
  const f = fixture();
  const summary = { workout_id: ID, routine_id: "r-b", start_time: "2026-11-23T10:00:00Z",
    summary: { duration: 2500, volume: 13026, reps: 111, muscles: { quadriceps: 3 } } };
  assert.equal((await f.put("/api/summaries", { summaries: [summary] }, { auth: READ })).status, 401);
  assert.equal((await f.put("/api/summaries", { summaries: [{ ...summary, workout_id: "x" }] })).status, 400);
  assert.deepEqual(await (await f.put("/api/summaries", { summaries: [summary, summary] })).json(), { stored: 2 });
  assert.equal(f.sql.prepare("SELECT count(*) AS n FROM workout_summaries").get().n, 1);
  assert.equal((await f.put("/api/exercise-templates", { templates: [{ id: "ABC123", title: "Curl" }] })).status, 200);
  const newer = { id: ID, routine_id: "r-b", start_time: "2026-11-23T10:00:00Z", exercises: [] };
  const older = { ...newer, id: "00000000-0000-4000-8000-000000000000", start_time: "2026-11-01T10:00:00Z" };
  assert.equal((await f.put("/api/baselines/r-b", { workout: { ...newer, routine_id: "other" } })).status, 400);
  assert.equal((await f.put("/api/baselines/r-b", { workout: newer, order: { a: 1 } })).status, 200);
  assert.equal((await f.put("/api/baselines/r-b", { workout: older })).status, 200);
  assert.equal(f.sql.prepare("SELECT workout_id FROM routine_baselines").get().workout_id, ID);
  assert.equal((await worker.fetch(new Request("https://test/api/summaries", {
    method: "PUT", headers: { Authorization: CHARTS, "Content-Type": "application/json" }, body: "{",
  }), f.env, f.ctx)).status, 400);
});

test("cron removes reports past the link lifetime and old processed events", async t => {
  const f = fixture();
  const now = Math.floor(Date.now() / 1000);
  t.mock.method(globalThis, "fetch", async () => { throw new Error("no pending work expected"); });
  f.sql.prepare("INSERT INTO workout_reports VALUES('old','primary','{}',NULL,?)").run(now - 31 * DAY);
  f.sql.prepare("INSERT INTO workout_reports VALUES('new','primary','{}',NULL,?)").run(now - DAY);
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at, status) VALUES('a',?, 'processed')").run(now - 8 * DAY);
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at, status, processed_at) VALUES('late',?, 'processed', ?)")
    .run(now - 30 * DAY, now - DAY);
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at, status) VALUES('b',?, 'processed')").run(now - DAY);
  f.sql.prepare("INSERT INTO webhook_events(workout_id, received_at, status, next_attempt_at) VALUES('c',?, 'pending', ?)")
    .run(now - 8 * DAY, now + DAY);
  await worker.scheduled({}, f.env);
  assert.deepEqual(f.sql.prepare("SELECT workout_id FROM workout_reports").all().map(r => r.workout_id), ["new"]);
  assert.deepEqual(f.sql.prepare("SELECT workout_id FROM webhook_events ORDER BY workout_id").all().map(r => r.workout_id), ["b", "c", "late"]);
});

test("the standalone chart routes are retired", async () => {
  const f = fixture();
  assert.equal((await f.view("/hr/" + "a".repeat(43))).status, 404);
  assert.equal((await f.put(`/api/charts/${ID}`, {})).status, 404);
});

const LAST = {
  id: ID.toUpperCase(), start_time: 1795458000, end_time: 1795461600,
  exercises: [
    { title: "Leg Press", exercise_template_id: "T2", sets: [{ completed_at: "2026-11-23T17:50:00Z" }] },
    { title: "Squat", exercise_template_id: "T1", sets: [{ completed_at: "2026-11-23T17:10:00Z" }, { completed_at: null }] },
  ],
  biometrics: { average_heart_rate: 130, total_calories: 400, heart_rate_samples: [{ bpm: 120 }] },
};

function pulseFetch(profile, calls = []) {
  return async (url, options) => {
    calls.push({ url, options });
    if (url.includes("/public_user_profile/")) return profile instanceof Response ? profile : Response.json(profile);
    return Response.json(workout());
  };
}

test("the webhook stores the latest workout's heart rate with the workout", async () => {
  const f = fixture();
  Object.assign(f.env, { HEVY_WEB_API_KEY: "web-key", HEVY_USERNAME: "athlete" });
  await f.sql.prepare("INSERT INTO webhook_events (workout_id, received_at) VALUES (?, ?)").run(ID, 1);
  const calls = [];
  await processWorkout(f.env, ID, pulseFetch({ last_workout: LAST }, calls));
  const stored = JSON.parse(f.sql.prepare("SELECT payload_json FROM workouts").get().payload_json);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].options.headers["X-Api-Key"], "web-key");
  assert.equal(calls[1].options.headers["api-key"], undefined);
  assert.deepEqual(stored.enrichment.exercises.map(e => e.title), ["Squat", "Leg Press"]);
  assert.deepEqual(stored.enrichment.exercises[0].completed_at, ["2026-11-23T17:10:00.000Z"]);
  assert.equal(stored.enrichment.start, "2026-11-23T18:20:00.000Z");
  assert.equal(stored.enrichment.biometrics.average_heart_rate, 130);
});

test("a profile failure, another latest workout, or no pulse stores the workout without it", async () => {
  for (const profile of [new Response(null, { status: 429 }), { last_workout: { ...LAST, id: crypto.randomUUID() } },
                         { last_workout: { ...LAST, biometrics: {} } }]) {
    const f = fixture();
    Object.assign(f.env, { HEVY_WEB_API_KEY: "web-key", HEVY_USERNAME: "athlete" });
    await f.sql.prepare("INSERT INTO webhook_events (workout_id, received_at) VALUES (?, ?)").run(ID, 1);
    await processWorkout(f.env, ID, pulseFetch(profile));
    const stored = JSON.parse(f.sql.prepare("SELECT payload_json FROM workouts").get().payload_json);
    assert.equal(stored.enrichment, undefined);
    assert.equal(f.sql.prepare("SELECT status FROM webhook_events").get().status, "processed");
  }
});

test("without the Hevy Web settings the profile is never requested", async () => {
  const f = fixture();
  await f.sql.prepare("INSERT INTO webhook_events (workout_id, received_at) VALUES (?, ?)").run(ID, 1);
  const calls = [];
  await processWorkout(f.env, ID, pulseFetch({ last_workout: LAST }, calls));
  assert.equal(calls.length, 1);
});
