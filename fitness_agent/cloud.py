"""Lectura privada de los entrenamientos que el Worker guardó en D1. Sin dependencias externas."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .hevy import HevyError


DEFAULT_URL = "https://fitness-hevy-webhook.fitness-hevy-webhook.workers.dev"


class NoCloudRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # No reenviar el encabezado de lectura a otro destino.
        raise HevyError("Cloudflare devolvió una redirección inesperada; se canceló la consulta.")


class CloudClient:
    def __init__(self, auth, base_url=DEFAULT_URL, opener=None):
        self.auth = (auth or "").strip()
        if not self.auth.startswith("Bearer ") or len(self.auth) < 32:
            raise HevyError("Falta READ_API_AUTH completo (incluido 'Bearer ').")
        if not base_url.startswith("https://"):
            raise HevyError("La URL del Worker debe usar HTTPS.")
        self.base_url = base_url.rstrip("/")
        self.opener = opener or build_opener(NoCloudRedirects())

    def page(self, cursor):
        url = f"{self.base_url}/api/workouts?" + urlencode({"cursor": cursor})
        req = Request(url, headers={
            # Cloudflare rechaza con 403 el User-Agent predeterminado de urllib.
            "Authorization": self.auth, "Accept": "application/json", "User-Agent": "fitness-agent-cli/1",
        }, method="GET")
        try:
            with self.opener.open(req, timeout=30) as response:
                payload = json.load(response)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            if status == 401:
                raise HevyError("Cloudflare rechazó la lectura. Revisá READ_API_AUTH.") from None
            raise HevyError(f"Error HTTP {status} al consultar Cloudflare.") from None
        except (URLError, TimeoutError, OSError):
            raise HevyError("No se pudo conectar con Cloudflare. Revisá tu conexión y volvé a intentar.") from None
        except (ValueError, UnicodeError):
            raise HevyError("Cloudflare devolvió una respuesta JSON inválida.") from None
        workouts = payload.get("workouts") if isinstance(payload, dict) else None
        following = payload.get("cursor") if isinstance(payload, dict) else None
        if (not isinstance(workouts, list) or not isinstance(following, str) or not following.isdigit()
                or type(payload.get("has_more")) is not bool or int(following) < int(cursor)):
            raise HevyError("Cloudflare devolvió una página con formato inesperado.")
        if any(not isinstance(w, dict) or not isinstance(w.get("id"), str) or not w["id"] for w in workouts):
            raise HevyError("Cloudflare devolvió un entrenamiento sin ID.")
        if payload["has_more"] and following == cursor:
            raise HevyError("La paginación de Cloudflare no avanzó; se detuvo para no repetir páginas.")
        return payload

    def ack(self, cursor):
        """Avisa que todo hasta este cursor ya está guardado localmente: el Worker borra su copia completa."""
        req = Request(f"{self.base_url}/api/workouts/ack", data=json.dumps({"cursor": cursor}).encode(), method="POST",
                      headers={"Authorization": self.auth, "Content-Type": "application/json",
                               "Accept": "application/json", "User-Agent": "fitness-agent-cli/1"})
        try:
            with self.opener.open(req, timeout=30) as response:
                payload = json.load(response)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            raise HevyError(f"Error HTTP {status} al confirmar la descarga en Cloudflare.") from None
        except (URLError, TimeoutError, OSError, ValueError, UnicodeError):
            raise HevyError("No se pudo confirmar la descarga en Cloudflare.") from None
        deleted = payload.get("deleted") if isinstance(payload, dict) else None
        if type(deleted) is not int:
            raise HevyError("Cloudflare devolvió una confirmación inesperada.")
        return deleted


def _send(auth, method, path, body=None, base_url=DEFAULT_URL, opener=None):
    """Lectura o escritura privada del estado que el agente guarda en el Worker (CHART_UPLOAD_AUTH)."""
    auth = (auth or "").strip()
    if not auth.startswith("Bearer ") or len(auth) < 32:
        raise HevyError("Falta CHART_UPLOAD_AUTH completo (incluido 'Bearer ').")
    if not base_url.startswith("https://"):
        raise HevyError("La URL del Worker debe usar HTTPS.")
    headers = {"Authorization": auth, "Accept": "application/json", "User-Agent": "fitness-agent-cli/1"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(base_url.rstrip("/") + path, data=data, method=method, headers=headers)
    try:
        with (opener or build_opener(NoCloudRedirects())).open(req, timeout=60) as response:
            payload = json.load(response)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        if status == 401:
            raise HevyError("Cloudflare rechazó la escritura. Revisá CHART_UPLOAD_AUTH.") from None
        raise HevyError(f"Error HTTP {status} al guardar en Cloudflare.") from None
    except (URLError, TimeoutError, OSError):
        raise HevyError("No se pudo conectar con Cloudflare.") from None
    except (ValueError, UnicodeError):
        raise HevyError("Cloudflare devolvió una respuesta JSON inválida.") from None
    if not isinstance(payload, dict):
        raise HevyError("Cloudflare devolvió una respuesta inesperada.")
    return payload


def get_delivery(auth, workout_id, base_url=DEFAULT_URL, opener=None):
    delivery = _send(auth, "GET", f"/api/deliveries/{quote(workout_id.lower(), safe='')}",
                     base_url=base_url, opener=opener).get("delivery")
    return delivery if isinstance(delivery, dict) else None


def put_delivery(auth, workout_id, status, gmail_message_id=None, base_url=DEFAULT_URL, opener=None):
    """Registra el estado en la nube. Devuelve el estado vigente: uno enviado nunca vuelve atrás."""
    payload = _send(auth, "PUT", f"/api/deliveries/{quote(workout_id.lower(), safe='')}",
                    {"status": status, "gmail_message_id": gmail_message_id}, base_url, opener)
    return (payload.get("delivery") or {}).get("status")


def put_summaries(auth, summaries, base_url=DEFAULT_URL, opener=None, chunk=500):
    for start in range(0, len(summaries), chunk):
        _send(auth, "PUT", "/api/summaries", {"summaries": summaries[start:start + chunk]}, base_url, opener)
    return len(summaries)


def put_templates(auth, templates, base_url=DEFAULT_URL, opener=None, chunk=500):
    for start in range(0, len(templates), chunk):
        _send(auth, "PUT", "/api/exercise-templates", {"templates": templates[start:start + chunk]}, base_url, opener)
    return len(templates)


def put_baseline(auth, workout, order=None, base_url=DEFAULT_URL, opener=None):
    routine = workout.get("routine_id")
    if not routine:
        return False
    _send(auth, "PUT", f"/api/baselines/{quote(routine, safe='')}", {"workout": workout, "order": order},
          base_url, opener)
    return True


def read_json(path, default):
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        raise HevyError(f"{path.name} está dañado; no se modificó. Revisalo antes de volver a descargar.") from None


def pull(client, store_path, cursor_path, write, max_pages=1000, db=None):
    """Agrega los entrenamientos nuevos al archivo local y guarda el cursor solo después de persistirlos.

    Con `db` (copia local en SQLite) también los guarda ahí y, al terminar, confirma la descarga para que
    el Worker borre su copia completa. Sin `db` no confirma: la nube conserva lo que no está en la base.
    """
    state = read_json(cursor_path, {"cursor": "0"})
    store = read_json(store_path, {"workouts": {}})
    cursor = state.get("cursor") if isinstance(state, dict) else None
    if not isinstance(cursor, str) or not cursor.isdigit():
        raise HevyError(f"{cursor_path.name} no contiene un cursor válido.")
    if not isinstance(store, dict) or not isinstance(store.get("workouts"), dict):
        raise HevyError(f"{store_path.name} no tiene el formato esperado.")
    added = updated = 0
    for _ in range(max_pages):
        page = client.page(cursor)
        for workout in page["workouts"]:
            key = workout["id"].lower()
            if key in store["workouts"]:
                updated += store["workouts"][key] != workout
            else:
                added += 1
            store["workouts"][key] = workout
            if db is not None and workout.get("start_time"):
                db.put_workout(workout, "webhook")
        # Orden obligatorio: si falla la escritura del cursor, la próxima descarga repite la página sin perder datos.
        write(store_path, json.dumps(store, ensure_ascii=False, indent=2) + "\n")
        cursor = page["cursor"]
        write(cursor_path, json.dumps({"cursor": cursor}) + "\n")
        if not page["has_more"]:
            result = {"added": added, "updated": updated, "total": len(store["workouts"]), "cursor": cursor}
            if db is not None and cursor != "0":
                # Si la confirmación falla, la nube conserva los entrenamientos y la próxima descarga la repite.
                try:
                    result["released"] = client.ack(cursor)
                except HevyError as error:
                    result["ack_error"] = str(error)
            return result
    raise HevyError("Se alcanzó el límite de páginas; volvé a ejecutar para continuar desde el cursor guardado.")


def publish_report(auth, workout_id, report, chart=None, base_url=DEFAULT_URL, opener=None):
    """Store a report and receive its one-button notification from the same Worker."""
    from urllib.parse import urlsplit

    auth = (auth or "").strip()
    if not auth.startswith("Bearer ") or len(auth) < 32:
        raise HevyError("Falta CHART_UPLOAD_AUTH completo (incluido 'Bearer ').")
    client = CloudClient(auth, base_url, opener)
    req = Request(f"{client.base_url}/api/reports/{quote(workout_id.lower(), safe='')}",
                  data=json.dumps({"report": report, "chart": chart}, allow_nan=False).encode("utf-8"),
                  method="PUT", headers={"Authorization": client.auth, "Content-Type": "application/json",
                                         "Accept": "application/json", "User-Agent": "fitness-agent-cli/1"})
    try:
        with client.opener.open(req, timeout=30) as response:
            result = json.load(response)
    except HTTPError as error:
        error.close()
        raise HevyError(f"Cloudflare rejected the report upload (HTTP {error.code}).") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise HevyError("Cloudflare did not return a valid report notification.") from None
    origin = urlsplit(client.base_url)
    link = result.get("url") if isinstance(result, dict) else None
    if not isinstance(link, str):
        raise HevyError("Cloudflare did not return an authorized report link.")
    url = urlsplit(link)
    if (url.scheme != "https" or url.netloc != origin.netloc or url.path != "/report" or url.query
            or not url.fragment.startswith(workout_id.lower() + ".")
            or any(not isinstance(result.get(field), str) for field in ("html", "text"))):
        raise HevyError("Cloudflare returned an unexpected report notification.")
    return result
