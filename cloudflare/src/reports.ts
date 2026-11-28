import { themedChart } from '../../shared/chart-theme.ts';
import { reportEmail } from '../../shared/report-email.ts';
import { validReport } from '../../shared/report-validation.ts';
import { authorized, clock, errorStatus, limitedBody } from './http.ts';
import type { Env } from './types.ts';

// The embedded heart rate chart: inline script and styles are the page itself.
const CHART_HEADERS = {
  "Content-Type": "text/html; charset=utf-8",
  "Cache-Control": "private, no-store",
  "X-Robots-Tag": "noindex, nofollow, noarchive",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  // Inline script and styles are the page itself; it may only load exercise thumbnails over HTTPS.
  "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    + "img-src https: data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
};

const OWNER = 'primary'; // The existing Worker and its read credential serve one Hevy account.
const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const TOKEN = /^([0-9a-f-]{36})\.(\d{10})\.([A-Za-z0-9_-]{43})$/;
const TTL = 30 * 24 * 60 * 60;
const encoder = new TextEncoder();
const privateHeaders = {
  'Cache-Control': 'private, no-store',
  'Referrer-Policy': 'no-referrer',
  'X-Robots-Tag': 'noindex, nofollow, noarchive',
  'X-Content-Type-Options': 'nosniff',
};
const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  Response.json(body, { status, headers: { ...privateHeaders, ...headers } });
const denied = () => json({ error: 'report_unavailable' }, 404);
const methodNotAllowed = (method: string) => json({ error: 'method_not_allowed' }, 405, { Allow: method });

const signedData = (id: string, expiry: string, origin: string) => encoder.encode(
  JSON.stringify(['lift-intelligence:report:open:v1', origin, OWNER, id, expiry]),
);
async function key(secret: string) {
  return crypto.subtle.importKey('raw', encoder.encode(secret), { name: 'HMAC', hash: 'SHA-256' },
    false, ['sign', 'verify']);
}

async function verify(secret: string, token: string, origin: string, now: number) {
  const match = TOKEN.exec(token);
  if (!match) return null;
  const [, id, expiry, signature] = match;
  if (!UUID.test(id) || +expiry <= now || +expiry > now + TTL) return null;
  const buffer = Uint8Array.from(atob(signature.replace(/-/g, '+').replace(/_/g, '/') + '='), ch => ch.charCodeAt(0));
  return await crypto.subtle.verify('HMAC', await key(secret), buffer, signedData(id, expiry, origin)) ? id : null;
}

type ReportColumns = { workout_id: string; report_json: string; chart_html: string | null };
const ownerReport = <Column extends keyof ReportColumns>(env: Env, id: string, column: Column) =>
  env.DB.prepare(`SELECT ${column} FROM workout_reports WHERE workout_id = ? AND owner = ?`)
    .bind(id, OWNER).first<Pick<ReportColumns, Column>>();

async function shell(env: Env, origin: string) {
  if (!env.REPORT_ASSETS) return json({ error: 'report_assets_unavailable' }, 503);
  const asset = await env.REPORT_ASSETS.fetch(new Request(origin + '/'));
  if (!asset.ok) return json({ error: 'report_assets_unavailable' }, 503);
  return new Response(asset.body, { headers: { ...privateHeaders, 'Content-Type': 'text/html; charset=utf-8',
    'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
      + "img-src https://pump-app.s3.eu-west-2.amazonaws.com; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
  } });
}

export async function handleReports(request: Request, env: Env, url: URL) {
  const path = url.pathname;
  const upload = path.match(/^\/api\/reports\/([^/]+)$/);
  if (path === '/report' && request.method === 'GET') return shell(env, url.origin);
  if (!env.REPORT_SIGNING_KEY || env.REPORT_SIGNING_KEY.length < 32 || !env.DB)
    return json({ error: 'not_configured' }, 503);

  async function body(limit: number): Promise<Record<string, unknown> | null> {
    if (!/^application\/json(?:\s*;|$)/i.test(request.headers.get('Content-Type') || '')) throw { status: 415 };
    return JSON.parse(await limitedBody(request, limit, 5000));
  }

  if (upload) {
    if (request.method !== 'PUT') return methodNotAllowed('PUT');
    if (!env.CHART_UPLOAD_AUTH || env.CHART_UPLOAD_AUTH.length < 32) return json({ error: 'not_configured' }, 503);
    if (!await authorized(request, env.CHART_UPLOAD_AUTH)) return json({ error: 'unauthorized' }, 401);
    const id = upload[1];
    if (!UUID.test(id)) return json({ error: 'invalid_workout_id' }, 400);
    let payload;
    try { payload = await body(768 * 1024); }
    catch (error) { return json({ error: 'invalid_body' }, errorStatus(error)); }
    if (!validReport(payload?.report) || (payload.chart !== null
      && (typeof payload.chart !== 'string' || !payload.chart.startsWith('<!doctype html>') || !payload.report.cardio))) {
      return json({ error: 'invalid_report' }, 400);
    }
    const { report } = payload;
    const chart = report.cardio ? payload.chart ?? null : null;
    if (report.cardio) report.cardio.originalChartAvailable = Boolean(chart);
    const now = clock();
    const expiry = String(now + TTL);
    const signature = new Uint8Array(await crypto.subtle.sign('HMAC', await key(env.REPORT_SIGNING_KEY),
      signedData(id, expiry, url.origin)));
    const encoded = btoa(String.fromCharCode(...signature)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    const link = `${url.origin}/report#${id}.${expiry}.${encoded}`;
    const message = reportEmail(link, url.origin);
    const stored = await env.DB.prepare(`INSERT INTO workout_reports (workout_id, owner, report_json, chart_html, updated_at)
      VALUES (?, ?, ?, ?, ?) ON CONFLICT(workout_id) DO UPDATE SET report_json = excluded.report_json,
      chart_html = excluded.chart_html, updated_at = excluded.updated_at WHERE workout_reports.owner = excluded.owner
      RETURNING workout_id`).bind(id, OWNER, JSON.stringify(report), chart, now).first();
    return stored ? json({ url: link, ...message }) : denied();
  }

  if (path === '/report/session') {
    if (request.method !== 'POST') return methodNotAllowed('POST');
    if (request.headers.get('Origin') !== url.origin) return denied();
    let token;
    try { token = (await body(512))?.token; }
    catch { return denied(); }
    if (typeof token !== 'string') return denied();
    const now = clock();
    const id = await verify(env.REPORT_SIGNING_KEY, token, url.origin, now);
    if (!id || !await ownerReport(env, id, 'workout_id')) return denied();
    const path = '/report/' + id;
    const maxAge = Number(token.split('.')[1]) - now;
    return json({ path }, 200, {
      'Set-Cookie': `__Secure-li-report=${token}; Path=${path}; Max-Age=${maxAge}; Secure; HttpOnly; SameSite=Strict`,
    });
  }

  const view = path.match(/^\/report\/([0-9a-f-]{36})(?:\/(data|chart))?$/);
  if (!view || !UUID.test(view[1])) return denied();
  if (request.method !== 'GET') return methodNotAllowed('GET');
  const [, id, mode] = view;
  const cookie = request.headers.get('Cookie')?.match(/(?:^|;\s*)__Secure-li-report=([^;]+)/)?.[1] ?? '';
  if (await verify(env.REPORT_SIGNING_KEY, cookie, url.origin, clock()) !== id) return denied();
  if (mode === 'data') {
    const row = await ownerReport(env, id, 'report_json');
    return row ? new Response(row.report_json, {
      headers: { ...privateHeaders, 'Content-Type': 'application/json; charset=utf-8' },
    }) : denied();
  }
  if (mode === 'chart') {
    const row = await ownerReport(env, id, 'chart_html');
    return row?.chart_html ? new Response(url.searchParams.get('appearance') === 'report' ? themedChart(row.chart_html) : row.chart_html, {
      headers: { ...CHART_HEADERS, 'Content-Security-Policy': CHART_HEADERS['Content-Security-Policy']
        .replace("frame-ancestors 'none'", "frame-ancestors 'self'") + '; sandbox allow-scripts' },
    }) : denied();
  }
  return await ownerReport(env, id, 'workout_id') ? shell(env, url.origin) : denied();
}
