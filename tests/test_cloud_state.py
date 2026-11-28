from io import BytesIO
import json
import tempfile
from pathlib import Path
import unittest
from urllib.error import HTTPError

from fitness_agent import cloud
from fitness_agent.hevy import HevyError
from fitness_agent.runtime import private_write
from fitness_agent.store import Store, cloud_state

AUTH = "Bearer chart-upload-secret-for-tests-123456789"
READ = "Bearer read-secret-for-tests-123456789-abcdef"
BASE = "https://worker.example.test"
ID = "aaaaaaaa-0000-4000-8000-000000000001"


class Opener:
    def __init__(self, *payloads):
        self.payloads, self.requests = list(payloads), []

    def open(self, request, timeout):
        self.requests.append(request)
        payload = self.payloads.pop(0)
        if isinstance(payload, Exception):
            raise payload
        return BytesIO(json.dumps(payload).encode())


def workout(wid, start):
    return {"id": wid, "title": "B", "routine_id": "r-b", "start_time": start, "end_time": start, "exercises": []}


class CloudStateTest(unittest.TestCase):
    def test_delivery_round_trip_uses_upload_credential(self):
        opener = Opener({"delivery": {"status": "sent"}}, {"delivery": None})
        self.assertEqual(cloud.put_delivery(AUTH, ID.upper(), "sent", "m1", BASE, opener), "sent")
        request = opener.requests[0]
        self.assertEqual((request.get_method(), request.full_url), ("PUT", f"{BASE}/api/deliveries/{ID}"))
        self.assertEqual(json.loads(request.data), {"status": "sent", "gmail_message_id": "m1"})
        self.assertEqual(request.headers["Authorization"], AUTH)
        self.assertIsNone(cloud.get_delivery(AUTH, ID, BASE, opener))

    def test_errors_do_not_echo_credentials(self):
        opener = Opener(HTTPError(BASE, 401, "no", {}, BytesIO(b"{}")))
        with self.assertRaises(HevyError) as caught:
            cloud.put_summaries(AUTH, [{"workout_id": ID}], BASE, opener)
        self.assertNotIn("secret", str(caught.exception))
        with self.assertRaises(HevyError):
            cloud.put_delivery("Bearer short", ID, "sent", base_url=BASE)

    def test_large_uploads_are_split(self):
        opener = Opener({"stored": 2}, {"stored": 1})
        self.assertEqual(cloud.put_templates(AUTH, [{"id": "a"}, {"id": "b"}, {"id": "c"}], BASE, opener, chunk=2), 3)
        self.assertEqual([len(json.loads(r.data)["templates"]) for r in opener.requests], [2, 1])

    def test_pull_saves_locally_before_releasing_the_cloud_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            page = {"workouts": [workout(ID, "2026-11-01T10:00:00Z")], "cursor": "7", "has_more": False}
            opener = Opener(page, {"deleted": 1})
            client = cloud.CloudClient(READ, BASE, opener)
            with Store(data / "fitness.db") as db:
                result = cloud.pull(client, data / "w.json", data / "c.json", private_write, db=db)
                self.assertIsNotNone(db.workout(ID))
            self.assertEqual((result["released"], json.loads((data / "c.json").read_text())["cursor"]), (1, "7"))
            self.assertEqual(json.loads(opener.requests[1].data), {"cursor": "7"})

    def test_failed_ack_keeps_the_cloud_copy_and_reports_it(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            page = {"workouts": [], "cursor": "3", "has_more": False}
            client = cloud.CloudClient(READ, BASE, Opener(page, HTTPError(BASE, 503, "x", {}, BytesIO(b"{}"))))
            with Store(data / "fitness.db") as db:
                result = cloud.pull(client, data / "w.json", data / "c.json", private_write, db=db)
            self.assertIn("ack_error", result)

    def test_pull_without_local_database_never_releases(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            opener = Opener({"workouts": [], "cursor": "3", "has_more": False})
            cloud.pull(cloud.CloudClient(READ, BASE, opener), data / "w.json", data / "c.json", private_write)
            self.assertEqual(len(opener.requests), 1)

    def test_cloud_state_keeps_latest_session_per_routine(self):
        with tempfile.TemporaryDirectory() as folder, Store(Path(folder) / "fitness.db") as db:
            db.put_workout(workout("a", "2026-11-01T10:00:00Z"), "hevy")
            db.put_workout(workout("b", "2026-11-08T10:00:00Z"), "hevy")
            db.put_templates([{"id": "t1"}])
            summaries, templates, baselines = cloud_state(db, lambda w, t: {"workout_id": w["id"]})
            self.assertEqual([s["workout_id"] for s in summaries], ["a", "b"])
            self.assertEqual([b["id"] for b in baselines], ["b"])
            self.assertEqual(templates, [{"id": "t1"}])


if __name__ == "__main__":
    unittest.main()
