"""Adapt validated coach analytics to the Lift Intelligence React presentation contract."""

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .. import heart_rate, hevy_web
from ..hevy import HevyError
from . import evidence, metrics, schema


def load_label(item, model, *, precise=False):
    kg = item["kg"]
    if kg is None:
        return "Bodyweight" if model in {"unloaded", "added"} else "Load unavailable"
    suffix = {"assistance": " assist", "added": " added"}.get(model, "")
    pounds = metrics.kg_to_lb(kg)
    value = f"{pounds:,.2f}".rstrip("0").rstrip(".") if precise else f"{pounds:,.0f}"
    return f"{value} lb{suffix}"


def original_chart(snapshot, workout):
    """Pass stored Hevy chart inputs through the original standalone chart pipeline."""
    if not isinstance(snapshot, dict) or str(snapshot.get("id", "")).casefold() != workout["id"].casefold():
        return None
    try:
        start, end = (hevy_web.moment(snapshot[name]) for name in ("start", "end"))
        if (start, end) != tuple(hevy_web.moment(workout[name]) for name in ("start", "end")):
            return None
        exercises = sorted(({"title": item["title"], "thumbnail_url": item.get("thumbnail_url"),
                             "set_ends": [hevy_web.moment(t) for t in item["completed_at"]]}
                            for item in snapshot["exercises"] if item["completed_at"]),
                           key=lambda item: max(item["set_ends"]))
        model = heart_rate.chart_model(snapshot["biometrics"], start, end, exercises)
        return heart_rate.render_page(model, f"Frecuencia cardíaca · {workout['title']}")
    except (HevyError, KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def saved_chart(folder: Path, workout_id: str):
    for name in dict.fromkeys((workout_id, workout_id.lower(), workout_id.upper())):
        path = folder / f"{name}.html"
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
    return None


def chart_thumbnails(chart):
    match = re.search(r"^\s*const model = (.+);$", chart or "", re.MULTILINE)
    if not match:
        return {}
    try:
        exercises = json.loads(match[1])["exercises"]
        return {
            item["title"]: item["thumbnail"]
            for item in exercises
            if isinstance(item.get("thumbnail"), str)
            and item["thumbnail"].startswith("https://pump-app.s3.eu-west-2.amazonaws.com/")
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        return {}


def exercise_dto(exercise, commentary):
    title = exercise["title"]
    name, sep, variant = title.rpartition(" (")
    if not sep or not variant.endswith(")"):
        name, equipment = title, exercise["equipment"]
        variant = equipment.replace("_", " ").title() if isinstance(equipment, str) and equipment else "Logged exercise"
    else:
        variant = variant[:-1]
    model = exercise["load_model"]
    sets = []
    for row in exercise["rows"]:
        current, previous = row["current"], row["previous"]
        matched = row["outcome"] == "matched"
        changed = bool(previous and (row["outcome"] in {"progression", "lower", "trade_off"}))
        item = {"ordinal": current["number"], "loadLabel": load_label(current, model, precise=changed),
                "currentReps": current["reps"], "previousReps": previous["reps"] if matched or changed else None,
                "comparison": "matched" if matched else "incompatible" if changed else "unmatched"}
        if changed:
            item["previousLoadLabel"] = load_label(previous, model, precise=True)
        sets.append(item)
    reps = [item["reps"] for item in exercise["sets"] if item["reps"] is not None]
    return {"id": exercise["id"], "name": name, "variant": variant, "muscle": exercise["muscle"],
            **({"currentPosition": exercise["order"]["current_position"],
                "totalExercises": exercise["order"]["current_total_exercises"],
                "previousPosition": exercise["order"]["previous_position"]}
               if exercise["order"]["current_position"] else {}),
            "sets": sets, "workingSets": len(sets), "reps": sum(reps) if reps else None,
            "volumeLbReps": sum(item["volume"] for item in exercise["sets"]), "changePct": exercise["percent"],
            **({"analysis": commentary[exercise["id"]]} if exercise["id"] in commentary else {}),
            **({"records": [f'{r["label"]} · {load_label(r, model)} × {r["reps"]}'
                            + (f' · {r["side"].title()}' if r["side"] else "")
                            + (f' · {r["kind"].title()} set' if r["kind"] != "normal" else "")
                            for r in exercise["records"]]} if exercise["records"] else {})}


def workout_highlight(exercises, preferred_id):
    preferred = next((item for item in exercises if item["id"] == preferred_id), None)
    comparable = [item for item in exercises if item["percent"] is not None]
    best = preferred or max(comparable, key=lambda item: item["percent"], default=None)
    if best is None:
        best = max(exercises, key=lambda item: len(item["sets"]), default=None)
    if best is None:
        return {}
    result = {"highlightId": best["id"]}
    if best["records"]:
        record = best["records"][0]
        result["highlightText"] = f'Verified record · {record["label"]} at {load_label(record, best["load_model"])} × {record["reps"]} reps.'
    elif best["percent"] is not None:
        matched = [row for row in best["rows"] if row["outcome"] == "matched"]
        before = sum(row["previous"]["reps"] for row in matched)
        today = sum(row["current"]["reps"] for row in matched)
        result["highlightText"] = f"{today} reps vs {before} last session across {len(matched)} matched sets at the same loads."
    else:
        count = len(best["sets"])
        result["highlightText"] = f'{count} working {"set" if count == 1 else "sets"} logged in this workout.'
    return result


TREND_RANGES = (("last3Months", 91), ("last6Months", 182), ("year", 365), ("allTime", None))


def trend_insights(trends):
    """Deterministic per-metric, per-range commentary used when no validated AI text exists."""
    def fmt(value, unit):
        return f"{value:,.0f} {unit}"

    def day(iso):
        date = datetime.fromisoformat(iso)
        return f"{date:%b} {date.day}, {date.year}"

    def text(rows, label, unit, value, verb):
        points = [(row["date"], value(row)) for row in rows if value(row) is not None]
        if not points:
            return None
        _, current = points[-1]
        if len(points) == 1:
            return f"{label} {verb} {fmt(current, unit)}. This range holds no earlier session of this routine."
        previous_date, previous = points[-2]
        line = f"{label} {verb} {fmt(current, unit)}"
        if previous:
            change = 100 * (current - previous) / previous
            direction = "higher than" if change > 0 else "lower than" if change < 0 else "the same as"
            line += f", {abs(change):.1f}% {direction} the previous session on {day(previous_date)} ({fmt(previous, unit)})." \
                if change else f", the same as the previous session on {day(previous_date)}."
        if len(points) >= 3:
            values = [v for _, v in points]
            rank = sorted(values, reverse=True).index(current) + 1
            line += f" Across {len(points)} sessions in this range the prior average is " \
                    f"{fmt(sum(values[:-1]) / (len(values) - 1), unit)}; this workout ranks #{rank}."
        return line

    if not trends:
        return {}
    latest = datetime.fromisoformat(trends[-1]["date"])
    windows = {name: [row for row in trends if days is None
                      or (latest - datetime.fromisoformat(row["date"])).days < days]
               for name, days in TREND_RANGES}
    metrics_ = (("volume", "Volume", "lbs", lambda row: row["volumeLbReps"], "was"),
                ("reps", "Reps", "reps", lambda row: row["reps"], "were"),
                ("duration", "Duration", "min", lambda row: row["durationSeconds"] / 60, "was"))
    return {key: {name: text(rows, label, unit, value, verb) for name, rows in windows.items()}
            for key, label, unit, value, verb in metrics_}


def adapt(context, analyst=None, *, chart=None):
    metrics.validate(context)
    if analyst is not None and schema.validate(analyst, context):
        analyst = None
    analyst = schema.normalize(analyst) if analyst else {}
    workout, totals = context["workout"], context["summary"]
    classes, workload = totals["classes"], totals["workload"]
    try:
        zone = ZoneInfo(workout["timezone"])
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("America/Costa_Rica")
    start = datetime.fromisoformat(workout["start"]).astimezone(zone)
    trends = sorted([
        {"date": datetime.fromisoformat(session["start"]).astimezone(zone).date().isoformat(),
         "durationSeconds": session["duration"], "volumeLbReps": session["volume"], "reps": session["reps"]}
        for session in context.get("routine_history", [])
    ], key=lambda session: session["date"])
    trends.append({"date": start.date().isoformat(), "durationSeconds": workout["duration"],
                   "volumeLbReps": totals["volume"], "reps": totals["repetitions"] if totals["rep_range"] else None})
    trend_analysis = trend_insights(trends)
    for metric, ranges in (analyst.get("trends") or {}).items():
        for name, value in (ranges or {}).items():
            if value and metric in trend_analysis:
                trend_analysis[metric][name] = value["text"]
    date_label = f"{start:%A, %B} {start.day}, {start:%Y}"
    minutes, seconds = divmod(int(workout["duration"]), 60)
    commentary = {row["exerciseId"]: row["analysis"]["text"] for row in analyst.get("exercises", [])}
    exercises = [exercise_dto(item, commentary) for item in context["exercises"]]
    thumbnails = chart_thumbnails(chart)
    for source, exercise in zip(context["exercises"], exercises):
        if thumbnail := thumbnails.get(source["title"]):
            exercise["thumbnailUrl"] = thumbnail
    by_id = {item["id"]: item for item in exercises}
    executive = analyst.get("executive")
    highlight = workout_highlight(context["exercises"], executive["highlightExerciseId"] if executive else None)
    references = []
    comparison = context.get("comparison")
    reference_label = "Compared with prior comparable sets"
    reference_note = "Each exercise uses its selected historical comparison."
    if comparison is not None:
        scope = "previous session of this routine" if comparison["same_routine"] else "previous session"
        reference_label = f"Compared only with the {scope}"
        reference_note = "Only one session is used as the baseline. Sets must match at the same logged load."
        if not comparison["session_ids"]:
            reference_label = f"No {scope} in the available history."
            reference_note = "A session baseline is unavailable."
        elif not totals["sets_matched"]:
            reference_note = f"No sets matched the {scope} at the same logged load."
    if not context.get("history_complete"):
        reference_note += " Available history is incomplete."

    def insight(item, name="analysis"):
        return {name: item["text"]} if item else {}

    def verdict(item):
        if not item:
            return {}
        conclusions = item["conclusions"]
        return {"verdict": " ".join(c["text"] for c in conclusions),
                "verdictConclusions": [{"text": c["text"], **{k: c[k] for k in ("icon", "title") if c[k]}}
                                       for c in conclusions]}

    cardio = None
    if (hr := context["cardiovascular"]) and any(hr[k] is not None for k in ("average", "min", "max", "calories")):
        cardio = {"average": hr["average"], "min": hr["min"], "max": hr["max"], "calories": hr["calories"],
                  "samples": hr["count"], "originalChartAvailable": False,
                  "windows": [{"id": w["exercise_id"], "name": by_id[w["exercise_id"]]["name"],
                               "muscle": by_id[w["exercise_id"]]["muscle"], "samples": w["count"],
                               **{k: w[k] for k in ("min", "mean", "max")}} for w in hr["windows"]],
                  **insight(analyst.get("cardiovascular"))}
    progression = None
    if totals["sets_matched"]:
        progression = {"repsPrevious": workload["previous_reps"], "repsCurrent": workload["current_reps"],
                       "repsPct": workload["reps_change"], "volumePrevious": workload["previous"],
                       "volumeCurrentMatched": workload["matched"], "volumeCurrentUnmatched": workload["unmatched"],
                       "volumePct": workload["volume_change"], **insight(analyst.get("progressiveOverload"))}

    for ref_id in analyst.get("referenceIds", []):
        ref = evidence.REGISTRY[ref_id]
        references.append({"title": f'{ref["authors"]} ({ref["year"]}) — {ref["title"]}', "url": ref["url"]})

    return {
        "version": "8.0", "title": workout["title"], "dateLabel": date_label, "durationLabel": f"{minutes}:{seconds:02d}",
        "exerciseCount": totals["exercise_count"], "workingSets": totals["working_sets"],
        "repetitions": totals["repetitions"] if totals["rep_range"] else None, "volumeLbReps": totals["volume"],
        "repRange": "–".join(map(str, totals["rep_range"])) if totals["rep_range"] else None,
        "performance": {"changePct": totals["percent"], "eligible": totals["eligible"], "matchedSets": totals["sets_matched"],
                        "referenceLabel": reference_label,
                        "improved": classes.get("improved", 0), "maintained": classes.get("maintained", 0),
                        "lower": classes.get("regressed", 0),
                        "referenceNote": reference_note},
        "executive": {"headline": executive["headline"] if executive else "Recorded workout performance",
                      "text": executive["analysis"]["text"] if executive else
                      f'{totals["eligible"]} of {totals["exercise_count"]} exercises supported an overall performance comparison.',
                      **highlight},
        "muscles": [{"name": name, "sets": count} for name, count in totals["muscles"].items()],
        **insight(analyst.get("muscleWorkload"), "muscleAnalysis"),
        **({"muscleRadar": context["muscle_radar"]} if context.get("muscle_radar") else {}),
        "cardio": cardio, "exercises": exercises, "progression": progression, "workoutTrends": trends, "trendAnalysis": trend_analysis,
        "opportunities": [{"title": row["title"], "text": f'{row["description"]} {row["reason"]}'}
                          for row in analyst.get("opportunities", [])],
        **verdict(analyst.get("finalVerdict")),
        "references": references,
    }
