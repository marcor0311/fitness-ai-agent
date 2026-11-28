"""Offline Lift Intelligence previews from local Hevy captures or labeled synthetic data."""

import json
from pathlib import Path

from .. import hevy_web
from . import cardiovascular, metrics, schema
from .private import CoachError


B_LOWER_CAPTURE = Path("coach/llm-input-b-lower.json")
B_LOWER_ANALYSIS = Path("coach/previews/b-lower-analysis.json")


def capture_snapshot(workout, supplemental):
    return cardiovascular.snapshot_from_chart(hevy_web.chart_inputs({
        "id": supplemental["workout_id"], "title": workout["title"],
        "start_time": workout["start_time"], "end_time": workout["end_time"],
        "exercises": supplemental["orden_real_y_fin_de_series"], "biometrics": supplemental["biometria"],
    }))


def _load_b_lower_capture(data):
    path = data / B_LOWER_CAPTURE
    if not path.is_file():
        # Accept an existing all-local capture with a dated filename.
        candidates = list(path.parent.glob("llm-input-b-lower-*.json"))
        if len(candidates) == 1:
            path = candidates[0]
    return json.loads(path.read_text(encoding="utf-8"))


def chart_snapshot(data, fixture):
    if fixture == "b-lower":
        capture = _load_b_lower_capture(data)
        return capture_snapshot(capture["api_developer"]["entrenamiento"], capture["api_interna"])


def saved_b_lower(data):
    try:
        capture = _load_b_lower_capture(data)
        catalog = json.loads((data / "exercise-catalog.json").read_text(encoding="utf-8"))
        official, supplemental = capture["api_developer"], capture["api_interna"]
        workout = official["entrenamiento"]
        local_analysis = official["analisis_calculado"]["exercises"]
        start, end = workout["start_time"], workout["end_time"]
        enrichment = capture_snapshot(workout, supplemental)
        history = {}
        for filename, rows in (
            ("snapshot.json", lambda saved: (item["workout"] for item in saved["sessions"])),
            ("cloud-workouts.json", lambda saved: saved["workouts"].values()),
        ):
            file = data / filename
            if file.is_file():
                for old in rows(json.loads(file.read_text(encoding="utf-8"))):
                    history.setdefault(old["id"].lower(), old)
        complete_ids = set(history)
        # The saved official analysis captured the previous eligible sets for each exercise.
        # Reconstruct those sparse exposures with a completion bound at the current start.
        # They are useful for reconciliation, but explicitly ineligible for lifetime PRs.
        for item in local_analysis:
            previous = item.get("previous")
            if previous:
                old_id, old_start = previous["workout_id"].lower(), previous["start_time"]
                if old_id in complete_ids:
                    continue
                old = history.setdefault(old_id, {"id": old_id, "start_time": old_start, "end_time": start,
                                                   "exercises": [], "partial_exercise_history": True,
                                                   "routine_id": workout.get("routine_id")
                                                   if previous.get("title") == workout.get("title")
                                                   and "otra rutina" not in previous.get("conditions", []) else None})
                exercise = {"exercise_template_id": item["exercise_template_id"], "title": item["title"],
                            "sets": previous["sets"]}
                old["exercises"].append(exercise)
        templates = {template["id"]: template for template in catalog["templates"]}
        def order_snapshot(workout_id):
            file = data / "heart-rate" / f"{workout_id.lower()}.json"
            return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None
        return metrics.build(workout, history.values(), templates, snapshot=enrichment, order_snapshot=order_snapshot,
                             timezone=capture.get("zona_horaria") or "America/Costa_Rica")
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise CoachError(f"Could not load the local B - Lower Hevy capture ({type(error).__name__}).") from None


def synthetic():
    workout = {"id": "synthetic", "title": "Synthetic Lower Session",
               "start_time": "2026-11-24T15:00:00Z", "end_time": "2026-11-24T15:45:12Z", "exercises": [
                   {"exercise_template_id": "a", "title": "Front Squat (Barbell)", "sets": [
                       {"type": "warmup", "weight_kg": 20, "reps": 10},
                       {"type": "normal", "weight_kg": 45, "reps": 13},
                       {"type": "normal", "weight_kg": 45, "reps": 12},
                       {"type": "normal", "weight_kg": 40, "reps": 16}]},
                   {"exercise_template_id": "b", "title": "Lying Leg Curl (Machine)", "sets": [
                       {"type": "normal", "weight_kg": 32, "reps": 9},
                       {"type": "normal", "weight_kg": 30, "reps": 11}]},
                   {"exercise_template_id": "c", "title": "Calf Raise (Machine)", "sets": [
                       {"type": "normal", "weight_kg": 52, "reps": 18}]},
               ]}
    past = {"id": "synthetic-previous", "start_time": "2026-11-17T15:00:00Z", "end_time": "2026-11-17T15:45:00Z",
            "exercises": [dict(exercise, sets=[
                dict(item, reps=item["reps"] + (-2 if exercise["exercise_template_id"] == "a" else 1))
                for item in exercise["sets"][:3 if exercise["exercise_template_id"] == "a" else 2]
            ]) for exercise in workout["exercises"][:2]]}
    templates = {name: {"type": "weight_reps", "primary_muscle_group": muscle, "equipment": equipment}
                 for name, muscle, equipment in (("a", "quadriceps", "barbell"), ("b", "hamstrings", "machine"),
                                                 ("c", "calves", "machine"))}
    return workout, [past], templates


def load(data, fixture, analysis_file=None):
    context = saved_b_lower(data) if fixture == "b-lower" else metrics.build(*synthetic())
    if analysis_file is None and fixture == "b-lower":
        for saved in (B_LOWER_ANALYSIS, Path("coach/previews/b-lower-v8-analysis.json")):
            if (data / saved).is_file():
                analysis_file = data / saved
                break
    try:
        report = json.loads(analysis_file.read_text(encoding="utf-8")) if analysis_file else None
    except (OSError, ValueError):
        raise CoachError("Could not load saved analyst JSON.") from None
    if report is not None:
        errors = schema.validate(report, context)
        if errors:
            raise CoachError("Saved commentary did not validate. " + " ".join(errors))
    return context, report
