"""Gráfica de frecuencia cardíaca de un entrenamiento con el mismo diseño que la pantalla de Hevy móvil.

chart_model arma los datos; render_fragment (para un notebook u otra página) y render_page (página suelta)
producen el HTML de heart_rate.html.

La curva une todas las muestras, como en el móvil. El reporte anterior la cortaba si dos muestras distaban
más de 60 s y dejaba un hueco aunque el reloj siguiera midiendo (en B - Lower, una sola separación de 67 s).
"""

from datetime import datetime
from html import escape
import json
from pathlib import Path
from statistics import mean
from uuid import uuid4


TEMPLATE = Path(__file__).with_name("heart_rate.html")


def sample_offset(sample, start):
    if "timestamp_ms" in sample:
        return sample["timestamp_ms"] / 1000 - start.timestamp()
    recorded_at = datetime.fromisoformat(sample["timestamp"].replace("Z", "+00:00"))
    if recorded_at.utcoffset() is None:
        raise ValueError("La muestra de frecuencia cardíaca debe incluir su zona horaria.")
    return recorded_at.timestamp() - start.timestamp()


def chart_model(biometrics, start, end, exercises):
    """Datos de la gráfica, en segundos desde el inicio del entrenamiento.

    biometrics: muestras, promedio y calorías de Hevy o de la exportación de Apple Health.
    start, end: datetime con zona horaria del inicio y fin del entrenamiento.
    exercises: en el orden del entrenamiento, [{"title", "thumbnail_url", "set_ends": [datetime, ...]}].
    Cada ejercicio abarca desde el último fin de serie del anterior (o el inicio) hasta su último fin de serie;
    con eso se dibujan las barras e íconos bajo la curva y se nombra el ejercicio del instante elegido.
    """
    duration = (end - start).total_seconds()
    if duration <= 0:
        raise ValueError("El entrenamiento termina antes de empezar.")
    samples = sorted((sample_offset(sample, start), sample["bpm"])
                     for sample in biometrics.get("heart_rate_samples") or [])
    if not samples:
        raise ValueError("El entrenamiento no tiene muestras de frecuencia cardíaca.")
    if samples[0][0] < 0 or samples[-1][0] > duration:
        raise ValueError("Hay muestras de frecuencia cardíaca fuera del entrenamiento.")

    spans, previous = [], 0.0
    for exercise in exercises:
        ends = [(moment - start).total_seconds() for moment in exercise["set_ends"]]
        if not ends:
            raise ValueError(f"{exercise['title']} no tiene fines de serie.")
        if min(ends) < 0 or max(ends) > duration:
            raise ValueError(f"{exercise['title']} tiene fines de serie fuera del entrenamiento.")
        finish = max(ends)
        spans.append({"title": exercise["title"], "thumbnail": exercise.get("thumbnail_url"),
                      "start": min(previous, finish), "end": finish})
        previous = finish

    rates = [bpm for _, bpm in samples]
    return {
        "duration": duration,
        "samples": [[round(second, 3), bpm] for second, bpm in samples],
        "exercises": spans,
        "summary": {
            "average": biometrics.get("average_heart_rate") or round(mean(rates)),
            "calories": biometrics.get("total_calories"),
            "min": min(rates),
            "max": max(rates),
        },
    }


def render_fragment(model, element_id=None):
    """HTML autocontenido (estilos y script con alcance propio) para insertar en otra página o un notebook."""
    element_id = element_id or "heart-rate-" + uuid4().hex
    data = json.dumps(model, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__ID__", element_id).replace("__DATA__", data)


def render_page(model, title):
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>html, body {{margin:0; background:#000}} body > section {{max-width:960px; margin:0 auto}}</style>
</head>
<body>
{render_fragment(model)}
</body>
</html>
"""
