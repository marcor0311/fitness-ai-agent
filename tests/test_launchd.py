import random
import unittest

from fitness_agent.coach import launchd


class ScheduleTest(unittest.TestCase):
    def test_every_five_minutes_never_on_the_hour(self):
        for seed in range(50):
            minutes = [item["Minute"] for item in launchd.schedule(random.Random(seed))]
            self.assertEqual(len(minutes), 12)
            self.assertTrue(all(b - a == 5 for a, b in zip(minutes, minutes[1:])))
            self.assertNotIn(0, minutes)
            self.assertTrue(all(minute % 5 for minute in minutes))


if __name__ == "__main__":
    unittest.main()
