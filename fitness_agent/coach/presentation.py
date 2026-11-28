"""Render the same report locally that the Worker serves to an email recipient."""

import json
import subprocess

from . import web_report
from .private import CoachError


def report_payload(data, context, analyst, original_chart=None):
    workout_id = context["workout"]["id"]
    chart = (web_report.saved_chart(data / "heart-rate", workout_id) or original_chart
             if context["cardiovascular"] else None)
    return web_report.adapt(context, analyst, chart=chart), chart


def render_preview(root, data, context, analyst, original_chart=None):
    report, chart = report_payload(data, context, analyst, original_chart)
    try:
        rendered = subprocess.run(
            ["node", str(root / "frontend" / "build-local.mjs")],
            input=json.dumps({"report": report, "chart": chart}, allow_nan=False),
            capture_output=True, text=True, check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise CoachError("No se pudo compilar la vista V8. Revisá Node y npm ci --prefix frontend.") from error
    return rendered.stdout
