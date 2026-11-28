from unittest import TestCase

from fitness_agent.coach import metrics, sample, web_report


class WebReportTest(TestCase):
    def test_reconciles_with_synthetic_deterministic_analytics(self):
        context = metrics.build(*sample.synthetic())
        report = web_report.adapt(context)
        summary = context["summary"]
        self.assertEqual(report["performance"]["matchedSets"], summary["sets_matched"])
        self.assertEqual(report["workingSets"], summary["working_sets"])
        self.assertEqual(report["repetitions"], summary["repetitions"])
        self.assertAlmostEqual(report["volumeLbReps"], summary["volume"])

    def test_missing_history_and_biometrics_have_no_fabricated_data(self):
        workout, _, templates = sample.synthetic()
        report = web_report.adapt(metrics.build(workout, [], templates))
        self.assertNotIn("hypertrophy", report)
        self.assertIsNone(report["cardio"])
        self.assertIsNone(report["progression"])
        self.assertIsNone(report["performance"]["changePct"])
        self.assertIn("history is incomplete", report["performance"]["referenceNote"])
        self.assertTrue(all(row["comparison"] == "unmatched" and row["previousReps"] is None
                            for exercise in report["exercises"] for row in exercise["sets"]))

    def test_changed_loads_remain_unscored_and_zero_unmatched_volume_is_kept(self):
        workout, history, templates = sample.synthetic()
        workout["exercises"] = [workout["exercises"][0]]
        history[0]["exercises"] = [history[0]["exercises"][0]]
        workout["exercises"][0]["sets"] = workout["exercises"][0]["sets"][:3]
        report = web_report.adapt(metrics.build(workout, history, templates))
        self.assertEqual(report["progression"]["volumeCurrentUnmatched"], 0)
        self.assertEqual(report["performance"]["matchedSets"], 2)
        workout["exercises"][0]["sets"][1]["weight_kg"] = 50
        report = web_report.adapt(metrics.build(workout, history, templates))
        row = report["exercises"][0]["sets"][0]
        self.assertEqual(row["comparison"], "incompatible")
        self.assertEqual(row["previousLoadLabel"], "99.21 lb")
        self.assertIsNone(report["exercises"][0]["changePct"])
        self.assertGreater(report["progression"]["volumeCurrentUnmatched"], 0)
