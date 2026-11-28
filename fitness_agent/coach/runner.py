"""Download completed workouts and deliver one Lift Intelligence report per workout."""

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re

from .. import cloud, hevy_web, store
from ..runtime import credential
from ..workout import key
from ..hevy import HevyClient, HevyError
from ..review import load_preferences, timestamp
from . import gmail, graph, memory, metrics, presentation, web_report
from .cardiovascular import snapshot_from_chart
from .chatgpt import ChatGPTSession
from .gmail import GmailAmbiguous, GmailUnavailable
from .private import CoachError, save_settings, settings


MAX_FAILURES = 5
NONRETRYABLE = {"sent", "sending", "uncertain"}


def now():
    return datetime.now(timezone.utc)


def has_pulse(capture):
    return isinstance(capture, dict) and bool((capture.get("biometrics") or {}).get("heart_rate_samples"))


def latest_pulse(workout_id):
    """Captura de Hevy Web con pulso del entrenamiento, si sigue siendo el último del perfil público."""
    username = credential("HEVY_USERNAME").strip()
    if not username:
        raise HevyError("falta HEVY_USERNAME en .env.")
    return snapshot_from_chart(hevy_web.latest_workout(workout_id, username))


class Runner:
    def __init__(self, root, write, load_key, load_read_auth, log=print, *, load_report_auth, fetch_pulse=None):
        self.root, self.write, self.log = root, write, log
        self.fetch_pulse = fetch_pulse or latest_pulse
        self.data = root / "data"
        self.folder = self.data / "coach"
        self.load_key, self.load_read_auth = load_key, load_read_auth
        self.load_report_auth = load_report_auth
        self._db = None

    @property
    def db(self):
        """Copia local completa (data/fitness.db): historial, catálogo, pulso, reportes y entregas."""
        if self._db is None:
            self._db = store.Store(self.data / "fitness.db")
        return self._db

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None

    def ledger_path(self, workout_id):
        if not re.fullmatch(r"[A-Za-z0-9-]+", workout_id):
            raise CoachError("Invalid workout ID.")
        return self.folder / f"{workout_id.lower()}.json"

    def ledger(self, workout_id):
        return cloud.read_json(self.ledger_path(workout_id), {})

    def save(self, workout_id, entry):
        self.write(self.ledger_path(workout_id), json.dumps(entry, ensure_ascii=False, indent=2) + "\n")
        self.record(workout_id, entry)

    def record(self, workout_id, entry):
        """Refleja en SQLite la versión del reporte y el estado de entrega que guarda el registro."""
        context = entry.get("context")
        if isinstance(context, dict) and "workout" in context:
            stored = self.db.workout(workout_id)
            self.db.add_report(workout_id, context, entry.get("report"), entry.get("meta"),
                               routine_id=stored.get("routine_id") if stored else None,
                               created_at=entry.get("analyzed_at"))
        if entry.get("status") in store.DELIVERY_STATES:
            self.db.set_delivery(workout_id, entry["status"], failures=entry.get("failures"),
                                 last_error=entry.get("last_error"),
                                 gmail_message_id=entry.get("gmail_message_id"))

    def since(self):
        value = settings().get("since")
        if not value:
            value = now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            save_settings(since=value)
            self.log(f"Primera ejecución: se informarán entrenamientos desde {value[:10]}.")
        return timestamp(value)

    def pending(self, received):
        start = self.since()
        result = []
        for workout in received:
            if not workout.get("end_time") or not workout.get("start_time") or timestamp(workout["start_time"]) < start:
                continue
            entry = self.ledger(workout["id"])
            if entry.get("status") in NONRETRYABLE:
                continue
            if entry.get("status") == "failed" and entry.get("failures", 0) >= MAX_FAILURES:
                continue
            result.append(workout)
        return result

    def capture(self, workout_id):
        """Captura de Hevy Web guardada: primero SQLite, luego el archivo, que se copia a la base."""
        stored = self.db.heart_rate(workout_id)
        if stored is not None:
            return stored
        stored = cloud.read_json(self.data / "heart-rate" / f"{workout_id.lower()}.json", None)
        if isinstance(stored, dict) and stored.get("id"):
            self.db.put_heart_rate(stored)
        return stored

    def enrichment(self, workout_id, received):
        try:
            stored = self.capture(workout_id)
        except HevyError as error:
            self.log(f"  Biometría omitida: {error}")
            stored = None
        incoming = received.get("enrichment")
        if stored is None and isinstance(incoming, dict) and str(incoming.get("id", "")).lower() == workout_id.lower():
            self.keep_capture(workout_id, incoming)
            stored = incoming
        if has_pulse(stored):
            return stored
        # Sin pulso guardado: se pide ahora, mientras siga siendo el último entrenamiento del perfil público.
        # Una sola petición, sin reintentos; si falla, el reporte sale sin la sección de pulso.
        try:
            fetched = self.fetch_pulse(workout_id)
        except HevyError as error:
            self.log(f"  Pulso no disponible: {error}")
            return stored
        if fetched is None:
            return stored
        self.keep_capture(workout_id, fetched)
        return fetched

    def keep_capture(self, workout_id, capture):
        self.write(self.data / "heart-rate" / f"{workout_id.lower()}.json", json.dumps(capture, ensure_ascii=False) + "\n")
        self.db.put_heart_rate(capture)

    def saved_order(self, workout_id):
        """Saved Hevy Web capture of an earlier workout: the only source of its real exercise order."""
        try:
            return self.capture(workout_id)
        except HevyError:
            return None

    def local_history(self, client):
        """Historial y catálogo desde SQLite. Solo la primera vez se descargan completos de Hevy."""
        if not self.db.meta("backfilled_at"):
            self.log("Primera carga del historial local desde Hevy…")
            try:
                store.backfill(self.db, client, log=self.log)
            except HevyError as error:
                self.log(f"Historial de Hevy omitido: {error}")
                return False
        return True

    def contexts(self, client, targets):
        preferences = load_preferences(self.data / "preferences.json") or {}
        complete = self.local_history(client)
        for received in targets:
            # El entrenamiento recibido se guarda primero: es la versión más reciente de Hevy.
            self.db.put_workout({k: v for k, v in received.items() if k != "enrichment"}, "webhook")
        history = self.db.workouts() if complete else []
        by_id = {key(w): w for w in history}
        templates = self.db.templates()
        for received in targets:
            workout = by_id.get(key(received), received)
            for exercise in workout.get("exercises", []):
                template = exercise.get("exercise_template_id")
                if not template or template in templates:
                    continue
                # Ejercicio nuevo o personalizado: se pide solo ese y queda en la base.
                try:
                    templates[template] = client.exercise(template)
                    self.db.put_templates([dict(templates[template], id=template)])
                except HevyError:
                    templates[template] = {}
            snapshot = self.enrichment(workout["id"], received)
            yield workout, {"history": history, "templates": templates, "snapshot": snapshot,
                            "order_snapshot": self.saved_order,
                            "history_complete": complete and key(workout) in by_id,
                            "timezone": preferences.get("timezone") or "America/Costa_Rica"}

    def run(self, workout_id=None, dry_run=False, preview_dir=None, *, deterministic=False):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.folder / ".run.lock", "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.log("Otra ejecución del agente está en curso; se omite esta.")
                return {"skipped": True}
            try:
                return self._run(workout_id, dry_run, preview_dir, deterministic)
            finally:
                self.close()

    def _run(self, workout_id, dry_run, preview_dir, deterministic):
        summary = {"sent": [], "analyzed": [], "deferred": [], "failed": []}
        config = settings()
        recipient = config.get("email")

        def send_pending(wid, entry):
            if not recipient:
                raise CoachError("Falta tu correo: python -m fitness_agent coach gmail-auth")
            self._deliver(wid, entry, recipient, summary)

        if workout_id:
            existing = self.ledger(workout_id)
            if not dry_run and existing.get("status") in NONRETRYABLE:
                self.log("El entrenamiento ya tiene un envío registrado.")
                return summary
            if not dry_run and self.ready(existing):
                send_pending(workout_id, existing)
                return summary
            hevy = HevyClient(self.load_key())
            targets = [hevy.workout(workout_id)]
        else:
            cloud_client = cloud.CloudClient(self.load_read_auth(), os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL))
            result = cloud.pull(cloud_client, self.data / "cloud-workouts.json", self.data / "cloud-cursor.json", self.write,
                                db=self.db)
            self.log(f"Webhook: {result['added']} nuevos, {result['total']} recibidos en total.")
            if result.get("ack_error"):
                self.log(f"  La nube conserva los entrenamientos descargados: {result['ack_error']}")
            received = cloud.read_json(self.data / "cloud-workouts.json", {"workouts": {}})["workouts"].values()
            targets = self.pending(list(received))

        fresh = []
        for workout in targets:
            entry = self.ledger(workout["id"])
            if self.ready(entry) and not dry_run:
                send_pending(workout["id"], entry)
            else:
                fresh.append(workout)
        if not fresh:
            return summary
        if not dry_run and not recipient:
            raise CoachError("Falta tu correo: python -m fitness_agent coach gmail-auth")
        hevy = hevy if workout_id else HevyClient(self.load_key())
        model = config.get("model") or os.environ.get("COACH_MODEL")
        analyze = None if deterministic else graph.chatgpt_analyzer(
            ChatGPTSession(), model, config.get("reasoning", "high"))

        for workout, source in self.contexts(hevy, fresh):
            wid = workout["id"]
            entry = self.ledger(wid)
            try:
                context = memory.attach(metrics.build(workout, **source), self.db, workout.get("routine_id"))
                self.log(f"Analizando {workout.get('title')} ({wid[:8]})…")

                state = graph.run(context, analyze)
                chart = (web_report.original_chart(source["snapshot"], context["workout"])
                         if context["cardiovascular"] else None)
                if dry_run and preview_dir:
                    html = presentation.render_preview(self.root, self.data, context, state["report"], chart)
                    self.write(Path(preview_dir) / f"{wid.lower()}.html", html)
                elif not dry_run:
                    entry.update(status="analyzed", analyzed_at=now().isoformat(), report=state["report"],
                                 analysis_version=context["analysis_version"],
                                 fingerprint=context["workout"]["fingerprint"], context=context,
                                 meta=state["meta"], original_chart=chart)
                    self.save(wid, entry)
                    self.share(workout, source["templates"])
                if state["meta"].get("fallback"):
                    self.log("  Informe determinista generado sin comentario del modelo.")
            except (CoachError, HevyError) as error:
                if not dry_run:
                    entry.update(status="failed", failures=entry.get("failures", 0) + 1, last_error=str(error),
                                 failed_at=now().isoformat())
                    self.save(wid, entry)
                self.log(f"  Falló: {error}")
                summary["failed"].append(wid)
                continue
            summary["analyzed"].append(wid)
            if not dry_run:
                send_pending(wid, entry)
        return summary

    def cloud_url(self):
        return os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL)

    def share(self, workout, templates):
        """Sube a la nube lo mínimo para reconstruir historial y base: resumen, base de la rutina y catálogo.

        La copia local es la fuente de verdad: si falla, se registra y `store push` lo reconcilia después.
        """
        try:
            auth, url = self.load_report_auth(), self.cloud_url()
            summary = metrics.workout_summary(workout, templates)
            if summary:
                cloud.put_summaries(auth, [summary], url)
            capture = self.saved_order(workout["id"])
            order = {"exercises": capture["exercises"]} if isinstance(capture, dict) and capture.get("exercises") else None
            cloud.put_baseline(auth, {k: v for k, v in workout.items() if k != "enrichment"}, order, url)
            used = {str(item.get("exercise_template_id") or "").lower() for item in workout.get("exercises", [])}
            cloud.put_templates(auth, [dict(value, id=name) for name, value in templates.items()
                                       if name.lower() in used and value], url)
        except (CoachError, HevyError, OSError, ValueError) as error:
            self.log(f"  Resumen en la nube pendiente: {error}")

    @staticmethod
    def ready(entry):
        return entry.get("status") == "analyzed" and entry.get("analysis_version") == metrics.VERSION

    def remote_delivery(self, wid, status, message_id=None):
        try:
            cloud.put_delivery(self.load_report_auth(), wid, status, message_id, self.cloud_url())
        except (CoachError, HevyError, OSError) as error:
            # Local state already blocks a resend from this machine; the cloud keeps "sending", which also blocks it.
            self.log(f"  Estado de envío en la nube sin actualizar: {error}")

    def _deliver(self, wid, entry, recipient, summary):
        if self.ledger(wid).get("status") in NONRETRYABLE:
            return
        sender = settings().get("sender") or recipient
        try:
            dto, chart = presentation.report_payload(self.data, entry["context"], entry.get("report"),
                                                     entry.get("original_chart"))
            notification = cloud.publish_report(self.load_report_auth(), wid, dto, chart,
                                                os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL))
        except (CoachError, HevyError, OSError, ValueError, KeyError) as error:
            entry.update(status="analyzed", last_error=str(error))
            self.save(wid, entry)
            self.log(f"  Reporte pendiente de publicación: {error}")
            summary["deferred"].append(wid)
            return
        for old_field in ("html", "text", "images", "subject"):
            entry.pop(old_field, None)
        title = " ".join(dto["title"].split())
        message = gmail.build_message(sender, recipient, f"Lift Intelligence | {title}",
                                      notification["text"], notification["html"], wid,
                                      sender_name="Lift Intelligence")
        # The cloud keeps the delivery state so no other machine or restored copy sends twice.
        try:
            auth = self.load_report_auth()
            remote = (cloud.get_delivery(auth, wid, self.cloud_url()) or {}).get("status")
            if remote not in NONRETRYABLE:
                remote = cloud.put_delivery(auth, wid, "sending", base_url=self.cloud_url())
                remote = None if remote == "sending" else remote
        except (CoachError, HevyError, OSError) as error:
            entry.update(status="analyzed", last_error=str(error))
            self.save(wid, entry)
            self.log(f"  Correo pospuesto: no se pudo registrar el envío en la nube ({error})")
            summary["deferred"].append(wid)
            return
        if remote in NONRETRYABLE:
            entry.update(status=remote, last_error="La nube ya registra este envío.")
            self.save(wid, entry)
            self.log("  La nube ya registra un envío de este entrenamiento; no se reenvía.")
            return
        # Persist before any send. A crash after submission leaves a non-retryable state.
        entry.update(status="sending", send_attempt_at=now().isoformat())
        self.save(wid, entry)
        try:
            message_id = gmail.send(message)
        except GmailUnavailable as error:
            entry.update(status="analyzed", last_error=str(error))
            self.save(wid, entry)
            self.remote_delivery(wid, "analyzed")
            self.log(f"  Correo pospuesto: {error}")
            summary["deferred"].append(wid)
            return
        except GmailAmbiguous as error:
            entry.update(status="uncertain", last_error=str(error))
            self.save(wid, entry)
            self.remote_delivery(wid, "uncertain")
            self.log(f"  Correo sin confirmar: {error}")
            summary["failed"].append(wid)
            return
        except CoachError as error:
            entry.update(status="analyzed", last_error=str(error))
            self.save(wid, entry)
            self.remote_delivery(wid, "analyzed")
            self.log(f"  Correo no enviado: {error}")
            summary["failed"].append(wid)
            return
        entry.update(status="sent", sent_at=now().isoformat(), gmail_message_id=message_id)
        self.save(wid, entry)
        self.remote_delivery(wid, "sent", message_id)
        self.log(f"  Correo enviado a {recipient}.")
        summary["sent"].append(wid)
