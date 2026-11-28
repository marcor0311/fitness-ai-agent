"""Cardiovascular analysis from a previously captured Hevy enrichment snapshot."""

from collections import defaultdict
from math import isfinite
from statistics import mean

from .. import heart_rate, hevy_web
from ..hevy import HevyError


MIN_WINDOW_SAMPLES = 8
MAX_TRACE_GAP_SECONDS = 45
MATERIAL_MEAN_SHIFT_BPM = 5


def snapshot_from_chart(data):
    return {"id": data["id"], "start": data["start"].isoformat(), "end": data["end"].isoformat(),
            "biometrics": data["biometrics"],
            "exercises": [{"template_id": exercise.get("template_id"), "title": exercise["title"],
                           "thumbnail_url": exercise.get("thumbnail_url"),
                           "completed_at": [moment.isoformat() for moment in exercise["set_ends"]]}
                          for exercise in data["exercises"]]}


def bounded(value, low, high):
    return type(value) in (int, float) and isfinite(value) and low <= value <= high


def normalize_samples(records, start, end):
    duration = (end - start).total_seconds()
    by_time = defaultdict(set)
    rejected = 0
    for record in records if isinstance(records, list) else []:
        try:
            offset = heart_rate.sample_offset(record, start)
            rate = record["bpm"]
            if bounded(offset, 0, duration) and bounded(rate, 25, 250):
                by_time[offset].add(rate)
            else:
                rejected += 1
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
            rejected += 1
    conflicts = [offset for offset, rates in by_time.items() if len(rates) > 1]
    # A conflicting timestamp has no defensible single BPM value.
    return sorted((offset, next(iter(rates))) for offset, rates in by_time.items() if len(rates) == 1), conflicts, rejected


def match_completion_groups(raw, exercises, start, duration, *, allow_overlap=False):
    grouped = defaultdict(list)
    for group in raw if isinstance(raw, list) else []:
        if not isinstance(group, dict):
            return []
        grouped[str(group.get("template_id") or "").lower()].append(group)
    mapped = []
    for exercise in exercises:
        template_id = exercise["template_id"]
        candidates = grouped.get(template_id, []) if template_id else []
        if len(candidates) != 1 or sum(x["template_id"] == template_id for x in exercises) != 1:
            return []
        try:
            moments = sorted((hevy_web.moment(t) - start).total_seconds() for t in candidates[0]["completed_at"])
        except (ValueError, HevyError, TypeError, KeyError, OverflowError, OSError):
            return []
        if not moments or moments[0] < 0 or moments[-1] > duration:
            return []
        mapped.append((exercise, moments))
    mapped.sort(key=lambda pair: pair[1][0])
    # The heart-rate windows need one exercise at a time; the order only needs each exercise's first set,
    # so supersets and alternated exercises still get a position.
    if not allow_overlap and any(previous[-1] >= following[0] for (_, previous), (_, following) in zip(mapped, mapped[1:])):
        return []
    return mapped


def estimate_windows(groups, duration, *, midpoint=True):
    boundaries = [0.0]
    boundaries += [(left[-1] + right[0]) / 2 if midpoint else left[-1]
                   for (_, left), (_, right) in zip(groups, groups[1:])]
    boundaries.append(duration)
    return [(exercise, boundaries[i], boundaries[i + 1], i == len(groups) - 1)
            for i, (exercise, _) in enumerate(groups)]


def window_stats(samples, low, high, inclusive, minimum):
    rates = [bpm for moment, bpm in samples if low <= moment < high or (inclusive and moment == high)]
    if len(rates) < minimum:
        return None
    return {"start": low, "end": high, "count": len(rates), "min": min(rates), "mean": mean(rates), "max": max(rates)}


def existing_timeline(samples, biometrics, raw, start, end):
    """Use the original chart model and its last-completion spans verbatim."""
    exercises = []
    if isinstance(raw, list):
        for item in raw:
            try:
                ends = sorted(hevy_web.moment(value) for value in item["completed_at"])
                if ends and start <= ends[0] <= ends[-1] <= end:
                    exercises.append({"title": item.get("title") or "Exercise",
                                      "thumbnail_url": item.get("thumbnail_url"), "set_ends": ends})
            except (HevyError, KeyError, TypeError, ValueError, OverflowError, OSError):
                continue
    exercises.sort(key=lambda item: item["set_ends"][-1])
    clean = dict(biometrics, heart_rate_samples=[
        {"timestamp_ms": (start.timestamp() + offset) * 1000, "bpm": bpm} for offset, bpm in samples
    ])
    # Very close endpoint readings can round across a millisecond in the original model.
    for record in clean["heart_rate_samples"]:
        record["timestamp_ms"] = min(end.timestamp() * 1000,
                                     max(start.timestamp() * 1000, record["timestamp_ms"]))
    return heart_rate.chart_model(clean, start, end, exercises)


def execution_order(snapshot, workout, exercises, *, within_session=True):
    """One-indexed positions by first completed set, only when every exercise is verified by Hevy Web timestamps.

    The official API index is the routine's list order, not the order the exercises were performed in.
    """
    if not isinstance(snapshot, dict) or str(snapshot.get("id", "")).casefold() != str(workout.get("id", "")).casefold():
        return {}
    try:
        start, end = hevy_web.moment(workout["start_time"]), hevy_web.moment(workout["end_time"])
        if (abs((hevy_web.moment(snapshot["start"]) - start).total_seconds()) >= 1
                or abs((hevy_web.moment(snapshot["end"]) - end).total_seconds()) >= 1):
            return {}
    except (ValueError, HevyError, TypeError, KeyError, OverflowError, OSError):
        return {}
    if not within_session:
        # Times logged after the session sit outside start/end; order by them without the window check.
        try:
            stamps = [hevy_web.moment(t) for g in snapshot.get("exercises") or [] for t in g["completed_at"]]
            start, end = min(stamps), max(stamps)
        except (ValueError, HevyError, TypeError, KeyError, OverflowError, OSError):
            return {}
    groups = match_completion_groups(snapshot.get("exercises") or [], exercises, start, (end - start).total_seconds(),
                                     allow_overlap=True)
    if len(groups) != len(exercises):
        return {}
    return {exercise["id"]: i + 1 for i, (exercise, _) in enumerate(groups)}


def analyze(snapshot, workout, exercises, start, end, *, minimum=MIN_WINDOW_SAMPLES,
            gap_seconds=MAX_TRACE_GAP_SECONDS):
    if not isinstance(snapshot, dict) or str(snapshot.get("id", "")).casefold() != workout["id"].casefold():
        return None, {}
    try:
        if (abs((hevy_web.moment(snapshot["start"]) - start).total_seconds()) >= 1
                or abs((hevy_web.moment(snapshot["end"]) - end).total_seconds()) >= 1):
            return None, {}
    except (ValueError, HevyError, TypeError, KeyError, OverflowError, OSError):
        return None, {}
    duration = (end - start).total_seconds()
    raw_exercises = snapshot.get("exercises") or []
    groups = match_completion_groups(raw_exercises, exercises, start, duration)
    order = {exercise["id"]: i for i, (exercise, _) in enumerate(groups)}
    biometrics = snapshot.get("biometrics")
    biometrics = biometrics if isinstance(biometrics, dict) else {}
    samples, conflicts, rejected = normalize_samples(biometrics.get("heart_rate_samples") or [], start, end)
    device_average = biometrics.get("average_heart_rate")
    device_average = device_average if bounded(device_average, 25, 250) else None
    calories = biometrics.get("total_calories")
    calories = calories if bounded(calories, 0, 10000) else None
    if not samples and device_average is None and calories is None:
        return None, order
    rates = [bpm for _, bpm in samples]
    sample_average = mean(rates) if rates else None
    average = device_average if device_average is not None else sample_average
    lows, highs = [bpm for t, bpm in samples if t < duration / 2], [bpm for t, bpm in samples if t >= duration / 2]
    gaps = [right[0] - left[0] for left, right in zip(samples, samples[1:])]
    windows = []
    midpoint_windows = estimate_windows(groups, duration)
    for (exercise, low, high, inclusive), (_, old_low, old_high, _) in zip(
            midpoint_windows, estimate_windows(groups, duration, midpoint=False)):
        stats = window_stats(samples, low, high, inclusive, minimum)
        if stats:
            alternative = window_stats(samples, old_low, old_high, inclusive, minimum)
            windows.append(dict(stats, exercise_id=exercise["id"], title=exercise["title"],
                                alternative=alternative,
                                sensitive=alternative is None or abs(stats["mean"] - alternative["mean"])
                                >= MATERIAL_MEAN_SHIFT_BPM))
    summary = {"average": average, "min": min(rates, default=None), "max": max(rates, default=None), "calories": calories}
    model = (existing_timeline(samples, {"average_heart_rate": device_average, "total_calories": calories},
                               raw_exercises, start, end) if samples else None)
    return {**summary, "device_average": device_average, "sample_average": sample_average, "count": len(samples),
            "coverage": (samples[-1][0] - samples[0][0]) / duration if samples else 0,
            "covered_intervals": sum(g for g in gaps if g <= gap_seconds) / duration,
            "first_half_mean": mean(lows) if lows else None, "second_half_mean": mean(highs) if highs else None,
            "max_gap": max(gaps, default=None), "gap_count": sum(g > gap_seconds for g in gaps),
            "timestamp_conflicts": len(conflicts), "rejected_samples": rejected,
            "windows": windows, "model": model, "elapsed_samples": samples}, order


def validate(data, duration):
    if not data or not data["model"]:
        return
    model = data["model"]
    samples = data["elapsed_samples"]
    times, rates = zip(*samples)
    if (model["duration"] != duration or data["count"] != len(samples)
            or not 0 <= times[0] <= times[-1] <= duration
            or any(a >= b for a, b in zip(times, times[1:]))
            or data["min"] != min(rates) or data["max"] != max(rates) or data["sample_average"] != mean(rates)
            or any(model["summary"][k] != data[k] for k in ("min", "max", "calories"))):
        raise ValueError("cardiovascular metrics did not reconcile.")
    for window in data["windows"]:
        stats = window_stats(samples, window["start"], window["end"], window["end"] == duration, 1)
        if stats is None or any(stats[key] != window[key] for key in stats):
            raise ValueError("cardiovascular window metrics did not reconcile.")
