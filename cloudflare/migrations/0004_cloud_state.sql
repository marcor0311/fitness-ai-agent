-- Estado mínimo que la nube conserva además de la cola y los reportes. Ver docs/architecture/data-storage.md.

-- Estado de envío por entrenamiento: impide un segundo correo desde cualquier máquina.
CREATE TABLE deliveries (
  workout_id TEXT PRIMARY KEY,
  status TEXT NOT NULL CHECK (status IN ('analyzed', 'sending', 'sent', 'uncertain', 'failed')),
  gmail_message_id TEXT,
  updated_at INTEGER NOT NULL
);

-- Resumen por entrenamiento de todo el historial: alcanza para el radar muscular y las tendencias.
CREATE TABLE workout_summaries (
  workout_id TEXT PRIMARY KEY,
  routine_id TEXT,
  start_time TEXT NOT NULL,
  summary_json TEXT NOT NULL CHECK (json_valid(summary_json)),
  updated_at INTEGER NOT NULL
);
CREATE INDEX summaries_by_routine ON workout_summaries(routine_id, start_time);

-- Último entrenamiento completo de cada rutina con su orden real: base del próximo reporte.
CREATE TABLE routine_baselines (
  routine_id TEXT PRIMARY KEY,
  workout_id TEXT NOT NULL,
  start_time TEXT NOT NULL,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  order_json TEXT CHECK (order_json IS NULL OR json_valid(order_json)),
  updated_at INTEGER NOT NULL
);

-- Catálogo de ejercicios de Hevy usado por los reportes.
CREATE TABLE exercise_templates (
  id TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  updated_at INTEGER NOT NULL
);

-- La retención de eventos cuenta desde su procesamiento, no desde su llegada.
ALTER TABLE webhook_events ADD COLUMN processed_at INTEGER;

-- La gráfica vive solo en workout_reports.chart_html y vence con el enlace del reporte.
DROP TABLE charts;
