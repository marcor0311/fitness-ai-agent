"""Lift Intelligence uses local fixtures, simulated model calls and simulated Gmail."""

from copy import deepcopy
from email import policy
from email.parser import BytesParser
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from fitness_agent.runtime import private_write
from fitness_agent.coach import metrics, sample, schema
from fitness_agent.hevy import HevyError

try:
    from fitness_agent.coach import graph, runner
    from fitness_agent.coach.chatgpt import PlanUnavailable
    from fitness_agent.coach.gmail import GmailAmbiguous, GmailUnavailable
    from fitness_agent.coach.private import CoachError
except ImportError:  # pragma: no cover
    graph = None


def insight(text, *facts, evidence=()):
    return {"text": text, "factIds": list(facts), "evidenceIds": list(evidence)}


def narrative():
    return {
        "schemaVersion": "8.0",
        "executive": {
            "headline": "A stronger benchmark on the squat",
            "analysis": insight("Performance advanced across the comparable squat sets.", "exercise-1.sets"),
            "highlightExerciseId": "exercise-1",
        },
        "muscleWorkload": insight("Primary allocation was concentrated on the quadriceps.", "session.workload"),
        "cardiovascular": None,
        "exercises": [
            {"exerciseId": "exercise-1",
             "analysis": insight("The change was visible from the opening effort.", "exercise-1.sets")},
            {"exerciseId": "exercise-2",
             "analysis": insight("The later curl set also fell below its previous benchmark.", "exercise-2.sets")},
            {"exerciseId": "exercise-3",
             "analysis": insight("The calf raise established an initial comparison point.", "exercise-3.sets")},
        ],
        "progressiveOverload": insight("The additional workloads are recorded outside the matched subtotal.",
                                       "session.comparable_workload", evidence=["plotkin-2022"]),
        "opportunities": [],
        "finalVerdict": {"conclusions": [
            {"icon": "flag", "title": "A new starting point.",
             "text": "The newer calf raise entry gives your history a useful starting point."},
            {"icon": "trending-up", "title": "The squat sets the bar.",
             "text": "The squat opening set is now the reference at its current load."}],
                         "supportingFactIds": ["exercise-3.sets", "session.workload"]},
        "referenceIds": ["plotkin-2022"],
    }


class SchemaTest(unittest.TestCase):
    def setUp(self):
        self.context = metrics.build(*sample.synthetic())

    def test_validated_narrative(self):
        self.assertEqual(schema.validate(narrative(), self.context), [])

    def test_legacy_hypertrophy_section_is_dropped_with_its_references(self):
        report = narrative()
        report["progressiveOverload"]["evidenceIds"] = []
        report["referenceIds"] = ["plotkin-2022"]
        report["hypertrophy"] = {"performance": {"status": "Mixed", "analysis": insight(
            "Repetition gains are a form of progression.", "session.performance", evidence=["plotkin-2022"])}}
        self.assertEqual(schema.validate(report, self.context), [])
        self.assertEqual(schema.normalize(report)["referenceIds"], [])

    def test_trend_commentary_cites_only_its_own_metric_and_range(self):
        ranges = ("last3Months", "last6Months", "year", "allTime")
        for metric in ("volume", "reps", "duration"):
            for name in ranges:
                self.assertIn(f"trend.{metric}.{name}", self.context["facts"])
        report = narrative()
        report["trends"] = {metric: {name: insight(f"This window holds no earlier {metric} session for the routine.",
                                                   f"trend.{metric}.{name}") for name in ranges}
                            for metric in ("volume", "reps", "duration")}
        self.assertEqual(schema.validate(report, self.context), [])
        report["trends"]["duration"]["year"] = insight("Session length stayed short while workload was high.",
                                                       "trend.duration.year", "trend.volume.year")
        self.assertTrue(any("Duration trend (year)" in e for e in schema.validate(report, self.context)))
        report["trends"]["duration"]["year"] = insight("Session length was short.", "trend.duration.allTime")
        self.assertTrue(any("Duration trend (year)" in e for e in schema.validate(report, self.context)))

    def test_invalid_references_and_missing_fields(self):
        report = narrative()
        report["exercises"].pop()
        report["executive"]["analysis"]["factIds"] = ["exercise-5.sets"]
        report["progressiveOverload"]["evidenceIds"] = ["made-up"]
        errors = schema.validate(report, self.context)
        self.assertTrue(any("exactly one" in x for x in errors))
        self.assertTrue(any("relevant fact" in x for x in errors))
        self.assertTrue(any("unapproved" in x for x in errors))
        del report["finalVerdict"]
        self.assertTrue(schema.validate(report, self.context))

    def test_rejects_prose_outside_the_analyst_scope(self):
        for text, error in (
            ("Add more sets for the squat.", "prescription"),
            ("The workout proves local fatigue.", "physiological"),
            ("Your new personal record came from the squat.", "verified record"),
            ("You improved 12%.", "raw metrics"),
        ):
            report = narrative()
            report["finalVerdict"]["conclusions"] = [text]
            with self.subTest(text=text):
                self.assertTrue(any(error in item for item in schema.validate(report, self.context)))

    def test_verdict_synthesizes_across_sections(self):
        report = narrative()
        report["finalVerdict"]["supportingFactIds"] = ["exercise-1.sets", "exercise-3.sets"]
        self.assertTrue(any("at least two report sections" in e for e in schema.validate(report, self.context)))
        report["finalVerdict"]["supportingFactIds"] = ["exercise-1.sets", "trend.duration.year"]
        self.assertEqual(schema.validate(report, self.context), [])

    def test_verdict_conclusions_obey_analyst_scope(self):
        for field, value, error in (
            ("conclusions", ["Next session you should add a set to the squat."], "prescription"),
            ("conclusions", ["One.", "Two.", "Three.", "Four."], "one to three"),
        ):
            report = narrative()
            report["finalVerdict"][field] = value
            with self.subTest(field=field, value=value):
                self.assertTrue(any(error in item for item in schema.validate(report, self.context)))

    def test_verdict_cards_need_a_title_and_a_distinct_catalog_icon(self):
        report = narrative()
        report["finalVerdict"]["conclusions"][1]["title"] = None
        self.assertTrue(any("needs a title" in e for e in schema.validate(report, self.context)))
        report = narrative()
        report["finalVerdict"]["conclusions"][1]["icon"] = "flag"
        self.assertTrue(any("different icon" in e for e in schema.validate(report, self.context)))
        report["finalVerdict"]["conclusions"][1]["icon"] = "rocket"
        self.assertTrue(schema.validate(report, self.context))

    def test_verdict_icon_catalog_matches_the_report_and_svg_folder(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "frontend" / "src" / "verdictIcons.ts").read_text(encoding="utf-8")
        self.assertEqual(tuple(re.findall(r'^  "([a-z-]+)":', source, re.M)), schema.VERDICT_ICONS)
        folder = root / "lift_intelligence_verdict_svgs"
        if folder.is_dir():
            self.assertEqual(sorted(f.stem for f in folder.glob("*.svg") if not f.stem.endswith("-gradient")),
                             sorted(schema.VERDICT_ICONS))

    def test_legacy_text_only_verdict_still_validates(self):
        report = narrative()
        report["finalVerdict"] = {"text": report["finalVerdict"]["conclusions"][0]["text"],
                                  "supportingFactIds": report["finalVerdict"]["supportingFactIds"]}
        self.assertEqual(schema.validate(report, self.context), [])
        verdict = schema.normalize(report)["finalVerdict"]
        self.assertEqual(verdict["conclusions"], [{"icon": None, "title": None, "text": report["finalVerdict"]["text"]}])

    def test_rejects_repeat_claim_and_missing_cardio(self):
        report = narrative()
        report["finalVerdict"]["conclusions"] = [report["executive"]["analysis"]["text"]]
        report["cardiovascular"] = insight("The pulse rose throughout the workout.", "cardio.session")
        errors = schema.validate(report, self.context)
        self.assertTrue(any("repeats commentary" in item for item in errors))
        self.assertTrue(any("requires cardiovascular facts" in item for item in errors))


@unittest.skipIf(graph is None, "requires requirements-agent.txt")
class GraphTest(unittest.TestCase):
    def test_retries_bad_output_and_returns_validated_analysis(self):
        context = metrics.build(*sample.synthetic())
        report = narrative()
        broken = deepcopy(report)
        broken["exercises"].pop()
        answers = iter([broken, report])
        payloads = []

        def analyze(_instructions, payload):
            payloads.append(payload)
            return next(answers), {"model": "fake"}

        state = graph.run(context, analyze)
        self.assertEqual(len(payloads), 2)
        self.assertIn("Correct these validation errors", payloads[1])
        self.assertIn("session.comparable_workload", json.loads(payloads[0])["facts"])
        self.assertEqual(state["report"], report)
        self.assertEqual(state["meta"], {"model": "fake"})

    def test_falls_back_after_invalid_response_or_unavailable_model(self):
        context = metrics.build(*sample.synthetic())
        for reply, expected in ((mock.Mock(return_value=({}, {})), 3),
                                (mock.Mock(side_effect=PlanUnavailable("limit")), 1)):
            with self.subTest(expected=expected):
                state = graph.run(context, reply)
                self.assertEqual(reply.call_count, expected)
                self.assertIsNone(state["report"])
                self.assertTrue(state["meta"]["fallback"])


@unittest.skipIf(graph is None, "requires requirements-agent.txt")
class RunnerTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        env = mock.patch.dict(os.environ, {"FITNESS_AGENT_SECRETS_DIR": str(root / "secrets")})
        env.start()
        self.addCleanup(env.stop)
        self.runner = runner.Runner(root, private_write, lambda: "k", lambda: "Bearer x",
                                    log=lambda m: None, load_report_auth=lambda: "Bearer upload",
                                    fetch_pulse=lambda wid: None)
        runner.save_settings(since="2026-11-20T00:00:00+00:00", email="me@example.com")
        # The cloud state is a fake in memory: delivery gate, summaries, baselines and catalog.
        self.remote = {}

        def put(auth, wid, status, message=None, base_url=None):
            if self.remote.get(wid) not in ("sent", "uncertain") or status in ("sent", "uncertain"):
                self.remote[wid] = status
            return self.remote[wid]

        get = mock.Mock(side_effect=lambda auth, wid, base_url=None: (
            {"status": self.remote[wid]} if wid in self.remote else None))
        cloud_state = mock.patch.multiple(runner.cloud, get_delivery=get, put_delivery=mock.Mock(side_effect=put),
                                          put_summaries=mock.DEFAULT, put_baseline=mock.DEFAULT,
                                          put_templates=mock.DEFAULT)
        self.cloud = dict(cloud_state.start(), get_delivery=get)
        self.addCleanup(cloud_state.stop)

    def test_pending_skips_old_sent_and_ambiguous_entries(self):
        workout, _, _ = sample.synthetic()
        for status in ("sent", "sending", "uncertain", "analyzed"):
            self.runner.save(status, {"status": status})
        received = [dict(workout, id=name) for name in ("new", "sent", "sending", "uncertain", "analyzed")]
        received += [dict(workout, id="old", start_time="2026-11-01T15:00:00Z")]
        self.assertEqual([w["id"] for w in self.runner.pending(received)], ["new", "analyzed"])

    def test_delivery_outcomes_and_no_automatic_resend(self):
        entry = {"status": "analyzed", "context": metrics.build(*sample.synthetic()),
                 "html": "<p>Legacy full report</p>"}
        notice = {"text": "View Workout Report", "html": "<a>View Workout Report</a>"}
        cases = [(GmailUnavailable("x"), "analyzed", "deferred"), (GmailAmbiguous("x"), "uncertain", "failed"),
                 (CoachError("x"), "analyzed", "failed"), (None, "sent", "sent")]
        for error, status, bucket in cases:
            summary = {"sent": [], "deferred": [], "failed": []}
            with mock.patch.object(runner.cloud, "publish_report", return_value=notice), \
                    mock.patch.object(runner.gmail, "send", side_effect=error, return_value="id") as send:
                self.runner._deliver("w", dict(entry), "me@example.com", summary)
                if status != "analyzed":
                    self.runner._deliver("w", dict(entry), "me@example.com", summary)
                    self.assertEqual(send.call_count, 1)
            self.assertEqual(summary[bucket], ["w"])
            self.assertEqual(self.runner.ledger("w")["status"], status)
            self.runner.ledger_path("w").unlink()
            self.remote.clear()

    def test_manual_run_persists_before_send_and_skips_a_second_invocation(self):
        workout, history, templates = sample.synthetic()
        client = mock.Mock()
        client.workout.return_value = workout
        client.workouts.return_value = [workout, *history]
        client.exercise_templates.return_value = [dict(value, id=key) for key, value in templates.items()]
        client.exercise.side_effect = templates.__getitem__
        messages = []

        def send(message):
            self.assertEqual(self.runner.ledger(workout["id"])["status"], "sending")
            messages.append(BytesParser(policy=policy.default).parsebytes(message.as_bytes()))
            return "gmail-1"

        with mock.patch.object(runner, "HevyClient", return_value=client), \
                mock.patch.object(runner.gmail, "send", side_effect=send), \
                mock.patch.object(runner.cloud, "publish_report", return_value={
                    "text": "View Workout Report: https://report.example/report#signed",
                    "html": '<a href="https://report.example/report#signed">View Workout Report</a>',
                }) as publish:
            first = self.runner.run(workout["id"], deterministic=True)
            second = self.runner.run(workout["id"], deterministic=True)
        self.assertEqual(first["sent"], [workout["id"]])
        self.assertEqual(second["sent"], [])
        self.assertEqual(client.workout.call_count, 1)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["From"].addresses[0].display_name, "Lift Intelligence")
        publish.assert_called_once()
        self.assertEqual(publish.call_args.args[0], "Bearer upload")
        html = messages[0].get_body(("html",)).get_content()
        self.assertIn('href="https://report.example/report#signed">View Workout Report</a>', html)
        self.assertEqual(html.count("<a "), 1)
        self.assertNotIn("Overall Performance Change", html)
        self.assertEqual(list(messages[0].iter_attachments()), [])
        self.assertEqual(self.runner.ledger(workout["id"])["analysis_version"], "8.0")
        self.assertEqual(self.remote[workout["id"]], "sent")
        self.cloud["put_summaries"].assert_called_once()
        self.cloud["put_baseline"].assert_called_once()
        with runner.store.Store(self.runner.data / "fitness.db") as db:
            self.assertEqual(db.delivery(workout["id"])["status"], "sent")
            self.assertEqual(db.delivery(workout["id"])["gmail_message_id"], "gmail-1")
            self.assertEqual(db.counts()["reports"], 1)

    def test_cloud_delivery_blocks_a_second_machine(self):
        entry = {"status": "analyzed", "context": metrics.build(*sample.synthetic())}
        self.remote["w"] = "sent"
        summary = {"sent": [], "deferred": [], "failed": []}
        with mock.patch.object(runner.cloud, "publish_report", return_value={"text": "t", "html": "<a>h</a>"}), \
                mock.patch.object(runner.gmail, "send") as send:
            self.runner._deliver("w", dict(entry), "me@example.com", summary)
        send.assert_not_called()
        self.assertEqual(self.runner.ledger("w")["status"], "sent")

    def test_unreachable_cloud_defers_instead_of_sending(self):
        entry = {"status": "analyzed", "context": metrics.build(*sample.synthetic())}
        summary = {"sent": [], "deferred": [], "failed": []}
        self.cloud["get_delivery"].side_effect = HevyError("offline")
        with mock.patch.object(runner.cloud, "publish_report", return_value={"text": "t", "html": "<a>h</a>"}), \
                mock.patch.object(runner.gmail, "send") as send:
            self.runner._deliver("w", dict(entry), "me@example.com", summary)
        send.assert_not_called()
        self.assertEqual(summary["deferred"], ["w"])

    def test_history_comes_from_sqlite_after_the_first_backfill(self):
        workout, history, templates = sample.synthetic()
        client = mock.Mock()
        client.workouts.return_value = list(history)
        client.exercise_templates.return_value = [dict(value, id=key) for key, value in templates.items()]
        client.exercise.side_effect = templates.__getitem__
        first = [dict(workout, id="first")]
        _, source = next(self.runner.contexts(client, first))
        self.assertTrue(source["history_complete"])
        self.assertEqual(client.workouts.call_count, 1)
        self.assertEqual(client.exercise_templates.call_count, 1)
        # Next session: no full download, the received workout joins the local history.
        second = dict(workout, id="second", start_time="2026-11-27T15:00:00Z", end_time="2026-11-27T16:00:00Z")
        _, source = next(self.runner.contexts(client, [second]))
        self.assertEqual((client.workouts.call_count, client.exercise_templates.call_count), (1, 1))
        self.assertIn("first", {w["id"] for w in source["history"]})
        self.assertIn("second", {w["id"] for w in source["history"]})
        self.assertTrue(source["history_complete"])
        self.runner.close()

    def test_dry_run_renders_shared_report_without_sending_or_recording(self):
        workout, history, templates = sample.synthetic()
        source = mock.Mock()
        source.workout.return_value = workout
        source.workouts.return_value = [workout, *history]
        source.exercise_templates.return_value = [dict(value, id=key) for key, value in templates.items()]
        preview_dir = self.runner.data / "previews"
        with mock.patch.object(runner, "HevyClient", return_value=source), \
                mock.patch.object(runner.presentation, "render_preview", return_value="<html>Lift Intelligence</html>") as render, \
                mock.patch.object(runner.cloud, "publish_report") as publish, \
                mock.patch.object(runner.gmail, "send") as send:
            result = self.runner.run(workout["id"], dry_run=True, preview_dir=preview_dir, deterministic=True)

        self.assertEqual(result["analyzed"], [workout["id"]])
        self.assertEqual((preview_dir / f"{workout['id']}.html").read_text(), "<html>Lift Intelligence</html>")
        self.assertEqual(render.call_args.args[2]["workout"]["id"], workout["id"])
        self.assertFalse(self.runner.ledger_path(workout["id"]).exists())
        publish.assert_not_called()
        send.assert_not_called()

    def test_optional_sources_and_persisted_enrichment(self):
        workout, history, templates = sample.synthetic()
        data = {"id": workout["id"], "start": workout["start_time"], "end": workout["end_time"],
                "biometrics": {"average_heart_rate": 132}, "exercises": []}
        workout["enrichment"] = data
        client = mock.Mock()
        client.workouts.side_effect = HevyError("history down")
        client.exercise.side_effect = templates.__getitem__
        _, source = next(self.runner.contexts(client, [workout]))
        result = metrics.build(workout, **source)
        self.assertIsNone(result["summary"]["percent"])
        self.assertEqual(result["cardiovascular"]["device_average"], 132)
        self.assertEqual(self.runner.enrichment(workout["id"], {}), data)


    def test_pulse_is_fetched_once_when_missing(self):
        workout = sample.synthetic()[0]
        pulse = {"id": workout["id"], "biometrics": {"heart_rate_samples": [{"bpm": 120}]}, "exercises": []}
        calls = []
        self.runner.fetch_pulse = lambda wid: calls.append(wid) or pulse
        self.assertEqual(self.runner.enrichment(workout["id"], {}), pulse)
        self.assertEqual(self.runner.enrichment(workout["id"], {}), pulse)
        self.assertEqual(calls, [workout["id"]])
        self.assertEqual(self.runner.db.heart_rate(workout["id"]), pulse)

    def test_order_only_capture_is_upgraded_with_pulse(self):
        workout = sample.synthetic()[0]
        self.runner.db.put_heart_rate({"id": workout["id"], "biometrics": {}, "exercises": []})
        pulse = {"id": workout["id"], "biometrics": {"heart_rate_samples": [{"bpm": 120}]}, "exercises": []}
        self.runner.fetch_pulse = lambda wid: pulse
        self.assertEqual(self.runner.enrichment(workout["id"], {}), pulse)

    def test_pulse_failure_keeps_the_report_going(self):
        workout = sample.synthetic()[0]
        order = {"id": workout["id"], "biometrics": {}, "exercises": []}
        self.runner.db.put_heart_rate(order)

        def fail(wid):
            raise HevyError("ya no es el último")
        self.runner.fetch_pulse = fail
        self.assertEqual(self.runner.enrichment(workout["id"], {}), order)


if __name__ == "__main__":
    unittest.main()
