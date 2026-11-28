"""Earlier reports of the same routine as one fact: what was concluded before, to compare against now."""

FACT_ID = "history.reports"
LIMIT = 3


def _round(value, digits=1):
    return round(value, digits) if isinstance(value, (int, float)) else None


def digest(entry):
    """Compact view of one stored report: its metrics and, when the model wrote one, its conclusions."""
    context, report = entry["context"], entry.get("report") or {}
    summary = context.get("summary") or {}
    verdict = report.get("finalVerdict") or {}
    item = {
        "date": str(context.get("workout", {}).get("start", ""))[:10],
        "performance_change_pct": _round(summary.get("percent")),
        "exercise_outcomes": summary.get("classes") or {},
        "working_sets": summary.get("working_sets"),
        "exercises": [{"exercise": exercise.get("title"), "change_pct": _round(exercise.get("percent"))}
                      for exercise in context.get("exercises") or []],
    }
    headline = (report.get("executive") or {}).get("headline")
    if headline:
        item["headline"] = headline
    titles = [c.get("title") for c in verdict.get("conclusions") or [] if isinstance(c, dict) and c.get("title")]
    if titles:
        item["verdict"] = titles
    opportunities = [o.get("title") for o in report.get("opportunities") or [] if isinstance(o, dict) and o.get("title")]
    if opportunities:
        item["opportunities"] = opportunities
    return item


def fact(entries):
    """None when the routine has no earlier report; otherwise newest first, at most LIMIT reports."""
    reports = [digest(entry) for entry in entries[:LIMIT] if isinstance(entry.get("context"), dict)]
    if not reports:
        return None
    return {"reports": reports, "count": len(reports),
            "note": "Earlier reports of this routine, newest first. Their conclusions are earlier interpretations, "
                    "not measurements of this session."}


def attach(context, store, routine_id):
    """Add the fact to a built context. Reports are looked up before this workout's start."""
    if not routine_id:
        return context
    value = fact(store.reports(routine_id, before=context["workout"]["start"], limit=LIMIT))
    if value:
        context["facts"][FACT_ID] = value
    return context
