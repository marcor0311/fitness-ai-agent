"""Copia local completa en SQLite: historial, catálogo, pulso, reportes versionados y entregas.

Ver docs/architecture/data-storage.md. Solo usa la biblioteca estándar.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from .workout import fingerprint, key

SCHEMA_VERSION = 2
DELIVERY_STATES = ("analyzed", "sending", "sent", "uncertain", "failed")

SCHEMA = """
CREATE TABLE workouts (
  id TEXT PRIMARY KEY,
  routine_id TEXT,
  title TEXT NOT NULL,
  start_time TEXT NOT NULL,
  end_time TEXT,
  updated_at TEXT,
  fingerprint TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('hevy', 'webhook')),
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  stored_at TEXT NOT NULL,
  deleted_at TEXT
);
CREATE INDEX workouts_by_routine ON workouts(routine_id, start_time);
CREATE INDEX workouts_by_start ON workouts(start_time);

CREATE TABLE exercise_templates (
  id TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  stored_at TEXT NOT NULL
);

CREATE TABLE heart_rate (
  workout_id TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
  stored_at TEXT NOT NULL
);

CREATE TABLE reports (
  workout_id TEXT NOT NULL,
  revision INTEGER NOT NULL,
  analysis_version TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  routine_id TEXT,
  context_json TEXT NOT NULL CHECK (json_valid(context_json)),
  report_json TEXT CHECK (report_json IS NULL OR json_valid(report_json)),
  meta_json TEXT CHECK (meta_json IS NULL OR json_valid(meta_json)),
  created_at TEXT NOT NULL,
  PRIMARY KEY (workout_id, revision)
);
CREATE INDEX reports_by_routine ON reports(routine_id, created_at);

CREATE TABLE deliveries (
  workout_id TEXT PRIMARY KEY,
  status TEXT NOT NULL CHECK (status IN ('analyzed', 'sending', 'sent', 'uncertain', 'failed')),
  failures INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  gmail_message_id TEXT,
  updated_at TEXT NOT NULL
);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fresh = not self.path.exists()
        if fresh:
            # Crear el archivo privado antes de que SQLite escriba datos en él.
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.migrate()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def migrate(self):
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ValueError(f"{self.path} usa un esquema más nuevo ({version}); actualizá el agente.")
        if version < 1:
            with self.db:
                self.db.executescript(SCHEMA)
                self.db.execute("PRAGMA user_version = 1")
        if version < 2:
            with self.db:
                self.db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                self.db.execute("PRAGMA user_version = 2")

    def meta(self, name):
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (name,)).fetchone()
        return row[0] if row else None

    def set_meta(self, name, value):
        with self.db:
            self.db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                            (name, value))

    # Entrenamientos

    def put_workout(self, workout, source):
        """Guarda o actualiza un entrenamiento. Devuelve 'added', 'updated' o 'unchanged'."""
        if not isinstance(workout, dict) or not workout.get("id") or not workout.get("start_time"):
            raise ValueError("Entrenamiento sin ID o sin fecha de inicio.")
        wid, print_ = key(workout), fingerprint(workout)
        row = self.db.execute("SELECT fingerprint, deleted_at FROM workouts WHERE id = ?", (wid,)).fetchone()
        if row and row["fingerprint"] == print_ and row["deleted_at"] is None:
            return "unchanged"
        with self.db:
            self.db.execute(
                """INSERT INTO workouts (id, routine_id, title, start_time, end_time, updated_at, fingerprint, source,
                                         payload_json, stored_at, deleted_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                   ON CONFLICT(id) DO UPDATE SET routine_id = excluded.routine_id, title = excluded.title,
                     start_time = excluded.start_time, end_time = excluded.end_time, updated_at = excluded.updated_at,
                     fingerprint = excluded.fingerprint, source = excluded.source,
                     payload_json = excluded.payload_json, stored_at = excluded.stored_at, deleted_at = NULL""",
                (wid, workout.get("routine_id"), workout.get("title") or "", workout["start_time"],
                 workout.get("end_time"), workout.get("updated_at"), print_, source, dumps(workout), now()))
        return "updated" if row else "added"

    def mark_deleted(self, workout_ids):
        """Marca como borrados en Hevy los entrenamientos indicados, sin perder su contenido."""
        stamp = now()
        with self.db:
            return sum(self.db.execute("UPDATE workouts SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                                       (stamp, wid.lower())).rowcount for wid in workout_ids)

    def workout(self, workout_id):
        row = self.db.execute("SELECT payload_json FROM workouts WHERE id = ? AND deleted_at IS NULL",
                              (workout_id.lower(),)).fetchone()
        return json.loads(row[0]) if row else None

    def workouts(self, routine_id=None, before=None):
        """Entrenamientos vigentes en orden cronológico, opcionalmente de una rutina o anteriores a una fecha."""
        query, args = "SELECT payload_json FROM workouts WHERE deleted_at IS NULL", []
        if routine_id is not None:
            query, args = query + " AND routine_id = ?", args + [routine_id]
        if before is not None:
            query, args = query + " AND start_time < ?", args + [before]
        return [json.loads(row[0]) for row in self.db.execute(query + " ORDER BY start_time, id", args)]

    def workout_ids(self):
        return {row[0] for row in self.db.execute("SELECT id FROM workouts WHERE deleted_at IS NULL")}

    # Catálogo

    def put_templates(self, templates):
        stamp, count = now(), 0
        with self.db:
            for item in templates:
                if isinstance(item, dict) and item.get("id"):
                    self.db.execute("""INSERT INTO exercise_templates (id, payload_json, stored_at) VALUES (?, ?, ?)
                                       ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json,
                                       stored_at = excluded.stored_at""", (item["id"], dumps(item), stamp))
                    count += 1
        return count

    def templates(self):
        return {row[0]: json.loads(row[1]) for row in self.db.execute("SELECT id, payload_json FROM exercise_templates")}

    # Pulso

    def put_heart_rate(self, capture):
        if not isinstance(capture, dict) or not capture.get("id"):
            raise ValueError("Captura de pulso sin ID.")
        with self.db:
            self.db.execute("""INSERT INTO heart_rate (workout_id, payload_json, stored_at) VALUES (?, ?, ?)
                               ON CONFLICT(workout_id) DO UPDATE SET payload_json = excluded.payload_json,
                               stored_at = excluded.stored_at""", (capture["id"].lower(), dumps(capture), now()))

    def heart_rate(self, workout_id):
        row = self.db.execute("SELECT payload_json FROM heart_rate WHERE workout_id = ?",
                              (workout_id.lower(),)).fetchone()
        return json.loads(row[0]) if row else None

    # Reportes

    def add_report(self, workout_id, context, report=None, meta=None, routine_id=None, created_at=None):
        """Guarda una versión nueva del reporte; repetir la misma huella y versión no la duplica."""
        wid = workout_id.lower()
        version, print_ = context["analysis_version"], context["workout"]["fingerprint"]
        latest = self.db.execute("""SELECT revision, analysis_version, fingerprint, report_json FROM reports
                                    WHERE workout_id = ? ORDER BY revision DESC LIMIT 1""", (wid,)).fetchone()
        if latest and (latest["analysis_version"], latest["fingerprint"]) == (version, print_) \
                and latest["report_json"] == (dumps(report) if report is not None else None):
            return latest["revision"]
        revision = (latest["revision"] if latest else 0) + 1
        with self.db:
            self.db.execute("""INSERT INTO reports (workout_id, revision, analysis_version, fingerprint, routine_id,
                                                   context_json, report_json, meta_json, created_at)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (wid, revision, version, print_, routine_id, dumps(context),
                             dumps(report) if report is not None else None,
                             dumps(meta) if meta is not None else None, created_at or now()))
        return revision

    def reports(self, routine_id, before=None, limit=5):
        """Última versión de los reportes previos de una rutina, del más reciente al más antiguo."""
        query = """SELECT r.workout_id, r.revision, r.analysis_version, r.context_json, r.report_json, r.created_at
                   FROM reports r JOIN workouts w ON w.id = r.workout_id
                   WHERE r.routine_id = ? AND w.deleted_at IS NULL
                     AND r.revision = (SELECT MAX(revision) FROM reports x WHERE x.workout_id = r.workout_id)"""
        args = [routine_id]
        if before is not None:
            query, args = query + " AND w.start_time < ?", args + [before]
        rows = self.db.execute(query + " ORDER BY w.start_time DESC LIMIT ?", args + [limit])
        return [{"workout_id": row["workout_id"], "revision": row["revision"],
                 "analysis_version": row["analysis_version"], "context": json.loads(row["context_json"]),
                 "report": json.loads(row["report_json"]) if row["report_json"] else None,
                 "created_at": row["created_at"]} for row in rows]

    # Entregas

    def set_delivery(self, workout_id, status, *, failures=None, last_error=None, gmail_message_id=None):
        if status not in DELIVERY_STATES:
            raise ValueError(f"Estado de entrega desconocido: {status}")
        with self.db:
            self.db.execute("""INSERT INTO deliveries (workout_id, status, failures, last_error, gmail_message_id, updated_at)
                               VALUES (?, ?, ?, ?, ?, ?)
                               ON CONFLICT(workout_id) DO UPDATE SET status = excluded.status,
                                 failures = excluded.failures, last_error = excluded.last_error,
                                 gmail_message_id = COALESCE(excluded.gmail_message_id, deliveries.gmail_message_id),
                                 updated_at = excluded.updated_at""",
                            (workout_id.lower(), status, failures or 0, last_error, gmail_message_id, now()))

    def delivery(self, workout_id):
        row = self.db.execute("SELECT * FROM deliveries WHERE workout_id = ?", (workout_id.lower(),)).fetchone()
        return dict(row) if row else None

    def counts(self):
        tables = ("workouts", "exercise_templates", "heart_rate", "reports", "deliveries")
        result = {name: self.db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in tables}
        result["deleted_workouts"] = self.db.execute(
            "SELECT COUNT(*) FROM workouts WHERE deleted_at IS NOT NULL").fetchone()[0]
        span = self.db.execute("SELECT MIN(start_time), MAX(start_time) FROM workouts WHERE deleted_at IS NULL").fetchone()
        result["first"], result["last"] = span[0], span[1]
        return result


def read_json(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def import_local(store, data):
    """Copia a SQLite lo que hoy vive en archivos de data/. No borra ni modifica los archivos."""
    data = Path(data)
    summary = {"workouts": 0, "heart_rate": 0, "reports": 0, "deliveries": 0, "skipped": []}
    received = data / "cloud-workouts.json"
    if received.exists():
        for workout in read_json(received).get("workouts", {}).values():
            if workout.get("start_time"):
                summary["workouts"] += store.put_workout(workout, "webhook") != "unchanged"
    snapshot = data / "snapshot.json"
    if snapshot.exists():
        content = read_json(snapshot)
        for entry in content.get("sessions", []):
            workout = entry.get("workout")
            if isinstance(workout, dict) and workout.get("start_time"):
                summary["workouts"] += store.put_workout(workout, "hevy") != "unchanged"
        store.put_templates(content.get("exercise_templates", {}).values())
    for path in sorted((data / "heart-rate").glob("*.json")):
        try:
            store.put_heart_rate(read_json(path))
            summary["heart_rate"] += 1
        except (ValueError, OSError) as error:
            summary["skipped"].append(f"{path.name}: {error}")
    for path in sorted((data / "coach").glob("*.json")):
        try:
            entry = read_json(path)
        except (ValueError, OSError) as error:
            summary["skipped"].append(f"{path.name}: {error}")
            continue
        context = entry.get("context") if isinstance(entry, dict) else None
        if not isinstance(context, dict) or "workout" not in context:
            continue  # Capturas y entradas del modelo, no reportes del registro.
        wid = context["workout"]["id"]
        stored = store.workout(wid)
        store.add_report(wid, context, entry.get("report"), entry.get("meta"),
                         routine_id=stored.get("routine_id") if stored else None,
                         created_at=entry.get("analyzed_at"))
        summary["reports"] += 1
        if entry.get("status") in DELIVERY_STATES:
            store.set_delivery(wid, entry["status"], failures=entry.get("failures"),
                               last_error=entry.get("last_error"), gmail_message_id=entry.get("gmail_message_id"))
            summary["deliveries"] += 1
    return summary


def backfill(store, client, log=print):
    """Carga inicial o reconciliación completa desde la API oficial de Hevy."""
    log("Consultando el historial completo de Hevy…")
    history = client.workouts()
    result = {"added": 0, "updated": 0, "unchanged": 0}
    for workout in history:
        result[store.put_workout(workout, "hevy")] += 1
    # Lo que ya no está en Hevy se marca como borrado; se conserva por si tiene reportes.
    present = {key(workout) for workout in history}
    result["deleted"] = store.mark_deleted(store.workout_ids() - present)
    log("Consultando el catálogo de ejercicios…")
    result["templates"] = store.put_templates(client.exercise_templates())
    # Solo una carga completa permite afirmar que el historial local está completo.
    store.set_meta("backfilled_at", now())
    return result


def default_path(root):
    return Path(root) / "data" / "fitness.db"


def open_default(root):
    return Store(default_path(root))



def cloud_state(store, summarize):
    """Lo mínimo que la nube conserva del historial: resúmenes, catálogo y la última sesión de cada rutina."""
    templates = store.templates()
    workouts = store.workouts()
    summaries = [item for item in (summarize(workout, templates) for workout in workouts) if item]
    baselines = {}
    for workout in workouts:  # Orden cronológico: queda la más reciente de cada rutina.
        if workout.get("routine_id"):
            baselines[workout["routine_id"]] = workout
    return summaries, [dict(value, id=name) for name, value in templates.items()], list(baselines.values())
