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
  for (const migration of ["0001_webhooks.sql", "0002_charts.sql", "0003_workout_reports.sql"]) {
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
  const upload = (html = "<!doctype html><p>pulso</p>", { auth = CHARTS, id = ID, type = "text/html; charset=utf-8" } = {}) =>
    worker.fetch(new Request(`https://test/api/charts/${id}`, {
      method: "PUT", headers: { Authorization: auth, "Content-Type": type }, body: html,
    }), env, ctx);
  const view = path => worker.fetch(new Request(`https://test${path}`), env, ctx);
  return { sql, env, ctx, pending, send, read, upload, view };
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

test("charts: upload returns a private link that serves the page with restrictive headers", async () => {
  const f = fixture();
  const response = await f.upload("<!doctype html><title>B</title><script>1</script>");
  assert.equal(response.status, 200);
  const { url } = await response.json();
  assert.match(url, /^https:\/\/test\/hr\/[A-Za-z0-9_-]{43}$/);
  const page = await f.view(new URL(url).pathname);
  assert.equal(page.status, 200);
  assert.equal(await page.text(), "<!doctype html><title>B</title><script>1</script>");
  assert.equal(page.headers.get("Content-Type"), "text/html; charset=utf-8");
  assert.equal(page.headers.get("Cache-Control"), "private, no-store");
  assert.match(page.headers.get("X-Robots-Tag"), /noindex/);
  assert.equal(page.headers.get("Referrer-Policy"), "no-referrer");
  assert.match(page.headers.get("Content-Security-Policy"), /default-src 'none'/);
  assert.match(page.headers.get("Content-Security-Policy"), /frame-ancestors 'none'/);
});

test("charts: re-uploading a workout keeps its link and replaces the page", async () => {
  const f = fixture();
  const first = (await (await f.upload("<p>v1</p>")).json()).url;
  const second = (await (await f.upload("<p>v2</p>", { id: ID.toUpperCase() })).json()).url;
  assert.equal(second, first);
  assert.equal(await (await f.view(new URL(first).pathname)).text(), "<p>v2</p>");
  assert.equal(f.sql.prepare("SELECT COUNT(*) AS n FROM charts").get().n, 1);
});

test("charts: upload is authenticated and validated", async () => {
  const f = fixture();
  assert.equal((await f.upload("<p>x</p>", { auth: READ })).status, 401);
  assert.equal((await f.upload("<p>x</p>", { auth: AUTH })).status, 401);
  assert.equal((await f.upload("<p>x</p>", { id: "not-a-uuid" })).status, 400);
  assert.equal((await f.upload("<p>x</p>", { type: "application/json" })).status, 415);
  assert.equal((await f.upload("   ")).status, 400);
  assert.equal((await f.upload("x".repeat(512 * 1024 + 1))).status, 413);
  const get = await worker.fetch(new Request(`https://test/api/charts/${ID}`), f.env, f.ctx);
  assert.equal(get.status, 405);
  delete f.env.CHART_UPLOAD_AUTH;
  assert.equal((await f.upload()).status, 503);
  assert.equal(f.sql.prepare("SELECT COUNT(*) AS n FROM charts").get().n, 0);
});

test("charts: unknown or malformed links are 404 and only GET is allowed", async () => {
  const f = fixture();
  assert.equal((await f.view("/hr/" + "a".repeat(43))).status, 404);
  assert.equal((await f.view("/hr/short")).status, 404);
  assert.equal((await f.view("/hr/" + "a".repeat(43) + "/x")).status, 404);
  const post = await worker.fetch(new Request("https://test/hr/" + "a".repeat(43), { method: "POST" }), f.env, f.ctx);
  assert.equal(post.status, 405);
});

test("reports: private signed session, stored DTO, and byte-identical chart", async t => {
  const f = fixture();
  f.env.REPORT_SIGNING_KEY = "independent-signing-key-for-private-report-tests";
  f.env.REPORT_ASSETS = { fetch: async () => new Response("<html>Report shell</html>") };
  const report = JSON.parse(readFileSync(new URL("../../frontend/src/fixture.json", import.meta.url), "utf8"));
  const chart = "<!doctype html><body>Original chart response</body>";
  await f.upload(chart);
  const request = (path, options) => worker.fetch(new Request(`https://test${path}`, options), f.env, f.ctx);
  const write = (report, auth = CHARTS) => request(`/api/reports/${ID}`, {
    method: "PUT", headers: { Authorization: auth, "Content-Type": "application/json" },
    body: JSON.stringify({ report, chart: null }),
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
