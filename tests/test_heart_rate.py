from datetime import datetime, timedelta, timezone
import json
import re
import unittest

from fitness_agent.heart_rate import chart_model, render_fragment, render_page


START = datetime(2026, 11, 23, 18, 0, tzinfo=timezone.utc)
END = START + timedelta(minutes=20)


def at(seconds):
    return START + timedelta(seconds=seconds)


def sample(seconds, bpm):
    return {"bpm": bpm, "timestamp_ms": int(at(seconds).timestamp() * 1000)}


BIOMETRICS = {
    "total_calories": 120,
    "average_heart_rate": 131,
    # Desordenadas como llegan de Hevy, con una separación de 300 s entre 200 y 500.
    "heart_rate_samples": [sample(500, 140), sample(10, 120), sample(200, 150), sample(900, 115)],
}
EXERCISES = [
    {"title": "Hip Thrust (Machine)", "thumbnail_url": "https://example.test/hip.jpg", "set_ends": [at(150), at(400)]},
    {"title": "Leg Extension (Machine)", "thumbnail_url": None, "set_ends": [at(700), at(1000)]},
]


class ChartModelTest(unittest.TestCase):
    def test_keeps_every_sample_in_one_continuous_series(self):
        model = chart_model(BIOMETRICS, START, END, EXERCISES)
        self.assertEqual(model["samples"], [[10, 120], [200, 150], [500, 140], [900, 115]])
        self.assertEqual(model["duration"], 1200)
        self.assertNotIn("gap", json.dumps(model))

    def test_accepts_apple_health_sample_timestamps_with_offsets(self):
        biometrics = dict(BIOMETRICS, heart_rate_samples=[
            {"timestamp": "2026-11-23T18:03:20Z", "bpm": 150},
            {"timestamp": "2026-11-23T12:00:10.125-06:00", "bpm": 120},
        ])
        model = chart_model(biometrics, START, END, [])
        self.assertEqual(model["samples"], [[10.125, 120], [200, 150]])

    def test_exercise_spans_run_from_previous_last_set_to_own_last_set(self):
        model = chart_model(BIOMETRICS, START, END, EXERCISES)
        self.assertEqual([(e["title"], e["start"], e["end"]) for e in model["exercises"]],
                         [("Hip Thrust (Machine)", 0, 400), ("Leg Extension (Machine)", 400, 1000)])
        self.assertEqual(model["exercises"][1]["thumbnail"], None)

    def test_summary_uses_hevy_average_and_sample_extremes(self):
        summary = chart_model(BIOMETRICS, START, END, EXERCISES)["summary"]
        self.assertEqual(summary, {"average": 131, "calories": 120, "min": 115, "max": 150})
        without_average = dict(BIOMETRICS, average_heart_rate=None, total_calories=None)
        summary = chart_model(without_average, START, END, [])["summary"]
        self.assertEqual((summary["average"], summary["calories"]), (131, None))

    def test_rejects_data_that_cannot_be_drawn(self):
        cases = [
            (dict(BIOMETRICS, heart_rate_samples=[]), START, END, EXERCISES),
            (dict(BIOMETRICS, heart_rate_samples=[sample(-5, 120)]), START, END, EXERCISES),
            (BIOMETRICS, END, START, EXERCISES),
            (BIOMETRICS, START, END, [{"title": "Sin series", "set_ends": []}]),
            (BIOMETRICS, START, END, [{"title": "Tarde", "set_ends": [at(1300)]}]),
        ]
        for args in cases:
            with self.subTest(args=args[3:]), self.assertRaises(ValueError):
                chart_model(*args)


class RenderTest(unittest.TestCase):
    def test_fragment_embeds_model_without_closing_the_script(self):
        exercises = [dict(EXERCISES[0], title="</script><b>x")]
        html = render_fragment(chart_model(BIOMETRICS, START, END, exercises), element_id="hr-test")
        self.assertNotIn("</script><b>", html)
        self.assertNotIn("__ID__", html)
        self.assertNotIn("__DATA__", html)
        self.assertIn('id="hr-test"', html)
        data = re.search(r"const model = (.*);\n", html).group(1)
        self.assertEqual(json.loads(data)["exercises"][0]["title"], "</script><b>x")

    def test_page_escapes_title(self):
        html = render_page(chart_model(BIOMETRICS, START, END, EXERCISES), "B & <Lower>")
        self.assertIn("<title>B &amp; &lt;Lower&gt;</title>", html)
        self.assertTrue(html.startswith("<!doctype html>"))


if __name__ == "__main__":
    unittest.main()
