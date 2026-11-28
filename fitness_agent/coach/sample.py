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
    if fixture == "synthetic-upper":
        return cardiovascular.snapshot_from_chart(synthetic_upper()[3])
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


SHOWCASE_ANALYSIS = Path(__file__).with_name("showcase-analysis.json")


# Hevy's stock exercise thumbnails for the showroom session.
_THUMB = "https://pump-app.s3.eu-west-2.amazonaws.com/exercise-thumbnails/"
SHOWCASE_THUMBNAILS = {
    "Triceps Extension (Cable)": _THUMB + "01491201-Cable-Alternate-Triceps-Extension_Upper-Arms_thumbnail_@3x.jpg",
    "Single Arm Lateral Raise (Cable)": _THUMB + "01921201-Cable-One-Arm-Lateral-Raise_Shoulders-3_thumbnail_@3x.jpg",
    "Chest Fly (Machine)": _THUMB + "05961201-Lever-Seated-Fly_Chest_thumbnail@3x.jpg",
    "Rear Delt Reverse Fly (Machine)": _THUMB + "06021201-Lever-Seated-Reverse-Fly_Shoulders_thumbnail@3x.jpg",
    "Preacher Curl (Machine)": _THUMB + "05921201-Lever-Preacher-Curl_Upper-Arms_thumbnail@3x.jpg",
    "T Bar Row": _THUMB + "06061201-Lever-T-bar-Row-(plate-loaded)_Back_thumbnail@3x.jpg",
    "Seated Cable Row - V Grip (Cable)": _THUMB + "26611201-Cable-Seated-Row-with-V-bar_Back_thumbnail_@3x.jpg",
    "Lat Pulldown (Cable)": _THUMB + "01501201-Cable-Bar-Lateral-Pulldown_Back_thumbnail@3x.jpg",
}


def _showcase_plan():
    """A fictional athlete's five-day split. Nothing here comes from a real Hevy account."""
    def lift(key, title, muscle, equipment, *sets):
        return key, title, muscle, equipment, sets
    return {
        "Push Day": [
            lift("p1", "Bench Press (Barbell)", "chest", "barbell", (85, 8), (85, 7), (80, 8)),
            lift("p2", "Incline Bench Press (Dumbbell)", "chest", "dumbbell", (30, 10), (30, 9)),
            lift("p3", "Overhead Press (Barbell)", "shoulders", "barbell", (50, 8), (47.5, 8)),
            lift("p4", "Lateral Raise (Dumbbell)", "shoulders", "dumbbell", (12, 15), (12, 13)),
            lift("p5", "Triceps Pushdown (Cable)", "triceps", "cable", (35, 12), (35, 11)),
        ],
        "Pull Day": [
            lift("q1", "Deadlift (Barbell)", "lower_back", "barbell", (160, 5), (150, 6)),
            lift("q2", "Pull Up (Weighted)", "lats", "other", (15, 8), (10, 9)),
            lift("q3", "Bent Over Row (Barbell)", "upper_back", "barbell", (85, 9), (85, 8)),
            lift("q4", "Face Pull (Cable)", "shoulders", "cable", (27.5, 15), (27.5, 14)),
            lift("q5", "Hammer Curl (Dumbbell)", "biceps", "dumbbell", (18, 11), (18, 10)),
        ],
        "Leg Day": [
            lift("l1", "Squat (Barbell)", "quadriceps", "barbell", (130, 6), (130, 6), (120, 8)),
            lift("l2", "Romanian Deadlift (Barbell)", "hamstrings", "barbell", (110, 9), (110, 8)),
            lift("l3", "Leg Press (Machine)", "quadriceps", "machine", (220, 12), (220, 10)),
            lift("l4", "Hip Thrust (Barbell)", "glutes", "barbell", (140, 10), (140, 9)),
            lift("l5", "Standing Calf Raise (Machine)", "calves", "machine", (90, 14), (90, 12)),
            lift("l6", "Cable Crunch", "abdominals", "cable", (45, 15), (45, 13)),
        ],
        "Upper Body": [
            lift("a", "Triceps Extension (Cable)", "triceps", "cable", (20, 14), (20, 12)),
            lift("b", "Single Arm Lateral Raise (Cable)", "shoulders", "cable", (12.5, 13), (10, 15)),
            lift("c", "Chest Fly (Machine)", "chest", "machine", (27.5, 11), (22.5, 12)),
            lift("d", "Rear Delt Reverse Fly (Machine)", "shoulders", "machine", (20, 14), (17.5, 15)),
            lift("e", "Preacher Curl (Machine)", "biceps", "machine", (25, 10), (22.5, 10)),
            lift("f", "T Bar Row", "upper_back", "machine", (42.5, 11), (42.5, 9)),
            lift("g", "Seated Cable Row - V Grip (Cable)", "lats", "cable", (55, 10), (50, 11)),
            lift("h", "Lat Pulldown (Cable)", "lats", "cable", (40, 12), (35, 12)),
        ],
        "Lower Body": [
            lift("m1", "Hack Squat (Machine)", "quadriceps", "machine", (100, 9), (100, 8)),
            lift("m2", "Lying Leg Curl (Machine)", "hamstrings", "machine", (40, 11), (40, 10)),
            lift("m3", "Leg Extension (Machine)", "quadriceps", "machine", (70, 12), (65, 12)),
            lift("m4", "Hip Adduction (Machine)", "adductors", "machine", (80, 13), (80, 12)),
            lift("m5", "Hanging Leg Raise", "abdominals", "other", (0, 14), (0, 12)),
        ],
    }


def synthetic_upper(years=5):
    """Showroom Upper Body session from a fictional lifter with five years of logged training.

    Returns the workout, its history across every routine, templates and a Hevy-style chart
    snapshot with set completion times and simulated Apple Health heart rate and calories.
    """
    import math
    import random
    from datetime import datetime, timedelta, timezone

    rng = random.Random(20261126)
    plan = _showcase_plan()
    templates = {key: {"type": "weight_reps", "primary_muscle_group": muscle, "equipment": equipment}
                 for lifts in plan.values() for key, _, muscle, equipment, _ in lifts}
    stamp = "%Y-%m-%dT%H:%M:%SZ"

    def session(title, ident, begin, level, minutes=None, reps_for=None):
        def load(weight):
            return round(weight * level / 2.5) * 2.5 if weight else 0
        exercises = [{"exercise_template_id": key, "title": name, "sets": [
            {"type": "normal", "weight_kg": load(weight),
             "reps": reps_for(key, reps) if reps_for else max(4, reps + rng.choice((-1, 0, 0, 1)))}
            for weight, reps in sets]} for key, name, _, _, sets in plan[title]]
        minutes = minutes or rng.randint(50, 75)
        return {"id": ident, "title": title, "routine_id": "routine-" + title.lower().replace(" ", "-"),
                "start_time": begin.strftime(stamp), "end_time": (begin + timedelta(minutes=minutes)).strftime(stamp),
                "exercises": exercises}

    today = datetime(2026, 11, 26, 15, tzinfo=timezone.utc)
    workout = session("Upper Body", "synthetic-upper", today, 1.0, 62 + 40 / 60, lambda _, reps: reps)
    week_days = ((0, "Push Day"), (1, "Pull Day"), (2, "Leg Day"), (3, "Upper Body"), (5, "Lower Body"))
    history = []
    first = today - timedelta(weeks=52 * years)
    first -= timedelta(days=first.weekday())
    for week in range(52 * years):
        if rng.random() < 0.06:  # vacations, illness and busy weeks
            continue
        level = 0.62 + 0.36 * (week / (52 * years)) ** 0.7
        for offset, title in week_days:
            begin = first + timedelta(weeks=week, days=offset, minutes=rng.randint(-40, 40))
            if begin >= today - timedelta(days=7) or rng.random() < 0.1:
                continue
            history.append(session(title, f"synthetic-{week}-{offset}", begin, level))
    # Last week, logged in full: the previous Upper Body has the same loads and fewer reps on most lifts.
    deltas = {"a": -1, "b": 0, "c": -2, "d": -1, "e": -1, "f": -2, "g": 1, "h": -1}
    history.append(session("Upper Body", "synthetic-upper-previous", today - timedelta(days=7), 1.0, 60,
                           lambda key, reps: reps + deltas[key]))
    for days, title in ((5, "Lower Body"), (3, "Push Day"), (2, "Pull Day"), (1, "Leg Day")):
        history.append(session(title, f"synthetic-recent-{days}", today - timedelta(days=days), 0.99))

    # Apple Health: set completion times and a heart-rate trace with irregular sampling, per-set effort,
    # lagged rise, two-speed recovery, slow cardiac drift and sensor noise; calories follow from the trace.
    def apple_health(workout, rng, order=None):
        begin = datetime.strptime(workout["start_time"], stamp).replace(tzinfo=timezone.utc)
        clock, chart_exercises, efforts = begin + timedelta(seconds=rng.randint(150, 260)), [], []
        for exercise in sorted(workout["exercises"], key=lambda item: (order or {}).get(item["exercise_template_id"], 0)):
            ends = []
            for item in exercise["sets"]:
                work = timedelta(seconds=item["reps"] * rng.uniform(2.6, 3.8) + rng.uniform(4, 12))
                effort = min(1.0, 0.45 + item["weight_kg"] / 110 + rng.uniform(-0.12, 0.18))
                efforts.append((clock, clock + work, effort))
                clock += work
                ends.append(clock)
                clock += timedelta(seconds=rng.choice((rng.randint(80, 140), rng.randint(120, 200), rng.randint(170, 260))))
            clock += timedelta(seconds=rng.randint(40, 150))  # walking to the next station
            thumbnail = SHOWCASE_THUMBNAILS.get(exercise["title"])
            chart_exercises.append({"template_id": exercise["exercise_template_id"], "title": exercise["title"],
                                    "thumbnail_url": thumbnail, "set_ends": ends})
        end = (clock + timedelta(seconds=rng.randint(60, 150))).replace(microsecond=0)  # cool-down, watch stopped
        workout["end_time"] = end.strftime(stamp)
        samples, moment, rate, fast, noise = [], begin, 84.0, 0.0, 0.0
        total = (end - begin).total_seconds()
        while moment <= end:
            elapsed = (moment - begin).total_seconds()
            rest_floor = 92 + 14 * min(1.0, elapsed / 900) + 9 * elapsed / total  # warm-up, then cardiac drift
            effort = next((e for e in efforts if e[0] <= moment <= e[1]), None)
            if effort:
                progress = (moment - effort[0]).total_seconds() / max(1.0, (effort[1] - effort[0]).total_seconds())
                target = rest_floor + 22 + 42 * effort[2] * (0.6 + 0.4 * progress)
                fast += (target - rest_floor - fast) * 0.32
            else:
                fast *= 0.78 if fast > 25 else 0.9  # quick drop first, slower tail
            rate += (rest_floor + fast - rate) * 0.45
            noise = 0.7 * noise + rng.gauss(0, 1.6)
            samples.append({"bpm": max(60, min(190, round(rate + noise))), "timestamp_ms": int(moment.timestamp() * 1000)})
            step = rng.choice((5, 6, 7, 8, 9, 10, 11, 12, 14))
            if rng.random() < 0.025:
                step += rng.randint(15, 35)  # brief sensor dropout
            moment += timedelta(seconds=step)
        average = round(sum(item["bpm"] for item in samples) / len(samples))
        chart = {"id": workout["id"], "short_id": None, "title": workout["title"], "start": begin, "end": end,
                 "exercises": chart_exercises, "biometrics": {
                     "total_calories": round(total / 60 * (average - 55) * 0.07), "heart_rate_samples": samples,
                     "average_heart_rate": average}}
        return chart

    chart = apple_health(workout, rng)
    # Last week's session ran two pairs of lifts in a different order, so the report can show position changes.
    previous = next(old for old in history if old["id"] == "synthetic-upper-previous")
    previous_chart = apple_health(previous, random.Random(20261119), dict(zip("badcefgh", range(1, 9))))
    return workout, history, templates, chart, previous_chart


def _showcase_context():
    workout, history, templates, chart, previous_chart = synthetic_upper()
    previous = cardiovascular.snapshot_from_chart(previous_chart)
    return metrics.build(workout, history, templates, snapshot=cardiovascular.snapshot_from_chart(chart),
                         history_complete=True,
                         order_snapshot=lambda workout_id: previous if workout_id == previous["id"] else None)


def load(data, fixture, analysis_file=None):
    context = (saved_b_lower(data) if fixture == "b-lower"
               else (_showcase_context() if fixture == "synthetic-upper"
                     else metrics.build(*synthetic())))
    if analysis_file is None and fixture == "synthetic-upper":
        analysis_file = SHOWCASE_ANALYSIS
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
