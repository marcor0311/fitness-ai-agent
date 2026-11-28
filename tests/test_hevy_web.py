from datetime import datetime, timezone
from io import BytesIO
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from fitness_agent.heart_rate import chart_model
from fitness_agent.hevy import HevyError, NotFound
from fitness_agent.hevy_web import NotLatest, latest_workout, public_profile, public_workout


WORKOUT_ID = "AAAAAAAA-0000-4000-8000-000000000001"
START = int(datetime(2025, 1, 1, 18, 0, 0, tzinfo=timezone.utc).timestamp())
END = int(datetime(2025, 1, 1, 18, 32, 0, tzinfo=timezone.utc).timestamp())


def workout(workout_id=WORKOUT_ID, biometrics=True):
    data = {
        "id": workout_id.lower(),
        "short_id": "synthetic-workout",
        "name": "Synthetic Lower",
        "start_time": START,
        "end_time": END,
        # Hevy lista los ejercicios en otro orden que el real: Hip Thrust se hizo primero.
        "exercises": [
            {"title": "Hip Adduction (Machine)", "thumbnail_url": "https://example.test/add.jpg", "sets": [
                {"completed_at": "2025-01-01T18:22:00.000Z"}, {"completed_at": "2025-01-01T18:27:00.000Z"}]},
            {"title": "Hip Thrust (Machine)", "thumbnail_url": None, "custom_exercise_image_url": None, "sets": [
                {"completed_at": "2025-01-01T18:10:00.000Z"}, {"completed_at": "2025-01-01T18:04:00.000Z"}]},
            {"title": "Sin registrar", "sets": [{"completed_at": None}]},
        ],
    }
    if biometrics:
        data["biometrics"] = {"total_calories": 210, "average_heart_rate": 121, "heart_rate_samples": [
            {"bpm": 117, "timestamp_ms": (START + 8) * 1000}, {"bpm": 125, "timestamp_ms": (START + 900) * 1000}]}
    return data


class FakeOpener:
    def __init__(self, payload=None, status=200):
        self.payload, self.status, self.requests = payload, status, []

    def open(self, request, timeout):
        self.requests.append(request)
        if self.status != 200:
            raise HTTPError(request.full_url, self.status, "error", {}, BytesIO(b"{}"))
        return BytesIO(json.dumps(self.payload).encode())


class CaseOpener:
    """Hevy Web solo encuentra el ID con la capitalización con que se creó el entrenamiento."""

    def __init__(self, stored_id):
        self.stored_id, self.requests = stored_id, []

    def open(self, request, timeout):
        self.requests.append(request.full_url)
        if not request.full_url.endswith(f"/workout/{self.stored_id}"):
            raise HTTPError(request.full_url, 404, "not found", {}, BytesIO(b""))
        return BytesIO(json.dumps(workout()).encode())


class PublicWorkoutTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"HEVY_WEB_API_KEY": "synthetic-web-client"}))

    def test_uppercase_id_needs_one_request(self):
        opener = CaseOpener(WORKOUT_ID.upper())
        public_workout(WORKOUT_ID.lower(), opener)
        self.assertEqual(len(opener.requests), 1)

    def test_lowercase_id_is_tried_after_a_404(self):
        opener = CaseOpener(WORKOUT_ID.lower())
        public_workout(WORKOUT_ID.lower(), opener)
        self.assertEqual([url.rsplit("/", 1)[1] for url in opener.requests], [WORKOUT_ID.upper(), WORKOUT_ID.lower()])

    def test_missing_in_both_cases_is_not_found(self):
        opener = CaseOpener("other")
        with self.assertRaises(NotFound):
            public_workout(WORKOUT_ID, opener)
        self.assertEqual(len(opener.requests), 2)


class LatestWorkoutTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"HEVY_WEB_API_KEY": "synthetic-web-client"}))

    def test_reads_last_workout_from_public_profile_without_credentials(self):
        opener = FakeOpener({"username": "sample-athlete", "last_workout": workout()})
        result = latest_workout(WORKOUT_ID, "sample-athlete", opener, clock=lambda: 1795460000)

        self.assertEqual(len(opener.requests), 1)
        request = opener.requests[0]
        self.assertEqual(request.full_url, "https://api.hevyapp.com/public_user_profile/sample-athlete")
        headers = {name.lower(): value for name, value in request.header_items()}
        self.assertEqual(headers["x-api-key"], "synthetic-web-client")
        self.assertEqual(headers["hevy-platform"], "web")
        self.assertEqual(headers["x-client-time"], "1795460000")
        self.assertNotIn("authorization", headers)
        self.assertNotIn("auth-token", headers)
        self.assertNotIn("cookie", headers)

        self.assertEqual(result["short_id"], "synthetic-workout")
        self.assertEqual(result["start"], datetime.fromtimestamp(START, tz=timezone.utc))
        self.assertEqual([item["title"] for item in result["exercises"]],
                         ["Hip Thrust (Machine)", "Hip Adduction (Machine)"])
        self.assertEqual(result["exercises"][0]["set_ends"][0], datetime(2025, 1, 1, 18, 4, 0, tzinfo=timezone.utc))
        self.assertEqual(result["biometrics"]["total_calories"], 210)
        self.assertEqual(len(result["biometrics"]["heart_rate_samples"]), 2)

    def test_result_feeds_the_existing_chart(self):
        result = latest_workout(WORKOUT_ID, "sample-athlete", FakeOpener({"last_workout": workout()}))
        model = chart_model(result["biometrics"], result["start"], result["end"], result["exercises"])
        self.assertEqual(model["summary"], {"average": 121, "calories": 210, "min": 117, "max": 125})
        self.assertEqual([span["title"] for span in model["exercises"]],
                         ["Hip Thrust (Machine)", "Hip Adduction (Machine)"])

    def test_refuses_a_workout_that_is_no_longer_the_latest(self):
        opener = FakeOpener({"last_workout": workout("AAAAAAAA-0000-4000-8000-000000000002")})
        with self.assertRaises(NotLatest):
            latest_workout(WORKOUT_ID, "sample-athlete", opener)

    def test_profile_without_workouts_or_biometrics(self):
        with self.assertRaises(HevyError):
            latest_workout(WORKOUT_ID, "sample-athlete", FakeOpener({"last_workout": None}))
        result = latest_workout(WORKOUT_ID, "sample-athlete", FakeOpener({"last_workout": workout(biometrics=False)}))
        self.assertEqual(result["biometrics"]["heart_rate_samples"], [])

    def test_does_not_retry_when_hevy_refuses(self):
        for status, error in ((404, NotFound), (401, HevyError), (429, HevyError), (500, HevyError)):
            opener = FakeOpener(status=status)
            with self.assertRaises(error):
                public_profile("sample-athlete", opener)
            self.assertEqual(len(opener.requests), 1)


if __name__ == "__main__":
    unittest.main()
