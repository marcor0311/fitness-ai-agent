from io import BytesIO
import json
import unittest
from urllib.error import HTTPError

from fitness_agent.cloud import upload_chart
from fitness_agent.hevy import HevyError


AUTH = "Bearer chart-upload-secret-for-tests-123456789"
BASE = "https://worker.example.test"


class Opener:
    def __init__(self, payload=None, status=200):
        self.payload, self.status, self.requests = payload, status, []

    def open(self, request, timeout):
        self.requests.append(request)
        if self.status != 200:
            raise HTTPError(request.full_url, self.status, "error", {}, BytesIO(b"{}"))
        return BytesIO(json.dumps(self.payload).encode())


class UploadChartTest(unittest.TestCase):
    def test_puts_the_page_and_returns_the_private_link(self):
        opener = Opener({"url": f"{BASE}/hr/{'a' * 43}"})
        link = upload_chart(AUTH, "AAAAAAAA-0000-4000-8000-000000000001", "<p>pulso</p>", BASE, opener)
        self.assertEqual(link, f"{BASE}/hr/{'a' * 43}")
        request = opener.requests[0]
        self.assertEqual(request.get_method(), "PUT")
        self.assertEqual(request.full_url, f"{BASE}/api/charts/aaaaaaaa-0000-4000-8000-000000000001")
        self.assertEqual(request.data, "<p>pulso</p>".encode())
        self.assertEqual(request.get_header("Authorization"), AUTH)
        self.assertEqual(request.get_header("Content-type"), "text/html; charset=utf-8")

    def test_rejects_bad_configuration_and_answers(self):
        with self.assertRaises(HevyError):
            upload_chart("secret", "id", "<p></p>", BASE, Opener())
        with self.assertRaises(HevyError):
            upload_chart(AUTH, "id", "<p></p>", "http://insecure.test", Opener())
        with self.assertRaises(HevyError):
            upload_chart(AUTH, "id", "<p></p>", BASE, Opener({"url": "https://evil.test/hr/x"}))
        with self.assertRaises(HevyError):
            upload_chart(AUTH, "id", "<p></p>", BASE, Opener(status=401))


if __name__ == "__main__":
    unittest.main()
