from pathlib import Path
import tempfile
import unittest

from fitness_agent.coach import memory
from fitness_agent.store import Store


def stored(wid, start, percent, report=None):
    context = {"analysis_version": "8.0", "workout": {"id": wid, "start": start, "fingerprint": wid},
               "summary": {"percent": percent, "classes": {"improved": 1}, "working_sets": 10},
               "exercises": [{"title": "Leg Curl", "percent": percent}], "facts": {}}
    return context, report


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = Store(Path(self.folder.name) / "fitness.db")
        for index, day in enumerate(("01", "08", "15", "22")):
            start = f"2026-11-{day}T10:00:00+00:00"
            wid = f"w{index}"
            self.db.put_workout({"id": wid, "title": "B", "routine_id": "r-b", "start_time": start,
                                 "end_time": start, "exercises": []}, "hevy")
            report = {"executive": {"headline": f"Headline {index}"},
                      "finalVerdict": {"conclusions": [{"title": "Real progress."}]},
                      "opportunities": [{"title": "Watch the curl"}]} if index == 2 else None
            context, report = stored(wid, start, index * 1.25, report)
            self.db.add_report(wid, context, report, routine_id="r-b")

    def tearDown(self):
        self.db.close()
        self.folder.cleanup()

    def test_attaches_only_earlier_reports_newest_first(self):
        context = {"workout": {"start": "2026-11-22T10:00:00+00:00"}, "facts": {}}
        memory.attach(context, self.db, "r-b")
        fact = context["facts"][memory.FACT_ID]
        self.assertEqual([r["date"] for r in fact["reports"]], ["2026-11-15", "2026-11-08", "2026-11-01"])
        newest = fact["reports"][0]
        self.assertEqual((newest["headline"], newest["verdict"], newest["opportunities"]),
                         ("Headline 2", ["Real progress."], ["Watch the curl"]))
        self.assertNotIn("headline", fact["reports"][1])
        self.assertEqual(newest["exercises"], [{"exercise": "Leg Curl", "change_pct": 2.5}])

    def test_no_fact_without_earlier_reports_or_routine(self):
        for start, routine in (("2026-11-01T10:00:00+00:00", "r-b"), ("2026-11-22T10:00:00+00:00", None)):
            context = {"workout": {"start": start}, "facts": {}}
            memory.attach(context, self.db, routine)
            self.assertNotIn(memory.FACT_ID, context["facts"])


if __name__ == "__main__":
    unittest.main()
