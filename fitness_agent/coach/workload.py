"""Deterministic overall training workload: a period against the equal period before it."""

from calendar import monthrange
from collections import Counter
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..review import timestamp
from ..workout import key

AXES = ("back", "chest", "core", "shoulders", "arms", "legs")
GROUPS = {
    "lats": "back", "upper_back": "back", "lower_back": "back", "traps": "back", "neck": "back",
    "chest": "chest", "abdominals": "core", "obliques": "core", "shoulders": "shoulders",
    "biceps": "arms", "triceps": "arms", "forearms": "arms",
    "quadriceps": "legs", "hamstrings": "legs", "glutes": "legs", "calves": "legs",
    "abductors": "legs", "adductors": "legs",
}


def months_before(moment, count):
    year, month = divmod(moment.year * 12 + moment.month - 1 - count, 12)
    month += 1
    return moment.replace(year=year, month=month, day=min(moment.day, monthrange(year, month)[1]))


def grouped(counts):
    result = Counter()
    for name, value in counts.items():
        if name in GROUPS:
            result[GROUPS[name]] += value
    return result


def totals(rows):
    muscles, sets = Counter(), 0
    for _, _, counts, _, _ in rows:
        muscles.update(grouped(counts))
        sets += sum(counts.values())
    return {"workouts": len(rows), "durationSeconds": round(sum(row[3] for row in rows)),
            "volumeLbReps": round(sum(row[4] for row in rows), 1), "sets": sets,
            "muscles": [muscles[name] for name in AXES]}


def radar(current, history, start, timezone, history_complete, previous_id=None, duration=0.0, volume=0.0):
    try:
        local = start.astimezone(ZoneInfo(timezone))
    except (ZoneInfoNotFoundError, ValueError):
        local = start
    today = ("current", start, {k: v for k, v in current.items() if v}, duration, volume)
    rows = [(key(workout), timestamp(workout["start_time"]), counts, seconds, lifted)
            for workout, counts, seconds, lifted in history if sum(counts.values())]
    rows.append(today)
    if not any(grouped(today[2]).values()):
        return None
    spans = {"30d": lambda moment, n: moment - timedelta(days=30 * n),
             "3m": lambda moment, n: months_before(moment, 3 * n),
             "1y": lambda moment, n: months_before(moment, 12 * n)}
    periods = []
    for period in ("30d", "3m", "1y", "all"):
        if period == "all":
            now, before = rows, None
        else:
            one, two = spans[period](local, 1), spans[period](local, 2)
            now = [row for row in rows if row[1] > one]
            before = [row for row in rows if two < row[1] <= one]
        now_totals = totals(now)
        before_totals = totals(before) if before is not None else None
        periods.append({"id": period, "current": now_totals, "previous": before_totals,
                        "insight": insight(period, now_totals, before_totals)})
    return {"axes": list(AXES), "periods": periods, "historyComplete": history_complete}


def insight(period, now, before):
    label = {"30d": "the last 30 days", "3m": "the last 3 months",
             "1y": "the last year", "all": "all recorded history"}[period]
    top = max(range(len(AXES)), key=lambda index: now["muscles"][index])
    lead = (f"{AXES[top].capitalize()} led {label} with {now['muscles'][top]} working sets "
            f"across {now['workouts']} workout{'s' if now['workouts'] != 1 else ''}.")
    if not before or not before["sets"]:
        return lead if period == "all" else lead + " No earlier comparable period is recorded."
    deltas = [a - b for a, b in zip(now["muscles"], before["muscles"])]
    index = max(range(len(AXES)), key=lambda i: abs(deltas[i]))
    reference = "the period before"
    if not deltas[index]:
        return lead + f" Muscle-group set counts match {reference}."
    direction = "up" if deltas[index] > 0 else "down"
    return lead + (f" {AXES[index].capitalize()} moved the most versus {reference}: "
                   f"{direction} {abs(deltas[index])} sets ({before['muscles'][index]} → {now['muscles'][index]}).")
