"""Deterministic Lift Intelligence analysis of official Hevy workout records."""

from collections import Counter, defaultdict
from datetime import datetime
from math import ceil, exp, isclose, isfinite, log
from statistics import median

from ..hevy import HevyError
from ..review import LB_PER_KG, timestamp, working_sets
from ..workout import fingerprint, key
from . import cardiovascular, workload
from .private import CoachError


VERSION = "8.0"
KG_PER_LB = 1 / LB_PER_KG
REPETITION_TYPES = {"weight_reps", "reps_only", "bodyweight_weighted", "bodyweight_assisted"}


def numeric(value, minimum=0):
    return type(value) in (int, float) and isfinite(value) and value >= minimum


def logged_order(items):
    items = list(items)
    if all(type(item.get("index")) is int for item in items):
        return sorted(items, key=lambda item: item["index"])
    return items


def kg_to_lb(kg):
    return kg / KG_PER_LB


def change(current, previous):
    return (current / previous - 1) * 100 if previous > 0 else None


def performance_text(value):
    if value is None or not isfinite(value):
        return "N/A"
    rounded = int(abs(value) * 10 + 0.5) / 10
    return f"{'+' if value > 0 else '−'}{rounded:.1f}%" if rounded else "0.0%"


def overall_change(ratios):
    eligible = [ratio for ratio in ratios if numeric(ratio) and ratio > 0]
    if len(eligible) < 2 or len(eligible) * 2 < len(ratios):
        return None
    return (exp(sum(log(ratio) for ratio in eligible) / len(eligible)) - 1) * 100


def axis_limit(values):
    return max(20, ceil(max((abs(v) for v in values if v is not None), default=0) / 10) * 10)


def load_model(exercise, template):
    kind = exercise.get("exercise_type") or template.get("type")
    if kind == "bodyweight_assisted" or "assisted" in exercise.get("title", "").lower():
        return "assistance"
    if kind == "bodyweight_weighted":
        return "added"
    if kind == "reps_only":
        return "unloaded"
    if kind in {"weight_reps", "short_distance_weight"}:
        return "external"
    # A custom or unavailable template cannot establish whether the logged load is assistance.
    return "unknown"


def normalize_exercises(workout, templates):
    result, occurrences = [], Counter()
    for index, exercise in enumerate(logged_order(workout.get("exercises") or [])):
        template_id = str(exercise.get("exercise_template_id") or "").lower()
        template = templates.get(template_id, {})
        title = exercise.get("title") or template.get("title") or "Exercise"
        equipment = exercise.get("equipment_id") or exercise.get("equipment") or template.get("equipment")
        variant = exercise.get("variant_id") or exercise.get("variant") or title
        model = load_model(exercise, template)
        identity = (template_id, str(variant).casefold().strip(), str(equipment or "").casefold(), model)
        occurrences[identity] += 1
        sets, positions, logged_indices = [], Counter(), set()
        working = logged_order(working_sets(exercise))
        # Duplicate official set indices identify the same logged set.
        for record in working:
            side = str(record.get("side") or exercise.get("side") or "").strip().lower() or None
            logged_index = record.get("index")
            if type(logged_index) is int:
                index_key = logged_index, side
                if index_key in logged_indices:
                    continue
                logged_indices.add(index_key)
            positions[side] += 1
            reps = record.get("reps")
            reps = reps if type(reps) is int and reps >= 0 else None
            kg = record.get("weight_kg")
            kg = kg if numeric(kg) else None
            duration = record.get("duration_seconds")
            distance = record.get("distance_meters")
            if not (reps is not None or numeric(duration, 0.001) or numeric(distance, 0.001)):
                continue
            volume = kg_to_lb(kg) * reps if kg is not None and reps and model in {"external", "added"} else 0.0
            sets.append(dict(position=positions[side], number=len(sets) + 1, kind=record.get("type"), side=side,
                             kg=kg, reps=reps, volume=volume, duration=duration if numeric(duration) else None,
                             distance=distance if numeric(distance) else None))
        if sets:
            result.append(dict(id=f"exercise-{index + 1}", template_id=template_id, title=title,
                               equipment=equipment, muscle=template.get("primary_muscle_group") or "unclassified",
                               load_model=model, identity=(*identity, occurrences[identity]), sets=sets,
                               pr_complete=len(sets) == len(working)))
    return result


def slot(item):
    return item["kind"], item["position"], item["side"]


def canonical_load(item, model):
    if model in {"external", "assistance"} and item["kg"] is None:
        return None
    if model in {"unloaded", "added"}:
        return item["kg"] if item["kg"] is not None else 0
    return item["kg"]


def pair_sets(exercise, previous):
    old = {slot(item): item for item in previous["sets"]} if previous else {}
    model = exercise["load_model"]
    rows = []
    for current in exercise["sets"]:
        past = old.pop(slot(current), None)
        current_kg = canonical_load(current, model)
        previous_kg = canonical_load(past, model) if past else None
        outcome = "no_match"
        delta = None
        if (current["kind"] and past and current["reps"] is not None and past["reps"] is not None
                and current_kg is not None and previous_kg is not None and model != "unknown"):
            if current_kg == previous_kg:
                outcome = "matched"
                delta = current["reps"] - past["reps"]
            else:
                current_strength = -current_kg if model == "assistance" else current_kg
                previous_strength = -previous_kg if model == "assistance" else previous_kg
                if current_strength > previous_strength:
                    outcome = "progression" if current["reps"] >= past["reps"] else "trade_off"
                else:
                    outcome = "lower" if current["reps"] <= past["reps"] else "trade_off"
        rows.append(dict(current=current, previous=past, outcome=outcome, delta=delta))
    return rows, list(old.values())


def matched_ratio(rows):
    pairs = [row for row in rows if row["outcome"] == "matched"]
    previous = sum(row["previous"]["reps"] for row in pairs)
    current = sum(row["current"]["reps"] for row in pairs)
    return current / previous if len(pairs) >= 2 and previous > 0 and current > 0 else None


def historical_baseline(exercise, exposures):
    # Align all exposures against the same current slots before estimating a recent range.
    comparable = []
    for _, old in exposures:
        rows, _ = pair_sets(exercise, old)
        if matched_ratio(rows) is not None:
            comparable.append(tuple((slot(r["current"]), r["previous"]["reps"])
                                    for r in rows if r["outcome"] == "matched"))
    if not comparable:
        return {"comparable_exposures": 0}
    anchor = tuple(slot_id for slot_id, _ in comparable[0])
    totals = [sum(value for _, value in entry) for entry in comparable[:8]
              if tuple(slot_id for slot_id, _ in entry) == anchor]
    current = sum(item["reps"] for item in exercise["sets"] if slot(item) in anchor)
    recent = {"comparable_exposures": len(comparable), "same_slots_exposures": len(totals),
              "recent_median_reps": median(totals), "current_reps_at_baseline_slots": current}
    if len(totals) >= 3:
        recent.update(observed_reps_range=[min(totals), max(totals)],
                      below_two_recent=current < min(totals[:2]),
                      consecutive_declines=current < totals[0] < totals[1])
    return recent


def verify_records(exercise, exposures, complete):
    model = exercise["load_model"]
    if (not complete or not exposures or not exercise["pr_complete"]
            or model not in {"external", "added", "unloaded"}
            or not all(old["pr_complete"] for _, old in exposures)):
        return []
    old_sets = [item for _, old in exposures for item in old["sets"]]
    if any(not item["kind"] or item["reps"] is None or canonical_load(item, model) is None for item in old_sets):
        return []
    candidates = {}
    for item in exercise["sets"]:
        kg = canonical_load(item, model)
        if kg is None or not item["kind"] or not item["reps"]:
            continue
        same_class = [old for old in old_sets if (old["kind"], old["side"]) == (item["kind"], item["side"])]
        criteria = [
            ("Most reps at this load", item["reps"],
             [old["reps"] for old in same_class if canonical_load(old, model) == kg]),
            ("Highest load for these reps", kg,
             [canonical_load(old, model) for old in same_class if old["reps"] == item["reps"]]),
        ]
        for label, value, previous in criteria:
            record_key = label, item["kind"], item["side"], kg if label.startswith("Most") else item["reps"]
            if previous and value > max(previous) and value > candidates.get(record_key, (0, None))[0]:
                candidates[record_key] = (value, {"label": label, "kg": kg, "reps": item["reps"], "side": item["side"],
                                                  "kind": item["kind"], "load_model": model, "previous": max(previous)})
    return [record for _, record in candidates.values()]


def history_index(workout, history, templates, wanted):
    start = timestamp(workout["start_time"])
    seen, exposures, incomplete = {key(workout)}, defaultdict(list), False
    completed = []
    muscle_history = []
    routine_history = []
    routine_id = workout.get("routine_id")
    for old in history:
        old_id = old.get("id")
        if not isinstance(old_id, str) or not old_id:
            incomplete = True
            continue
        old_id = old_id.lower()
        if old_id in seen:
            continue
        seen.add(old_id)
        try:
            if timestamp(old.get("end_time")) > start or timestamp(old.get("start_time")) >= start:
                continue
        except HevyError:
            incomplete = True
            continue
        completed.append(old)
        muscles = Counter()
        normalized = normalize_exercises(old, templates)
        for exercise in normalized:
            if exercise["identity"] in wanted:
                exposures[exercise["identity"]].append((old, exercise))
            muscles[exercise["muscle"]] += len(exercise["sets"])
        if not old.get("partial_exercise_history"):
            old_start = timestamp(old["start_time"])
            muscle_history.append((old, muscles, max(0.0, (timestamp(old["end_time"]) - old_start).total_seconds()),
                                   sum(item["volume"] for exercise in normalized for item in exercise["sets"])))
            if routine_id and old.get("routine_id") == routine_id:
                old_start = timestamp(old["start_time"])
                duration = (timestamp(old["end_time"]) - old_start).total_seconds()
                if duration > 0:
                    sets = [item for exercise in normalized for item in exercise["sets"]]
                    reps = [item["reps"] for item in sets if item["reps"] is not None]
                    routine_history.append({
                        "start": old_start.isoformat(), "duration": duration,
                        "volume": sum(item["volume"] for item in sets), "reps": sum(reps) if reps else None,
                    })
    for entries in exposures.values():
        entries.sort(key=lambda entry: timestamp(entry[0]["start_time"]), reverse=True)
    return exposures, incomplete, completed, muscle_history, routine_history


def workout_summary(workout, templates):
    """Resumen compacto de un entrenamiento: lo que necesitan el radar muscular y las tendencias.

    Usa las mismas reglas que history_index; devuelve None si el registro no sirve para esos cálculos.
    """
    if workout.get("partial_exercise_history") or not workout.get("id"):
        return None
    try:
        start, end = timestamp(workout.get("start_time")), timestamp(workout.get("end_time"))
    except HevyError:
        return None
    templates = {str(name).lower(): value for name, value in templates.items()}
    sets = [(exercise["muscle"], item) for exercise in normalize_exercises(workout, templates) for item in exercise["sets"]]
    reps = [item["reps"] for _, item in sets if item["reps"] is not None]
    return {"workout_id": key(workout), "routine_id": workout.get("routine_id"), "start_time": start.isoformat(),
            "summary": {"duration": max(0.0, (end - start).total_seconds()),
                        "volume": sum(item["volume"] for _, item in sets),
                        "reps": sum(reps) if reps else None,
                        "muscles": dict(Counter(muscle for muscle, _ in sets))}}


def preceding_work(order, exercises, exercise_id):
    """Working sets and primary muscles logged before this exercise in the given execution order."""
    position = order.get(exercise_id)
    if not position:
        return None
    before = [item for item in exercises if order.get(item["id"], position) < position]
    muscles = Counter()
    for item in before:
        muscles[item["muscle"]] += len(item["sets"])
    return {"working_sets": sum(len(item["sets"]) for item in before), "sets_by_muscle": dict(muscles)}


def exercise_order(current, total, previous, previous_total, previous_source=None):
    return {"current_position": current, "current_total_exercises": total if current else None,
            "previous_position": previous if current else None,
            "previous_total_exercises": previous_total if current and previous else None,
            "position_change": current - previous if current and previous else None,
            "previous_order_source": previous_source if current and previous else None}


def build(workout, history, templates, snapshot=None, *, history_complete=False, timezone="America/Costa_Rica",
          order_snapshot=None):
    templates = {str(name).lower(): value for name, value in templates.items()}
    start, end = timestamp(workout["start_time"]), timestamp(workout["end_time"])
    duration = (end - start).total_seconds()
    if duration <= 0:
        raise CoachError("Lift Intelligence requires a completed workout with a positive duration.")
    exercises = normalize_exercises(workout, templates)
    identities = {exercise["identity"] for exercise in exercises if exercise["template_id"]}
    exposures, incomplete, completed, muscle_history, routine_history = history_index(workout, history, templates, identities)
    routine_id = workout.get("routine_id")
    previous = max((old for old in completed if not routine_id or old.get("routine_id") == routine_id),
                   key=lambda old: (timestamp(old["start_time"]), key(old)), default=None)
    previous_id = key(previous) if previous else None
    current_order = cardiovascular.execution_order(snapshot, workout, exercises)
    previous_order, previous_total, previous_source, previous_exercises = {}, None, None, []
    if previous and not previous.get("partial_exercise_history"):
        previous_exercises = normalize_exercises(previous, templates)
        previous_order = cardiovascular.execution_order(order_snapshot(previous_id) if order_snapshot else None, previous, previous_exercises)
        previous_source = "completed_at"
        if not previous_order:
            # Logged after the session: completion times still give the order the sets were entered in.
            previous_order = cardiovascular.execution_order(order_snapshot(previous_id) if order_snapshot else None,
                                                            previous, previous_exercises, within_session=False)
            previous_source = "completed_at_after_session"
        previous_total = len(previous_exercises) if previous_order else None
    else:
        previous_exercises = []

    for exercise in exercises:
        sessions = exposures.get(exercise["identity"], [])
        baseline = next((old_x for old_w, old_x in sessions if key(old_w) == previous_id), None)
        rows, prior_only = pair_sets(exercise, baseline)
        ratio = matched_ratio(rows)
        exercise.update(rows=rows, previous_only=prior_only, ratio=ratio, percent=change(ratio, 1) if ratio else None,
                        previous_workout=previous_id if baseline else None,
                        order=exercise_order(current_order.get(exercise["id"]), len(exercises),
                                             previous_order.get(baseline["id"]) if baseline else None, previous_total,
                                             previous_source),
                        historical=historical_baseline(exercise, sessions),
                        records=verify_records(exercise, sessions,
                                               history_complete and not incomplete
                                               and exercise["identity"][-1] == 1))
        if exercise["order"]["current_position"]:
            exercise["order"]["current_preceding"] = preceding_work(current_order, exercises, exercise["id"])
            if exercise["order"]["previous_position"]:
                exercise["order"]["previous_preceding"] = preceding_work(previous_order, previous_exercises,
                                                                         baseline["id"])
        exercise.pop("identity")
        exercise.pop("pr_complete")

    cardio, order = cardiovascular.analyze(snapshot, workout, exercises, start, end)
    if order:
        exercises.sort(key=lambda item: order[item["id"]])
    summary = summarize(exercises)
    facts = {
        "session.performance": {name: summary[name] for name in ("percent", "eligible", "sets_matched", "classes")},
        "session.workload": {name: summary[name] for name in ("working_sets", "repetitions", "volume", "muscles")},
        "session.comparable_workload": summary["workload"],
        "session.stimulus_limits": "Workout logs document external exposure. Actual hypertrophy requires longitudinal measurement.",
    }
    if cardio:
        facts["cardio.session"] = {name: value for name, value in cardio.items()
                                  if name not in {"model", "windows", "elapsed_samples"}}
        for window in cardio["windows"]:
            facts[f"cardio.{window['exercise_id']}"] = window
    for exercise in exercises:
        exercise_id = exercise["id"]
        facts[f"{exercise_id}.sets"] = {"exercise": exercise["title"], "change": exercise["percent"],
                                       "load_model": exercise["load_model"], "sets": exercise["rows"]}
        if exercise["order"]["current_position"]:
            facts[f"{exercise_id}.order"] = exercise["order"]
        if exercise["historical"]["comparable_exposures"]:
            facts[f"{exercise_id}.history"] = exercise["historical"]
        if exercise["records"]:
            facts[f"{exercise_id}.records"] = exercise["records"]

    facts.update(trend_facts(routine_history, start, duration, summary))

    payload = {"analysis_version": VERSION, "history_complete": history_complete and not incomplete, "workout": {"id": workout["id"], "title": workout.get("title") or "Workout",
               "start": start.isoformat(), "end": end.isoformat(), "timezone": timezone,
               "fingerprint": fingerprint(workout), "duration": duration},
               "comparison": {"session_ids": [previous_id] if previous_id else [], "same_routine": bool(routine_id)},
               "muscle_radar": workload.radar(summary["muscles"], muscle_history, start, timezone,
                                              history_complete and not incomplete, previous_id,
                                              duration, summary["volume"]),
               "routine_history": routine_history,
               "summary": summary, "exercises": exercises, "cardiovascular": cardio, "facts": facts}
    validate(payload)
    return payload


TREND_RANGES = (("last3Months", 91), ("last6Months", 182), ("year", 365), ("allTime", None))


def trend_facts(routine_history, start, duration, summary):
    """One fact per metric and time range so each chart view's commentary cites only its own series."""
    sessions = sorted(routine_history, key=lambda row: row["start"])
    current = {"start": start.isoformat(), "duration": duration, "volume": summary["volume"],
               "reps": summary["repetitions"] if summary["rep_range"] else None}
    facts = {}
    for name, field, unit, scale in (("volume", "volume", "lb_reps", 1), ("reps", "reps", "reps", 1),
                                     ("duration", "duration", "minutes", 1 / 60)):
        if current[field] is None:
            continue
        for range_name, days in TREND_RANGES:
            rows = [row for row in sessions + [current] if row[field] is not None and (
                days is None or (start - datetime.fromisoformat(row["start"])).days < days)]
            series = [{"date": row["start"][:10], "value": round(row[field] * scale, 1)} for row in rows]
            values = [point["value"] for point in series]
            latest, prior = values[-1], values[:-1]
            fact = {"metric": name, "unit": unit, "range": range_name, "sessions": len(series),
                    "series": series, "current": latest}
            if prior:
                fact.update({
                    "previous": prior[-1],
                    "change_vs_previous_pct": round(100 * (latest - prior[-1]) / prior[-1], 1) if prior[-1] else None,
                    "prior_average": round(sum(prior) / len(prior), 1),
                    "prior_min": min(prior), "prior_max": max(prior),
                    "rank_high_to_low": sorted(values, reverse=True).index(latest) + 1,
                })
            facts[f"trend.{name}.{range_name}"] = fact
    return facts

def summarize(exercises):
    rows = [row for item in exercises for row in item["rows"]]
    current_sets = [row["current"] for row in rows]
    matched = [row for row in rows if row["outcome"] == "matched"]
    reps = [item["reps"] for item in current_sets if item["reps"] is not None]
    previous_reps = sum(row["previous"]["reps"] for row in matched)
    current_reps = sum(row["current"]["reps"] for row in matched)
    previous_volume = sum(row["previous"]["volume"] for row in matched)
    current_volume = sum(row["current"]["volume"] for row in matched)
    unmatched = sum(row["current"]["volume"] for row in rows if row["outcome"] != "matched")
    total = current_volume + unmatched
    ratios = [item["ratio"] for item in exercises]
    counts = Counter("unavailable" if ratio is None else "improved" if ratio > 1 else
                     "regressed" if ratio < 1 else "maintained" for ratio in ratios)
    return {"working_sets": len(rows), "repetitions": sum(reps), "exercise_count": len(exercises),
            "rep_range": [min(reps), max(reps)] if reps else None, "volume": total,
            "percent": overall_change(ratios), "eligible": len(ratios) - counts["unavailable"],
            "sets_matched": len(matched), "classes": dict(counts),
            "muscles": dict(sorted(Counter(x["muscle"] for x in exercises for _ in x["sets"]).items(),
                                   key=lambda pair: (-pair[1], pair[0]))),
            "workload": {"previous": previous_volume, "matched": current_volume, "unmatched": unmatched,
                         "total": total, "unmatched_share": unmatched / total * 100 if total else None,
                         "previous_reps": previous_reps, "current_reps": current_reps,
                         "reps_change": change(current_reps, previous_reps),
                         "volume_change": change(current_volume, previous_volume)}}


def validate(payload):
    exercises, totals = payload["exercises"], payload["summary"]
    workout = payload["workout"]
    if payload["analysis_version"] != VERSION or totals != summarize(exercises):
        raise CoachError("workout metrics did not reconcile.")
    if not workout["duration"] > 0 or workout["duration"] != (
            timestamp(workout["end"]) - timestamp(workout["start"])).total_seconds():
        raise CoachError("workout duration did not reconcile.")
    if len({x["id"] for x in exercises}) != len(exercises) or sum(totals["muscles"].values()) != totals["working_sets"]:
        raise CoachError("exercise identities or set totals did not reconcile.")
    for exercise in exercises:
        rows = exercise["rows"]
        ratio = matched_ratio(rows)
        matched = [row for row in rows if row["outcome"] == "matched"]
        model = exercise["load_model"]
        previous_slots = [slot(row["previous"]) for row in rows if row["previous"]] + [
            slot(item) for item in exercise["previous_only"]]
        if (exercise["sets"] != [row["current"] for row in rows] or exercise["ratio"] != ratio
                or exercise["percent"] != (change(ratio, 1) if ratio else None)
                or len({slot(row["current"]) for row in rows}) != len(rows)
                or len(set(previous_slots)) != len(previous_slots)
                or any(slot(row["current"]) != slot(row["previous"])
                       or canonical_load(row["current"], model) != canonical_load(row["previous"], model)
                       or row["delta"] != row["current"]["reps"] - row["previous"]["reps"] for row in matched)):
            raise CoachError("set comparisons did not reconcile.")
    try:
        cardiovascular.validate(payload["cardiovascular"], workout["duration"])
    except ValueError as error:
        raise CoachError(str(error)) from error
    if not isclose(totals["volume"], sum(item["volume"] for x in exercises for item in x["sets"])):
        raise CoachError("volume did not reconcile.")
