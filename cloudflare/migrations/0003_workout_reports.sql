CREATE TABLE workout_reports (
  workout_id TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  report_json TEXT NOT NULL,
  chart_html TEXT,
  updated_at INTEGER NOT NULL
);
