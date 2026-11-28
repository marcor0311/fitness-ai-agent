"""Capture, render and optionally publish a standalone heart-rate chart."""

import json
import os
from pathlib import Path
import webbrowser

from .. import cloud, heart_rate, hevy_web, runtime
from ..coach.cardiovascular import snapshot_from_chart
from ..hevy import HevyError
from ..runtime import private_write


def heart_rate_command(workout_id, username, out, open_browser, publish=False):
    """Gráfica de frecuencia cardíaca del último entrenamiento, desde el perfil público de Hevy Web."""
    username = (username or os.environ.get("HEVY_USERNAME", "")).strip()
    if not username:
        raise HevyError("Indicá el usuario con --username o la variable HEVY_USERNAME.")
    data = hevy_web.latest_workout(workout_id, username)
    snapshot_path = runtime.ROOT / "data" / "heart-rate" / f"{data['id'].lower()}.json"
    private_write(snapshot_path, json.dumps(snapshot_from_chart(data), ensure_ascii=False, indent=2) + "\n")
    if not data["biometrics"]["heart_rate_samples"]:
        raise HevyError("El último entrenamiento no tiene frecuencia cardíaca pública.")
    model = heart_rate.chart_model(data["biometrics"], data["start"], data["end"], data["exercises"])
    path = Path(out) if out else runtime.ROOT / "data" / "heart-rate" / f"{data['id']}.html"
    private_write(path, heart_rate.render_page(model, f"Frecuencia cardíaca · {data['title']}"))
    summary = model["summary"]
    print(f"{data['title']}: {len(model['samples'])} lecturas, {summary['average']} bpm de promedio, "
          f"{summary['min']}–{summary['max']} bpm, {summary['calories']} kcal, {len(model['exercises'])} ejercicios.")
    print(f"Gráfica: {path}")
    link = None
    if publish:
        link = cloud.upload_chart(runtime.load_chart_auth(), data["id"], path.read_text(encoding="utf-8"),
                                  os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL))
        private_write(runtime.ROOT / "data" / "heart-rate" / f"{data['id'].lower()}.link", link + "\n")
        print(f"Enlace privado: {link}")
    if open_browser:
        webbrowser.open(link or path.resolve().as_uri())
