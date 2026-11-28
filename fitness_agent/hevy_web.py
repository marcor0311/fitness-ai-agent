"""Último entrenamiento desde el perfil público de Hevy Web, sin sesión ni credenciales del usuario.

Hevy Web, sin iniciar sesión, carga GET /public_user_profile/{username}. Su last_workout trae, además de los
ejercicios, la hora de cada serie (completed_at) y la biometría (muestras de pulso, promedio y calorías).
Ninguna otra respuesta sin sesión trae la biometría: /workout/{id} trae las series pero no el pulso.
Por eso este cliente sirve solo para el último entrenamiento, y hay que llamarlo apenas llega el webhook.

Hace una sola petición por llamada y no reintenta: si Hevy la rechaza, se detiene y lo informa.
La clave X-Api-Key es la fija de la web, la misma para cualquier visitante; no identifica al usuario.
"""

from datetime import datetime, timezone
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, build_opener

from .hevy import HevyError, NoRedirects, NotFound, RateLimited
from .runtime import credential


API_URL = "https://api.hevyapp.com"


class NotLatest(HevyError):
    """El entrenamiento pedido ya no es el último del perfil; su biometría no está disponible sin sesión."""


def public_profile(username, opener=None, clock=time.time):
    """Perfil público tal como lo pide Hevy Web sin sesión. Una sola petición, sin reintentos."""
    username = username.strip()
    if not username:
        raise HevyError("Falta el nombre de usuario de Hevy.")
    return _public_get(f"/public_user_profile/{quote(username, safe='')}",
                       f"Hevy no encontró el perfil público de {username}.", opener, clock)


def public_workout(workout_id, opener=None, clock=time.time):
    """Entrenamiento público por ID, con completed_at por serie. No incluye biometría.

    completed_at es cuándo se marcó la serie: si el entrenamiento se registró después, cae fuera de start/end
    y no sirve como orden real (cardiovascular.execution_order lo descarta).
    """
    # Hevy Web distingue mayúsculas: cada entrenamiento conserva el ID tal como lo creó el dispositivo, y la API
    # oficial lo entrega siempre en minúsculas. Se prueba en mayúsculas y, si no aparece, en minúsculas.
    workout_id = workout_id.strip()
    if not workout_id:
        raise HevyError("Falta el ID del entrenamiento.")
    variants = list(dict.fromkeys((workout_id.upper(), workout_id.lower())))
    for index, variant in enumerate(variants):
        try:
            return _public_get(f"/workout/{quote(variant, safe='')}",
                               f"Hevy no encontró el entrenamiento público {workout_id}.", opener, clock)
        except NotFound:
            if index == len(variants) - 1:
                raise


def _public_get(path, not_found, opener=None, clock=time.time):
    key = credential("HEVY_WEB_API_KEY").strip()
    if not key:
        raise HevyError("Falta HEVY_WEB_API_KEY en .env para leer el perfil público.")
    request = Request(f"{API_URL}{path}", headers={
        "Accept": "application/json, text/plain, */*",
        "Hevy-Platform": "web",
        "X-Api-Key": key,
        "X-Client-Time": str(int(clock())),
    })
    try:
        with (opener or build_opener(NoRedirects())).open(request, timeout=30) as response:
            payload = json.load(response)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        if status == 404:
            raise NotFound(not_found) from None
        if status == 429:
            raise RateLimited("Hevy pidió esperar (429). No se reintenta; probá en unos 5 minutos.") from None
        if status in (401, 403):
            raise HevyError(f"Hevy rechazó la consulta sin sesión ({status}). Puede que el perfil ya no sea público "
                            "o que Hevy cambiara su web.") from None
        raise HevyError(f"Error HTTP {status} al consultar el perfil público de Hevy.") from None
    except (URLError, TimeoutError, OSError):
        raise HevyError("No se pudo conectar con Hevy.") from None
    except (ValueError, UnicodeError):
        raise HevyError("Hevy devolvió una respuesta JSON inválida.") from None
    if not isinstance(payload, dict):
        raise HevyError("Hevy devolvió un formato inesperado.")
    return payload


def moment(value):
    """Fecha de Hevy con zona horaria: segundos Unix (inicio y fin) o ISO 8601 (series)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str) and value:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise HevyError("Hevy devolvió una fecha sin zona horaria.")
        return parsed
    raise HevyError("Hevy devolvió una fecha con formato inesperado.")


def chart_inputs(workout):
    """Datos para heart_rate.chart_model a partir de un entrenamiento de Hevy Web.

    Los ejercicios se ordenan por su último fin de serie, que es el orden en que se hicieron: la lista de Hevy
    puede venir en otro orden. Se omiten las series sin completed_at y los ejercicios que no tengan ninguna.
    """
    exercises = []
    for exercise in workout.get("exercises") or []:
        ends = [moment(item["completed_at"]) for item in exercise.get("sets") or [] if item.get("completed_at")]
        if ends:
            exercises.append({
                "template_id": exercise.get("exercise_template_id"),
                "title": exercise.get("title") or "Ejercicio",
                "thumbnail_url": exercise.get("custom_exercise_image_url") or exercise.get("thumbnail_url"),
                "set_ends": sorted(ends),
            })
    exercises.sort(key=lambda item: item["set_ends"][-1])
    biometrics = workout.get("biometrics") or {}
    return {
        "id": workout.get("id"),
        "short_id": workout.get("short_id"),
        "title": workout.get("name") or workout.get("title") or "Entrenamiento",
        "start": moment(workout["start_time"]),
        "end": moment(workout["end_time"]),
        "exercises": exercises,
        "biometrics": {
            "total_calories": biometrics.get("total_calories"),
            "average_heart_rate": biometrics.get("average_heart_rate"),
            "heart_rate_samples": biometrics.get("heart_rate_samples") or [],
        },
    }


def latest_workout(workout_id, username, opener=None, clock=time.time):
    """Datos de la gráfica del entrenamiento workout_id, si sigue siendo el último del perfil público."""
    workout_id = workout_id.strip()
    if not workout_id:
        raise HevyError("Falta el ID del entrenamiento.")
    last = public_profile(username, opener, clock).get("last_workout")
    if not isinstance(last, dict) or not last.get("id"):
        raise HevyError("El perfil público no muestra ningún entrenamiento. Revisá que el perfil sea público.")
    if str(last["id"]).lower() != workout_id.lower():
        raise NotLatest(f"{workout_id} ya no es el último entrenamiento de {username}; sin sesión, Hevy solo "
                        "muestra la biometría del último.")
    return chart_inputs(last)
