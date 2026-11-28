"""Structured analyst output and local V8 report validation."""

import re
from difflib import SequenceMatcher
from pathlib import Path

from .evidence import REGISTRY


INSTRUCTIONS = Path(__file__).with_name("workout-analyst-v8.md").read_text(encoding="utf-8")
STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}


def obj(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def array(items):
    return {"type": "array", "items": items}


def optional(schema):
    return {"anyOf": [schema, {"type": "null"}]}


INSIGHT = obj(text=STRING, factIds=STRINGS, evidenceIds=STRINGS)
# Outline icons in lift_intelligence_verdict_svgs; the report draws the one the analyst picks.
VERDICT_ICONS = ("activity", "arrow-up-right", "balance", "book-open", "calendar", "chart-bars", "chart-line",
                 "check-circle", "compass", "crosshair", "dumbbell", "eye", "flag", "flask", "focus", "gauge",
                 "heart-pulse", "heart", "layers", "leaf", "lightbulb", "list-check", "map-pin", "medal",
                 "microscope", "mountain", "network", "neural-brain", "repeat", "scan", "search", "shield-check",
                 "sparkles", "target", "timer", "trending-down", "trending-up", "trophy", "wave")
# Each icon's color in the report (frontend/src/model.ts, verdictTone). Keep in sync.
VERDICT_ICON_TONES = {
    "gain": ("trending-up", "arrow-up-right", "trophy", "medal", "check-circle", "shield-check", "target", "mountain",
             "sparkles"),
    "decline": ("trending-down",),
    "health": ("heart-pulse", "heart", "activity", "wave"),
    "breadth": ("layers", "balance", "network", "repeat", "list-check"),
    "watch": ("eye", "search", "scan", "microscope", "flask", "lightbulb", "compass", "focus", "crosshair", "flag",
              "map-pin", "book-open", "neural-brain"),
    "info": ("timer", "calendar", "gauge", "chart-bars", "chart-line", "dumbbell", "leaf"),
}
CONCLUSION = obj(icon=optional({"type": "string", "enum": list(VERDICT_ICONS)}), title=optional(STRING), text=STRING)
TREND_METRICS = ("volume", "reps", "duration")
TREND_RANGES = ("last3Months", "last6Months", "year", "allTime")
REPORT_SCHEMA = obj(
    schemaVersion={"type": "string", "enum": ["8.0"]},
    executive=obj(headline=STRING, analysis=INSIGHT, highlightExerciseId=optional(STRING)),
    muscleWorkload=optional(INSIGHT),
    cardiovascular=optional(INSIGHT),
    exercises=array(obj(exerciseId=STRING, analysis=INSIGHT)),
    progressiveOverload=optional(INSIGHT),
    trends=optional(obj(**{metric: optional(obj(**{name: optional(INSIGHT) for name in TREND_RANGES}))
                           for metric in TREND_METRICS})),
    opportunities=array(obj(title=STRING, description=STRING, reason=STRING,
                            priority={"type": "string", "enum": ["primary", "secondary"]},
                            exerciseIds=STRINGS, supportingFactIds=STRINGS)),
    finalVerdict=obj(conclusions=array(CONCLUSION), supportingFactIds=STRINGS),
    referenceIds=STRINGS,
)

PRESCRIPTION = re.compile(
    r"\b(?:increase|decrease|raise|reduce|add|remove|replace|swap|switch|use|target|aim for|perform|do|take|eat|rest)"
    r"\s+(?:your\s+|the\s+|more\s+|fewer\s+|less\s+)?(?:sets?|reps?|repetitions?|weight|loads?|exercises?|"
    r"volume|frequency|rest|calories|protein|deload|workouts?)\b"
    r"|\b(?:next (?:time|workout|session|set)|you should|you need to|you must|"
    r"lift heavier|rest for|try adding|take a deload)\b", re.I)
PHYSIOLOGY = re.compile(
    r"\b(?:proves?|confirms?|shows?|demonstrates?|caused|indicates?|achieved|suggests?)\b.{0,60}"
    r"\b(?:failure|fatigue|hypertroph\w*|muscle growth|mechanical tension|readiness|rir|rpe|"
    r"cardiovascular fitness|vo2|heart rate variability|clinical|recovery|rest duration)\b"
    r"|\b(?:near(?:er)?|close(?:r)?) to failure\b|\b(?:you reached|you hit) failure\b"
    r"|\byou (?:were fatigued|gained muscle|accumulated fatigue)\b", re.I)
RECORD = re.compile(r"\b(?:personal (?:record|best)|lifetime best|new record|all[- ]time best|PRs?)\b", re.I)
NUMERIC = re.compile(r"[\d%<>]|\bhttps?\b")
FACT_LIMITS = {"session.stimulus_limits"}


def fact_family(fact_id):
    """The report section a fact belongs to; the verdict must synthesize across more than one."""
    prefix = fact_id.split(".", 1)[0]
    return "exercise" if prefix.startswith("exercise-") else prefix


def check_shape(value, schema, path="report"):
    if "anyOf" in schema:
        if any(not check_shape(value, shape, path) for shape in schema["anyOf"]):
            return []
        return [f"{path} has the wrong type."]
    kind = schema["type"]
    if kind == "null":
        return [] if value is None else [f"{path} must be null."]
    if kind == "string":
        if (not isinstance(value, str) or not value.strip()
                or ("enum" in schema and value not in schema["enum"])):
            return [f"{path} contains an invalid string."]
        return []
    if kind == "array":
        if not isinstance(value, list):
            return [f"{path} must be a list."]
        return [error for i, item in enumerate(value)
                for error in check_shape(item, schema["items"], f"{path}[{i}]")]
    if not isinstance(value, dict) or value.keys() != schema["properties"].keys():
        return [f"{path} must contain exactly the schema fields."]
    return [error for name, shape in schema["properties"].items()
            for error in check_shape(value[name], shape, f"{path}.{name}")]


def _evidence_ids(value):
    if isinstance(value, dict):
        return [i for key, item in value.items() for i in (item if key == "evidenceIds" and isinstance(item, list)
                                                             else _evidence_ids(item))]
    return [i for item in value for i in _evidence_ids(item)] if isinstance(value, list) else []


def normalize(report):
    """Upgrade analyses saved by earlier V8 schemas: no per-metric trends, a removed hypertrophy section."""
    if not isinstance(report, dict):
        return report
    report = dict(report)
    report.setdefault("trends", None)
    if isinstance(report.get("finalVerdict"), dict):
        # Verdicts saved before the closing card carry one text paragraph.
        verdict = dict(report["finalVerdict"])
        if "text" in verdict and "conclusions" not in verdict:
            verdict["conclusions"] = [verdict.pop("text")]
        if isinstance(verdict.get("conclusions"), list):
            verdict["conclusions"] = [{"icon": None, "title": None, "text": item} if isinstance(item, str) else item
                                      for item in verdict["conclusions"]]
        report["finalVerdict"] = verdict
    if "hypertrophy" in report:
        del report["hypertrophy"]
        used = set(_evidence_ids({k: v for k, v in report.items() if k != "referenceIds"}))
        if isinstance(report.get("referenceIds"), list):
            report["referenceIds"] = [i for i in report["referenceIds"] if i in used]
    return report


def validate(report, context):
    # Verdicts saved before titled conclusions existed keep their original rules.
    old_verdict = report.get("finalVerdict") if isinstance(report, dict) else None
    legacy_verdict = isinstance(old_verdict, dict) and "conclusions" not in old_verdict
    plain_verdict = legacy_verdict or (isinstance(old_verdict, dict) and isinstance(old_verdict.get("conclusions"), list)
                                       and any(isinstance(item, str) for item in old_verdict["conclusions"]))
    report = normalize(report)
    errors = check_shape(report, REPORT_SCHEMA)
    if errors:
        return errors
    facts = context["facts"]
    exercises = {x["id"]: x for x in context["exercises"]}
    referenced, prose = set(), []

    def fact_refs(label, ids, allowed):
        if not ids or len(set(ids)) != len(ids) or not set(ids) <= allowed:
            errors.append(f"{label} needs unique, relevant fact IDs from the supplied catalog.")

    def wording(label, message, ids, limit, *, compare=False):
        # Metrics and references belong to the renderer. These checks screen explicit
        # violations of analyst scope before any narrative reaches that renderer.
        if len(message.split()) > limit or NUMERIC.search(message):
            errors.append(f"{label} exceeds its word limit or contains raw metrics, markup or links.")
        if PRESCRIPTION.search(message) or PHYSIOLOGY.search(message):
            errors.append(f"{label} contains a prescription or an unsupported physiological claim.")
        if RECORD.search(message) and not any(i in facts and i.endswith(".records") for i in ids):
            errors.append(f"{label} mentions a personal record without a verified record fact.")
        if compare:
            prose.append((label, message))

    def insight(label, value, scope, allowed, limit):
        if value is None:
            return
        ids, evidence = value["factIds"], value["evidenceIds"]
        fact_refs(label, ids, allowed)
        wording(label, value["text"], ids, limit, compare=True)
        if len(set(evidence)) != len(evidence) or any(scope not in REGISTRY.get(i, {}).get("scopes", ()) for i in evidence):
            errors.append(f"{label} references unapproved or irrelevant evidence IDs.")
        referenced.update(evidence)

    noncardio = {i for i in facts if not i.startswith("cardio.")}
    all_facts = set(facts)
    exercise_facts = {i for i in facts if i.startswith("exercise-")}
    cardio_facts = all_facts - noncardio
    exec_ = report["executive"]
    insight("Executive", exec_["analysis"], "performance", noncardio, 80)
    wording("Headline", exec_["headline"], exec_["analysis"]["factIds"], 14)
    highlight = exec_["highlightExerciseId"]
    if highlight is not None:
        exercise = exercises.get(highlight)
        if (not exercise or (not exercise["records"] and not (exercise["percent"] or 0) > 0)
                or not any(i.startswith(highlight + ".") for i in exec_["analysis"]["factIds"])):
            errors.append("The highlight must reference a documented improvement or a verified record.")
    insight("Muscle workload", report["muscleWorkload"], "workload",
            {"session.workload", "session.comparable_workload"} | exercise_facts, 60)
    if report["cardiovascular"] and (not cardio_facts
            or not set(report["cardiovascular"]["factIds"]) & cardio_facts):
        errors.append("Cardiovascular commentary requires cardiovascular facts.")
    insight("Cardiovascular", report["cardiovascular"], "cardio", cardio_facts | exercise_facts, 110)
    if report["progressiveOverload"] and not context["summary"]["sets_matched"]:
        errors.append("Overload commentary requires comparable sets.")
    insight("Progressive overload", report["progressiveOverload"], "overload", noncardio, 70)

    # Trend views are self-contained and may legitimately resemble each other when ranges hold the
    # same sessions, so they are checked individually rather than against the report-wide prose budget.
    for metric, ranges in (report["trends"] or {}).items():
        for name, value in (ranges or {}).items():
            if value is None:
                continue
            fact = f"trend.{metric}.{name}"
            label = f"{metric.title()} trend ({name})"
            if fact not in facts:
                errors.append(f"{label} commentary requires its trend fact.")
            fact_refs(label, value["factIds"], {fact})
            wording(label, value["text"], value["factIds"], 40)
            if any("overload" not in REGISTRY.get(i, {}).get("scopes", ()) for i in value["evidenceIds"]):
                errors.append(f"{label} references unapproved or irrelevant evidence IDs.")
            referenced.update(value["evidenceIds"])

    exercise_ids = [item["exerciseId"] for item in report["exercises"]]
    if set(exercise_ids) != exercises.keys() or len(exercise_ids) != len(exercises):
        errors.append("Every completed exercise requires exactly one analysis.")
    for item in report["exercises"]:
        i = item["exerciseId"]
        insight(i, item["analysis"], "performance", {fact for fact in facts if fact.startswith(i + ".")}, 50)

    if len(report["opportunities"]) > 3:
        errors.append("At most three evidence-based opportunities are allowed.")
    for index, opportunity in enumerate(report["opportunities"], start=1):
        ids = opportunity["supportingFactIds"]
        related = set(opportunity["exerciseIds"])
        label = f"Opportunity {index}"
        fact_refs(label, ids, all_facts - FACT_LIMITS)
        if (len(related) != len(opportunity["exerciseIds"]) or not related <= exercises.keys()
                or any(not any(f.startswith((i + ".", "cardio." + i)) for f in ids) for i in related)):
            errors.append(f"{label} refers to an unknown or unsupported exercise.")
        for field, limit in (("title", 12), ("description", 45), ("reason", 35)):
            wording(label + " " + field, opportunity[field], ids, limit, compare=field != "title")

    verdict = report["finalVerdict"]
    fact_refs("Final verdict", verdict["supportingFactIds"], all_facts - FACT_LIMITS)
    verdict_ids = verdict["supportingFactIds"]
    if not 1 <= len(verdict["conclusions"]) <= 3:
        errors.append("The final verdict needs one to three conclusions.")
    for index, conclusion in enumerate(verdict["conclusions"], start=1):
        label = f"Verdict conclusion {index}"
        wording(label, conclusion["text"], verdict_ids, 75 if legacy_verdict else 40, compare=True)
        if conclusion["title"] is not None:
            wording(label + " title", conclusion["title"], verdict_ids, 6)
        elif not plain_verdict:
            errors.append(f"{label} needs a title.")
        if conclusion["icon"] is None and not plain_verdict:
            errors.append(f"{label} needs an icon from the verdict catalog.")
    icons = [c["icon"] for c in verdict["conclusions"] if c["icon"]]
    if len(set(icons)) != len(icons):
        errors.append("Each verdict conclusion needs a different icon.")
    if sum(len(c["text"].split()) for c in verdict["conclusions"]) > 75:
        errors.append("The final verdict exceeds its word limit.")
    available = {fact_family(i) for i in all_facts - FACT_LIMITS}
    if not legacy_verdict and len({fact_family(i) for i in verdict_ids}) < min(2, len(available)):
        errors.append("Final verdict must synthesize facts from at least two report sections.")
    if (referenced != set(report["referenceIds"]) or len(referenced) != len(report["referenceIds"])
            or not referenced <= REGISTRY.keys()):
        errors.append("Reference IDs must be exactly the verified evidence used in commentary.")
    if sum(len(message.split()) for _, message in prose) > 650 + max(0, len(exercises) - 5) * 40:
        errors.append("The report exceeds its overall commentary budget.")
    for index, (label, message) in enumerate(prose):
        a = " ".join(re.findall(r"\w+", message.casefold()))
        for other, duplicate in prose[:index]:
            b = " ".join(re.findall(r"\w+", duplicate.casefold()))
            if a == b or (min(len(a), len(b)) > 45 and SequenceMatcher(None, a, b).ratio() >= 0.84):
                errors.append(f"{label} repeats commentary from {other}.")
                break
    return list(dict.fromkeys(errors))
