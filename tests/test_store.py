import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from fitness_agent.hevy import NotFound, RateLimited
from fitness_agent.store import Store, backfill, fetch_captures, import_local, rebuild_reports


def workout(wid, start, routine="r-b", reps=8):
    return {"id": wid, "title": "B - Lower", "routine_id": routine, "start_time": start,
            "end_time": start.replace("T10", "T11"), "updated_at": start,
            "exercises": [{"exercise_template_id": "t1", "sets": [{"type": "normal", "reps": reps}]}]}


def context(wid, version="8.0", fingerprint="f1"):
    return {"analysis_version": version, "workout": {"id": wid, "fingerprint": fingerprint}, "facts": {}}


class FakeHevy:
    def __init__(self, history, templates):
        self.history, self.catalog = history, templates

    def workouts(self):
        return self.history

    def exercise_templates(self):
        return self.catalog


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "data" / "fitness.db"
        self.store = Store(self.path)

    def tearDown(self):
        self.store.close()
        self.folder.cleanup()

    def test_private_file_and_schema_reopen(self):
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.counts()["workouts"], 0)

    def test_put_workout_is_idempotent_and_tracks_edits(self):
        item = workout("A-1", "2026-11-01T10:00:00Z")
        self.assertEqual(self.store.put_workout(item, "hevy"), "added")
        self.assertEqual(self.store.put_workout(item, "webhook"), "unchanged")
        self.assertEqual(self.store.put_workout(workout("A-1", "2026-11-01T10:00:00Z", reps=9), "webhook"), "updated")
        self.assertEqual(self.store.workout("a-1")["exercises"][0]["sets"][0]["reps"], 9)

    def test_workouts_filter_by_routine_and_date_in_order(self):
        for wid, start, routine in (("c", "2026-11-03T10:00:00Z", "r-b"), ("a", "2026-11-01T10:00:00Z", "r-b"),
                                    ("b", "2026-11-02T10:00:00Z", "r-d")):
            self.store.put_workout(workout(wid, start, routine), "hevy")
        self.assertEqual([w["id"] for w in self.store.workouts()], ["a", "b", "c"])
        self.assertEqual([w["id"] for w in self.store.workouts("r-b", before="2026-11-03")], ["a"])

    def test_backfill_marks_missing_as_deleted_and_loads_catalog(self):
        self.store.put_workout(workout("gone", "2026-10-01T10:00:00Z"), "webhook")
        result = backfill(self.store, FakeHevy([workout("A", "2026-11-01T10:00:00Z")], [{"id": "t1", "title": "Curl"}]),
                          log=lambda _: None)
        self.assertEqual((result["added"], result["deleted"], result["templates"]), (1, 1, 1))
        self.assertIsNone(self.store.workout("gone"))
        self.assertEqual(self.store.counts()["deleted_workouts"], 1)
        self.assertIn("t1", self.store.templates())

    def test_reports_are_versioned_without_duplicates(self):
        self.store.put_workout(workout("A", "2026-11-01T10:00:00Z"), "hevy")
        self.assertEqual(self.store.add_report("A", context("a"), {"x": 1}, routine_id="r-b"), 1)
        self.assertEqual(self.store.add_report("A", context("a"), {"x": 1}, routine_id="r-b"), 1)
        self.assertEqual(self.store.add_report("A", context("a", fingerprint="f2"), {"x": 2}, routine_id="r-b"), 2)
        latest = self.store.reports("r-b")
        self.assertEqual([(r["workout_id"], r["revision"], r["report"]) for r in latest], [("a", 2, {"x": 2})])

    def test_previous_reports_of_a_routine_newest_first(self):
        for wid, start in (("a", "2026-11-01T10:00:00Z"), ("b", "2026-11-08T10:00:00Z"), ("c", "2026-11-15T10:00:00Z")):
            self.store.put_workout(workout(wid, start), "hevy")
            self.store.add_report(wid, context(wid), {"id": wid}, routine_id="r-b")
        previous = self.store.reports("r-b", before="2026-11-15T10:00:00Z", limit=5)
        self.assertEqual([r["workout_id"] for r in previous], ["b", "a"])

    def test_delivery_keeps_message_id(self):
        self.store.set_delivery("A", "sent", gmail_message_id="m1")
        self.store.set_delivery("A", "sent")
        self.assertEqual(self.store.delivery("a")["gmail_message_id"], "m1")
        with self.assertRaises(ValueError):
            self.store.set_delivery("A", "lost")

    def test_import_local_files(self):
        data = Path(self.folder.name) / "data"
        (data / "heart-rate").mkdir(parents=True)
        (data / "coach").mkdir()
        item = workout("A", "2026-11-01T10:00:00Z")
        (data / "cloud-workouts.json").write_text(json.dumps({"workouts": {"a": item}}))
        (data / "heart-rate" / "a.json").write_text(json.dumps({"id": "A", "biometrics": {}}))
        (data / "coach" / "a.json").write_text(json.dumps({"status": "sent", "context": context("A"),
                                                           "report": {"x": 1}, "gmail_message_id": "m1"}))
        (data / "coach" / "llm-input.json").write_text(json.dumps({"facts": {}}))
        summary = import_local(self.store, data)
        self.assertEqual((summary["workouts"], summary["heart_rate"], summary["reports"], summary["deliveries"]),
                         (1, 1, 1, 1))
        self.assertEqual(self.store.reports("r-b")[0]["report"], {"x": 1})
        self.assertEqual(self.store.delivery("A")["status"], "sent")
        again = import_local(self.store, data)
        self.assertEqual(again["workouts"], 0)
        self.assertEqual(self.store.counts()["reports"], 1)


if __name__ == "__main__":
    unittest.main()


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "fitness.db")
        for wid, start in (("a", "2026-01-01T10:00:00+00:00"), ("b", "2026-01-02T10:00:00+00:00"),
                           ("c", "2026-01-03T10:00:00+00:00")):
            self.store.put_workout(workout(wid, start), "hevy")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_capture_never_replaces_one_with_heart_rate(self):
        self.store.put_heart_rate({"id": "A", "biometrics": {"heart_rate_samples": [1]}})
        self.assertFalse(self.store.add_capture({"id": "a", "biometrics": {}}))
        self.assertEqual(self.store.heart_rate("a")["biometrics"]["heart_rate_samples"], [1])
        self.assertEqual(self.store.without_capture(), ["c", "b"])

    def test_fetch_stops_on_rate_limit_and_resumes(self):
        pauses, calls = [], []

        def fetch(wid):
            calls.append(wid)
            if wid == "b":
                raise RateLimited("429")
            return {"id": wid}

        result = fetch_captures(self.store, fetch, sleep=pauses.append, log=lambda _: None)
        self.assertEqual((result["saved"], calls, pauses), (1, ["c", "b"], [3.0]))
        self.assertTrue(result["stopped"])
        result = fetch_captures(self.store, lambda wid: {"id": wid}, sleep=lambda _: None, log=lambda _: None)
        self.assertEqual(result["saved"], 2)
        self.assertEqual(self.store.without_capture(), [])

    def test_fetch_skips_private_workouts(self):
        def fetch(wid):
            if wid == "c":
                raise NotFound("no")
            return {"id": wid}
        result = fetch_captures(self.store, fetch, sleep=lambda _: None, log=lambda _: None)
        self.assertEqual((result["saved"], result["missing"]), (2, ["c"]))

    def test_rebuild_reports_keeps_model_reports(self):
        self.store.add_report("b", context("b"), {"executive": {"headline": "x"}}, routine_id="r-b")

        def build(item, history, templates, snapshot, **_):
            return context(item["id"])

        result = rebuild_reports(self.store, build, log=lambda _: None)
        self.assertEqual(result["saved"], 2)
        self.assertEqual([r["report"] for r in self.store.reports("r-b")], [None, {"executive": {"headline": "x"}}, None])

    def test_rebuild_updates_deterministic_context_in_place(self):
        order = {"value": 1}

        def build(item, history, templates, snapshot, **_):
            return dict(context(item["id"]), order=order["value"])

        rebuild_reports(self.store, build, log=lambda _: None)
        order["value"] = 2
        result = rebuild_reports(self.store, build, log=lambda _: None)
        self.assertEqual((result["saved"], result["updated"]), (0, 3))
        self.assertEqual([r["revision"] for r in self.store.reports("r-b")], [1, 1, 1])
        self.assertEqual({r["context"]["order"] for r in self.store.reports("r-b")}, {2})
        self.assertEqual(rebuild_reports(self.store, build, log=lambda _: None)["unchanged"], 3)


class DeletedWorkoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "fitness.db")
        self.item = workout("gone", "2026-11-13T22:52:17+00:00", routine=None)
        self.store.put_workout(self.item, "webhook")
        self.store.mark_deleted({"gone"})

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_stale_webhook_does_not_revive_a_deleted_workout(self):
        self.assertEqual(self.store.put_workout(self.item, "webhook"), "unchanged")
        self.assertEqual(self.store.workouts(), [])

    def test_official_api_can_restore_it(self):
        self.assertEqual(self.store.put_workout(self.item, "hevy"), "updated")
        self.assertEqual(len(self.store.workouts()), 1)

