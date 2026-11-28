"""Deterministic analytics edge cases with synthetic data."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from math import sqrt
import unittest

from fitness_agent.coach import cardiovascular, metrics
from fitness_agent.coach.private import CoachError
from fitness_agent.coach.sample import synthetic


START = datetime(2026, 11, 25, 15, tzinfo=timezone.utc)


def at(second):
    return (START + timedelta(seconds=second)).isoformat()


def sample(second, bpm):
    return {"timestamp_ms": (START.timestamp() + second) * 1000, "bpm": bpm}


def logged(load, reps, **extra):
    return {"type": "normal", "weight_kg": load, "reps": reps, **extra}


class PerformanceTest(unittest.TestCase):
    def test_load_conversion_and_aggregate(self):
        self.assertEqual(metrics.kg_to_lb(0.45359237), 1)
        self.assertEqual(metrics.kg_to_lb(45.359237), 100)
        self.assertAlmostEqual(metrics.overall_change([2, 1, None, None]), (sqrt(2) - 1) * 100)
        self.assertIsNone(metrics.overall_change([1.2, 1, None, None, None]))
        self.assertIsNone(metrics.overall_change([1, None]))
        self.assertIsNone(metrics.overall_change([0, -1, float("nan")]))
        self.assertEqual(metrics.performance_text(-0.001), "0.0%")
        self.assertEqual(metrics.axis_limit([-161, 170]), 170)

    def test_excludes_warmups_and_matches_repetitions_one_to_one(self):
        current, old, templates = synthetic()
        ordered = current["exercises"][0]["sets"]
        for index, item in enumerate(ordered):
            item["index"] = index
        ordered.append(dict(ordered[1]))  # repeated official set index
        payload = metrics.build(current, old, templates)
        summary, rows = payload["summary"], payload["exercises"][0]["rows"]
        self.assertEqual(summary["working_sets"], 6)
        self.assertEqual(summary["sets_matched"], 4)
        self.assertEqual(payload["workout"]["duration"], 2712)
        self.assertEqual(summary["repetitions"], 79)
        self.assertEqual(summary["rep_range"], [9, 18])
        self.assertEqual([row["delta"] for row in rows], [2, 2, None])
        self.assertEqual([row["outcome"] for row in rows], ["matched", "matched", "no_match"])
        self.assertIsNone(rows[-1]["previous"])
        self.assertIsNone(payload["exercises"][2]["percent"])
        self.assertEqual(summary["muscles"], {"quadriceps": 3, "hamstrings": 2, "calves": 1})
        self.assertAlmostEqual(summary["volume"], metrics.kg_to_lb(45 * 25 + 40 * 16 + 32 * 9 + 30 * 11 + 52 * 18))
        self.assertAlmostEqual(summary["workload"]["matched"] + summary["workload"]["unmatched"], summary["volume"])
        self.assertLess(payload["exercises"][1]["percent"], 0)

    def test_comparison_uses_one_previous_session_for_the_same_routine(self):
        current, history, templates = synthetic()
        current["routine_id"] = history[0]["routine_id"] = "lower"
        latest = deepcopy(history[0])
        latest.update(id="latest-lower", start_time="2026-11-21T15:00:00Z", end_time="2026-11-21T16:00:00Z")
        latest["exercises"] = latest["exercises"][1:]
        unrelated = dict(history[0], id="latest-upper", routine_id="upper",
                         start_time="2026-11-23T15:00:00Z", end_time="2026-11-23T16:00:00Z")
        report = metrics.build(current, [*history, unrelated, latest], templates)
        self.assertEqual(report["comparison"]["session_ids"], ["latest-lower"])
        self.assertIsNone(report["exercises"][0]["previous_workout"])
        self.assertIsNone(report["exercises"][0]["percent"])
        self.assertEqual(report["exercises"][1]["previous_workout"], "latest-lower")
        self.assertEqual(report["summary"]["sets_matched"], 2)

    def test_muscle_radar_uses_dated_history_without_the_current_workout(self):
        current, history, templates = synthetic()
        recent = history[0]
        older = dict(recent, id="older", start_time="2026-09-14T15:00:00Z", end_time="2026-09-14T16:00:00Z")
        remote = dict(recent, id="remote", start_time="2024-09-14T15:00:00Z", end_time="2024-09-14T16:00:00Z")
        future = dict(recent, id="future", start_time="2026-12-14T15:00:00Z", end_time="2026-12-14T16:00:00Z")
        partial = dict(recent, id="partial", partial_exercise_history=True)
        radar = metrics.build(current, [current, recent, recent, older, remote, future, partial],
                              templates)["muscle_radar"]
        self.assertEqual([period["id"] for period in radar["periods"]], ["30d", "3m", "1y", "all"])
        by_id = {period["id"]: period for period in radar["periods"]}
        self.assertEqual(radar["axes"], ["back", "chest", "core", "shoulders", "arms", "legs"])
        # current workout + `recent` (duplicates collapse); `older` falls in the 3-month window
        self.assertEqual(by_id["30d"]["current"]["workouts"], 2)
        self.assertEqual(by_id["30d"]["previous"]["workouts"], 0)
        self.assertEqual(by_id["3m"]["current"]["workouts"], 3)
        self.assertEqual(by_id["all"]["current"]["workouts"], 4)
        self.assertIsNone(by_id["all"]["previous"])
        self.assertTrue(all(period["insight"] for period in radar["periods"]))
        empty = metrics.build(current, [], templates)["muscle_radar"]
        self.assertEqual(empty["periods"][0]["previous"]["workouts"], 0)

    def test_changed_load_tradeoffs_are_distinct_from_matched_progression(self):
        current, old, templates = synthetic()
        current["exercises"][0]["sets"] = [logged(45.00001, 11), logged(46, 6), logged(45, 16)]
        old[0]["exercises"][0]["sets"] = [logged(45, 11), logged(45, 12), logged(45, 16), logged(45, 8)]
        payload = metrics.build(current, old, templates)
        exercise = payload["exercises"][0]
        self.assertEqual([row["outcome"] for row in exercise["rows"]], ["progression", "trade_off", "matched"])
        self.assertEqual(len(exercise["previous_only"]), 1)
        self.assertEqual(exercise["rows"][2]["delta"], 0)
        self.assertIsNone(exercise["percent"])
        self.assertIsNone(payload["summary"]["percent"])

    def test_identity_uses_set_class_equipment_and_side(self):
        current, old, templates = synthetic()
        sets = [logged(45, 12, side="left", index=0), logged(45, 12, side="right", index=0),
                logged(45, 9, side="left", index=1), dict(logged(45, 8, side="right", index=1), type="dropset")]
        current["exercises"][0]["sets"] = sets
        old[0]["exercises"][0]["sets"] = list(reversed(deepcopy(sets)))
        payload = metrics.build(current, old, templates)
        self.assertEqual(payload["exercises"][0]["percent"], 0)
        self.assertEqual(len(payload["exercises"][0]["rows"]), 4)
        self.assertEqual(payload["exercises"][0]["sets"][0]["volume"], 45 / 0.45359237 * 12)
        old[0]["exercises"][0]["equipment"] = "smith_machine"
        self.assertIsNone(metrics.build(current, old, templates)["exercises"][0]["percent"])

    def test_assistance_bodyweight_and_zero_repetitions(self):
        current, old, templates = synthetic()
        current["exercises"][0]["sets"] = [logged(20, 8), logged(20, 0)]
        old[0]["exercises"][0]["sets"] = [logged(25, 8), logged(20, 4)]
        templates["a"]["type"] = "bodyweight_assisted"
        templates["b"]["type"] = "bodyweight_weighted"
        current["exercises"][1]["sets"] = [logged(5, 10), logged(None, 15)]
        result = metrics.build(current, old, templates)
        assisted, added = result["exercises"][:2]
        self.assertEqual(assisted["rows"][0]["outcome"], "progression")
        self.assertEqual(assisted["rows"][1]["delta"], -4)
        self.assertEqual(sum(x["volume"] for x in assisted["sets"]), 0)
        self.assertAlmostEqual(sum(x["volume"] for x in added["sets"]), metrics.kg_to_lb(50))

    def test_requires_complete_history_and_strict_record_improvement(self):
        current, old, templates = synthetic()
        self.assertFalse(metrics.build(current, old, templates)["exercises"][0]["records"])
        records = metrics.build(current, [*old, *old], templates, history_complete=True)["exercises"][0]["records"]
        self.assertEqual([(x["label"], x["reps"]) for x in records], [("Most reps at this load", 13)])
        incomplete = deepcopy(old)
        incomplete[0]["exercises"][0]["sets"][1]["reps"] = None
        self.assertFalse(metrics.build(current, incomplete, templates, history_complete=True)["exercises"][0]["records"])
        current["exercises"][0]["sets"] = deepcopy(old[0]["exercises"][0]["sets"])
        self.assertFalse(metrics.build(current, old, templates, history_complete=True)["exercises"][0]["records"])

    def test_does_not_infer_a_trend_from_one_observation(self):
        current, old, templates = synthetic()
        payload = metrics.build(current, old, templates)
        self.assertNotIn("consecutive_declines", payload["exercises"][1]["historical"])
        for day, reps in ((10, (11, 13)), (3, (12, 14))):
            before = deepcopy(old[0])
            before.update(id=f"previous-{day}", start_time=f"2026-11-{day:02}T15:00:00Z",
                          end_time=f"2026-11-{day:02}T15:45:00Z")
            before["exercises"][1]["sets"] = [logged(32, reps[0]), logged(30, reps[1])]
            old.append(before)
        history = metrics.build(current, old, templates)["exercises"][1]["historical"]
        self.assertTrue(history["consecutive_declines"])
        self.assertEqual(history["observed_reps_range"], [22, 26])

    def test_rejects_metrics_that_do_not_reconcile(self):
        payload = metrics.build(*synthetic())
        payload["summary"]["working_sets"] += 1
        with self.assertRaises(CoachError):
            metrics.validate(payload)


class CardioTest(unittest.TestCase):
    def setUp(self):
        self.workout = {"id": "synthetic-cardio", "start_time": at(0), "end_time": at(200)}
        self.exercises = [{"template_id": "b", "id": "exercise-1", "title": "Second"},
                          {"template_id": "a", "id": "exercise-2", "title": "First"}]
        self.enrichment = {"id": self.workout["id"], "start": at(0), "end": at(200),
                           "biometrics": {"average_heart_rate": 135, "total_calories": 100},
                           "exercises": [{"template_id": "b", "title": "Second", "completed_at": [at(180), at(120)]},
                                         {"template_id": "a", "title": "First", "completed_at": [at(30), at(80)]}]}
        self.end = START + timedelta(seconds=200)

    def run_cardio(self, points, minimum=1):
        self.enrichment["biometrics"]["heart_rate_samples"] = points
        return cardiovascular.analyze(self.enrichment, self.workout, self.exercises, START, self.end,
                                      minimum=minimum)

    def test_irregular_sampling_conflicts_and_midpoint_with_no_chart_changes(self):
        data, order = self.run_cardio([sample(200, 160), sample(100, 140), sample(0, 120), sample(10, 128),
                                      sample(10, 128), sample(11, 120), sample(11, 130), sample(201, 150),
                                      sample(12, 500)])
        self.assertEqual(order, {"exercise-2": 0, "exercise-1": 1})
        self.assertEqual(data["elapsed_samples"], [(0, 120), (10, 128), (100, 140), (200, 160)])
        self.assertEqual((data["average"], data["sample_average"]), (135, 137))
        self.assertEqual((data["timestamp_conflicts"], data["rejected_samples"], data["gap_count"]), (1, 2, 2))
        self.assertEqual(data["max_gap"], 100)
        self.assertEqual(data["covered_intervals"], 0.05)
        self.assertEqual([w["end"] for w in data["windows"]], [100, 200])
        self.assertEqual([(w["count"], w["mean"]) for w in data["windows"]], [(2, 124), (2, 150)])
        self.assertEqual([x["end"] for x in data["model"]["exercises"]], [80, 180])
        self.assertNotIn("gap_seconds", data["model"])
        cardiovascular.validate(data, 200)

    def test_interleaved_or_sparse_exercises_omit_estimated_windows(self):
        self.enrichment["exercises"][1]["completed_at"].append(at(150))
        points = [sample(0, 125), sample(120, 130), sample(200, 142)]
        data, order = self.run_cardio(points)
        self.assertEqual(order, {})
        self.assertFalse(data["windows"])
        self.assertEqual(len(data["model"]["samples"]), 3)
        self.enrichment["exercises"][1]["completed_at"].pop()
        data, order = self.run_cardio(points, minimum=8)
        self.assertFalse(data["windows"])
        self.assertTrue(order)

    def test_missing_and_stale_snapshots_omit_cardio(self):
        self.assertEqual(cardiovascular.analyze(None, self.workout, self.exercises, START, self.end), (None, {}))
        self.enrichment["end"] = at(195)
        self.assertEqual(self.run_cardio([sample(10, 120)]), (None, {}))


if __name__ == "__main__":
    unittest.main()
