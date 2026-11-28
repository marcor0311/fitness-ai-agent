"""The existing coach graph with the V8 deterministic fallback and validated interpretation."""

import json
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from . import evidence, metrics, schema
from .chatgpt import PlanUnavailable
from .private import CoachError


MAX_ATTEMPTS = 3


class State(TypedDict, total=False):
    context: dict
    payload: str
    attempt: int
    report: Optional[dict]
    errors: list
    meta: dict


def build_graph(analyze_fn=None):
    def prepare(state):
        context = state["context"]
        metrics.validate(context)
        payload = {"schemaVersion": metrics.VERSION, "facts": context["facts"],
                   "exerciseIds": [x["id"] for x in context["exercises"]],
                   "evidenceVersion": evidence.VERSION, "evidence": evidence.REGISTRY}
        return {"payload": json.dumps(payload, ensure_ascii=False), "attempt": 0, "errors": [], "meta": {},
                "report": None}

    def analyze(state):
        payload = state["payload"]
        if state["errors"]:
            payload += "\nCorrect these validation errors and return the full report:\n- " + "\n- ".join(state["errors"])
        try:
            report, meta = analyze_fn(schema.INSTRUCTIONS, payload)
        except (PlanUnavailable, CoachError, ValueError) as error:
            return {"report": None, "meta": {"fallback": type(error).__name__}, "attempt": MAX_ATTEMPTS}
        return {"report": report, "meta": meta, "attempt": state["attempt"] + 1}

    def check(state):
        return {"errors": schema.validate(state["report"], state["context"])}

    def route(state):
        return "analyze" if state["errors"] and state["attempt"] < MAX_ATTEMPTS else "finish"

    def finish(state):
        report = state["report"] if not state["errors"] else None
        meta = state["meta"]
        if state["errors"] and "fallback" not in meta:
            meta = dict(meta, fallback="validation", validation_errors=state["errors"])
        return {"report": report, "meta": meta}

    workflow = StateGraph(State)
    workflow.add_node("prepare", prepare)
    workflow.add_node("validate", check)
    workflow.add_node("finish", finish)
    workflow.add_edge(START, "prepare")
    if analyze_fn:
        workflow.add_node("analyze", analyze)
        workflow.add_edge("prepare", "analyze")
        workflow.add_edge("analyze", "validate")
        workflow.add_conditional_edges("validate", route, {"analyze": "analyze", "finish": "finish"})
    else:
        workflow.add_edge("prepare", "finish")
    workflow.add_edge("finish", END)
    return workflow.compile()


def chatgpt_analyzer(session, model, reasoning):
    def analyze(instructions, payload):
        nonlocal model
        if not model:
            model = next(iter(session.models()), None)
        if not model:
            raise CoachError("No ChatGPT models are available.")
        return session.structured(model, instructions, payload, "lift_intelligence_v8", schema.REPORT_SCHEMA, reasoning)
    return analyze


def run(context, analyze_fn=None):
    return build_graph(analyze_fn).invoke({"context": context})
