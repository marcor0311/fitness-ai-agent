/** The subset of the Cloudflare bindings used by the Worker and its SQLite tests. */
type D1Value = string | number | null;

interface Statement {
  bind(...values: D1Value[]): Statement;
  first<Row>(): Promise<Row | null>;
  all<Row>(): Promise<{ results: Row[] }>;
  run(): Promise<unknown>;
}

export interface Env {
  DB: {
    prepare(sql: string): Statement;
    batch(statements: Statement[]): Promise<unknown>;
  };
  REPORT_ASSETS?: { fetch(request: Request): Promise<Response> };
  HEVY_API_KEY?: string;
  HEVY_WEBHOOK_AUTH?: string;
  READ_API_AUTH?: string;
  CHART_UPLOAD_AUTH?: string;
  REPORT_SIGNING_KEY?: string;
  HEVY_WEB_API_KEY?: string;
  HEVY_USERNAME?: string;
}

export interface ExecutionContext {
  waitUntil(promise: Promise<unknown>): void;
}
