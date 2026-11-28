import unittest

from fitness_agent.coach import cardiovascular


def workout(*template_ids):
    return {"id": "w1", "start_time": "2026-11-23T18:00:00Z", "end_time": "2026-11-23T19:00:00Z"}, [
        {"id": f"exercise-{i + 1}", "template_id": t} for i, t in enumerate(template_ids)]


class ExecutionOrderTest(unittest.TestCase):
    def snapshot(self, times):
        return {"id": "W1", "start": "2026-11-23T18:00:00+00:00", "end": "2026-11-23T19:00:00+00:00",
                "exercises": [{"template_id": t, "completed_at": c} for t, c in times]}

    def test_uses_completion_times_not_routine_index(self):
        meta, exercises = workout("a", "b", "c")  # routine order a, b, c
        snap = self.snapshot([("a", ["2026-11-23T18:40:00Z"]), ("b", ["2026-11-23T18:20:00Z"]),
                              ("c", ["2026-11-23T18:05:00Z", "2026-11-23T18:10:00Z"])])
        self.assertEqual(cardiovascular.execution_order(snap, meta, exercises),
                         {"exercise-3": 1, "exercise-2": 2, "exercise-1": 3})

    def test_missing_or_foreign_capture_gives_no_positions(self):
        meta, exercises = workout("a", "b")
        self.assertEqual(cardiovascular.execution_order(None, meta, exercises), {})
        partial = self.snapshot([("a", ["2026-11-23T18:05:00Z"])])
        self.assertEqual(cardiovascular.execution_order(partial, meta, exercises), {})
        other = dict(self.snapshot([("a", ["2026-11-23T18:05:00Z"]), ("b", ["2026-11-23T18:15:00Z"])]), id="w2")
        self.assertEqual(cardiovascular.execution_order(other, meta, exercises), {})

    def test_entries_after_the_session_order_only_when_allowed(self):
        meta, exercises = workout("a", "b")
        snap = self.snapshot([("a", ["2026-11-24T16:00:43Z"]), ("b", ["2026-11-24T16:00:24Z"])])
        self.assertEqual(cardiovascular.execution_order(snap, meta, exercises), {})
        self.assertEqual(cardiovascular.execution_order(snap, meta, exercises, within_session=False),
                         {"exercise-2": 1, "exercise-1": 2})

    def test_supersets_and_alternated_exercises_are_ordered_by_first_set(self):
        meta, exercises = workout("a", "b", "c")
        # a and b alternate as a superset; c comes after.
        snap = self.snapshot([("a", ["2026-11-23T18:01:00Z", "2026-11-23T18:05:00Z"]),
                              ("b", ["2026-11-23T18:03:00Z", "2026-11-23T18:06:00Z"]),
                              ("c", ["2026-11-23T18:20:00Z"])])
        self.assertEqual(cardiovascular.execution_order(snap, meta, exercises),
                         {"exercise-1": 1, "exercise-2": 2, "exercise-3": 3})

    def test_overlap_still_blocks_heart_rate_windows(self):
        meta, exercises = workout("a", "b")
        raw = [{"template_id": "a", "completed_at": ["2026-11-23T18:01:00Z", "2026-11-23T18:05:00Z"]},
               {"template_id": "b", "completed_at": ["2026-11-23T18:03:00Z"]}]
        start = cardiovascular.hevy_web.moment("2026-11-23T18:00:00Z")
        self.assertEqual(cardiovascular.match_completion_groups(raw, exercises, start, 3600), [])
        self.assertEqual(len(cardiovascular.match_completion_groups(raw, exercises, start, 3600, allow_overlap=True)), 2)


if __name__ == "__main__":
    unittest.main()
