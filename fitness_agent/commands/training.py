"""Synchronize workouts, review sessions and apply intentional routine edits."""

from datetime import datetime, timedelta, timezone
from getpass import getpass
import json
import os
from pathlib import Path
import sys

from .. import cloud, routines, runtime, session_report, store
from ..hevy import HevyClient, HevyError, NotFound, select_routines
from ..review import build_snapshot, load_preferences, render_report, timestamp
from ..runtime import private_write


def setup():
    if runtime.credential("HEVY_API_KEY").strip():
        raise HevyError("HEVY_API_KEY ya está configurada. Editá .env si necesitás reemplazarla.")
    if not sys.stdin.isatty():
        raise HevyError("Ejecutá setup en una terminal interactiva para ocultar la clave.")
    print("Generá tu API key en https://hevy.com/settings?developer")
    print("La clave se guardará solo en .env, excluido de Git.")
    key = getpass("API key de Hevy (entrada oculta): ").strip()
    if not key or any(c.isspace() for c in key):
        raise HevyError("La clave está vacía o contiene espacios.")
    # Validar la credencial antes de guardarla, sin imprimir datos de la cuenta.
    HevyClient(key).routines()
    runtime.save_credentials(HEVY_API_KEY=key)
    print("Credencial validada y guardada. Ejecutá: python3 -m fitness_agent sync")


def sync(weeks):
    folder = runtime.ROOT / "data"
    # Validar preferencias antes de consultar Hevy: un archivo inválido no debe reemplazar la descarga.
    preferences = load_preferences(folder / "preferences.json")
    client = HevyClient(runtime.load_key())
    print("Consultando rutinas de Hevy…", flush=True)
    routines = select_routines(client.routines())
    print("Encontradas B, D y E. Consultando historial paginado…", flush=True)
    workouts = client.workouts()
    template_ids = {ex["exercise_template_id"] for r in routines for ex in r.get("exercises", [])}
    # Primero acotar el historial para no consultar catálogos de rutinas inactivas.
    snapshot = build_snapshot(routines, workouts, {}, weeks, preferences=preferences)
    for entry in snapshot["sessions"]:
        template_ids.update(ex["exercise_template_id"] for ex in entry["workout"].get("exercises", []))
    templates = {}
    for template_id in sorted(template_ids):
        templates[template_id] = client.exercise(template_id)
    snapshot["exercise_templates"] = templates
    # Generar todo antes de reemplazar la última descarga válida.
    report = render_report(snapshot)
    private_write(folder / "snapshot.json", json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    private_write(folder / "review.md", report)
    print(f"Descargadas {len(routines)} rutinas y {len(snapshot['sessions'])} sesiones en {weeks} semanas.")
    print(f"Datos: {folder / 'snapshot.json'}")
    print(f"Revisión: {folder / 'review.md'}")


def pull():
    folder = runtime.ROOT / "data"
    client = cloud.CloudClient(runtime.load_read_auth(), os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL))
    print("Consultando entrenamientos recibidos por el webhook…", flush=True)
    with store.open_default(runtime.ROOT) as db:
        result = cloud.pull(client, folder / "cloud-workouts.json", folder / "cloud-cursor.json", private_write, db=db)
    print(f"Nuevos: {result['added']}. Actualizados: {result['updated']}. Total local: {result['total']}.")
    if result.get("ack_error"):
        print(f"La nube conserva los entrenamientos: {result['ack_error']}")
    print(f"Datos: {folder / 'cloud-workouts.json'}")


def routine_export(reference, out):
    client = HevyClient(runtime.load_key())
    routine = client.routine(routines.find_routine(client.routines(), reference)["id"])
    path = Path(out) if out else runtime.ROOT / "data" / "routines" / f"{routine['id']}.json"
    private_write(path, json.dumps(routines.export(routine), ensure_ascii=False, indent=2) + "\n")
    print(f"Exportada '{routine['title']}' (versión {routine.get('updated_at')}).")
    print(f"Editá {path} y revisá con: python3 -m fitness_agent routine apply {path}")


def routine_apply(file, confirm):
    try:
        proposal = json.loads(Path(file).read_text(encoding="utf-8"))
    except ValueError:
        raise HevyError(f"{file} no es JSON válido.") from None

    def backup(routine_id, now, content):
        path = runtime.ROOT / "data" / "changes" / f"{routine_id}-{now.strftime('%Y%m%dT%H%M%SZ')}.json"
        private_write(path, content)
        return path

    result = routines.apply(HevyClient(runtime.load_key()), proposal, backup, confirm)
    if result["status"] == "sin_cambios":
        print("La rutina en Hevy ya coincide con el archivo. No se escribió nada.")
        return
    print("Cambios:")
    for line in result["changes"]:
        print(f"  {line}")
    if result["status"] == "simulacion":
        print("Simulación: no se escribió nada. Para aplicar, repetí con --confirm.")
    else:
        print(f"Aplicado y verificado con una nueva lectura (versión {result['updated_at']}).")
        print(f"Respaldo del estado anterior: {result['backup']}")


def report(workout_id, force):
    folder = runtime.ROOT / "data"
    preferences = load_preferences(folder / "preferences.json")
    targets = []
    if workout_id:
        client = HevyClient(runtime.load_key())
        targets.append(client.workout(workout_id))
    else:
        result = cloud.pull(cloud.CloudClient(runtime.load_read_auth(), os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL)),
                            folder / "cloud-workouts.json", folder / "cloud-cursor.json", private_write)
        print(f"Webhook: {result['added']} nuevos, {result['total']} en total.")
        targets = list(cloud.read_json(folder / "cloud-workouts.json", {"workouts": {}})["workouts"].values())
        if not targets:
            print("No hay entrenamientos recibidos para reportar.")
            return
        client = HevyClient(runtime.load_key())
    print("Consultando historial de Hevy…", flush=True)
    history = client.workouts()
    dated = [timestamp(w["start_time"]) for w in targets if w.get("start_time")]
    earliest = (min(dated) if dated else datetime.now(timezone.utc)) - timedelta(days=28)
    relevant = targets + [w for w in history if w.get("start_time") and timestamp(w["start_time"]) >= earliest]
    templates = {}
    for template_id in sorted({e["exercise_template_id"] for w in relevant for e in w.get("exercises", [])}):
        try:
            templates[template_id] = client.exercise(template_id)
        except NotFound:
            continue
    cache = {}

    def load_routine(routine_id):
        if routine_id not in cache:
            try:
                cache[routine_id] = client.routine(routine_id)
            except NotFound:
                cache[routine_id] = None
        return cache[routine_id]

    result = session_report.generate(targets, history, load_routine, templates, preferences, folder / "reports",
                                     private_write, datetime.now(timezone.utc), force)
    print(f"Reportes generados: {len(result['generated'])}. Sin cambios: {len(result['unchanged'])}.")
    for generated in result["generated"]:
        print(f"  {folder / 'reports' / (generated.lower() + '.md')}")


def store_command(action, limit=None):
    with store.open_default(runtime.ROOT) as db:
        if action == "import":
            result = store.import_local(db, runtime.ROOT / "data")
            print(f"Importados: {result['workouts']} entrenamientos, {result['heart_rate']} capturas de pulso, "
                  f"{result['captures']} capturas de Hevy Web, "
                  f"{result['reports']} reportes y {result['deliveries']} estados de entrega.")
            for item in result["skipped"]:
                print(f"  Omitido: {item}")
        elif action == "backfill":
            result = store.backfill(db, HevyClient(runtime.load_key()))
            print(f"Historial: {result['added']} nuevos, {result['updated']} actualizados, "
                  f"{result['unchanged']} sin cambios, {result['deleted']} ya no están en Hevy. "
                  f"Catálogo: {result['templates']} ejercicios.")
        elif action == "captures":
            from .. import hevy_web
            from ..coach.cardiovascular import snapshot_from_chart
            result = store.fetch_captures(db, lambda wid: snapshot_from_chart(hevy_web.chart_inputs(
                hevy_web.public_workout(wid))), limit=limit)
            print(f"Capturas de Hevy Web: {result['saved']} guardadas de {result['pending']} pendientes.")
            if result["missing"]:
                print(f"  Sin entrenamiento público: {len(result['missing'])}")
            if result["stopped"]:
                print(f"  Detenido: {result['stopped']} Volvé a correr el comando para seguir.")
        elif action == "reports":
            from ..coach import metrics
            preferences = load_preferences(runtime.ROOT / "data" / "preferences.json") or {}
            result = store.rebuild_reports(db, metrics.build,
                                           timezone_name=preferences.get("timezone") or "America/Costa_Rica")
            print(f"Reportes deterministas: {result['saved']} nuevos, {result['updated']} actualizados, "
                  f"{result['unchanged']} sin cambios.")
            for item in result["skipped"]:
                print(f"  Omitido: {item}")
        elif action == "push":
            from ..coach.metrics import workout_summary
            auth, url = runtime.load_chart_auth(), os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL)
            summaries, templates, baselines = store.cloud_state(db, workout_summary)
            cloud.put_summaries(auth, summaries, url)
            cloud.put_templates(auth, templates, url)
            for workout in baselines:
                capture = db.heart_rate(workout["id"])
                order = {"exercises": capture["exercises"]} if capture and capture.get("exercises") else None
                cloud.put_baseline(auth, workout, order, url)
            print(f"Nube: {len(summaries)} resúmenes, {len(templates)} ejercicios y {len(baselines)} bases de rutina.")
        counts = db.counts()
        span = f" ({counts['first'][:10]} a {counts['last'][:10]})" if counts["first"] else ""
        print(f"{db.path}: {counts['workouts'] - counts['deleted_workouts']} entrenamientos{span}, "
              f"{counts['exercise_templates']} ejercicios, {counts['heart_rate']} capturas de Hevy Web, "
              f"{counts['reports']} versiones de reportes, {counts['deliveries']} entregas.")
