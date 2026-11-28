import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

try:
    from fitness_agent import runtime
    from fitness_agent.coach import gmail, private
except ImportError:  # dependencias del agente no instaladas
    gmail = None


TOKEN = {"token": "old", "refresh_token": "refresh", "client_id": "cid", "client_secret": "csecret",
         "token_uri": "https://oauth2.googleapis.com/token", "scopes": ["https://www.googleapis.com/auth/gmail.send"]}


class Response:
    status_code, is_success = 200, True

    def json(self):
        return {"access_token": "fresh", "expires_in": 3600}


@unittest.skipIf(gmail is None, "requiere requirements-agent.txt")
class ExternalGmailTokenTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)
        self.enterContext(mock.patch.object(runtime, "ROOT", root))
        self.enterContext(mock.patch.dict(os.environ, {"FITNESS_AGENT_SECRETS_DIR": str(root / "secrets")}))
        for name in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET"):
            os.environ.pop(name, None)
        self.token = root / "other-project" / "gmail-token.json"
        self.token.parent.mkdir()
        self.write_token(TOKEN)

    def write_token(self, data):
        self.token.write_text(json.dumps(data))
        self.token.chmod(0o600)

    def test_refreshes_with_the_other_project_token_without_modifying_it(self):
        before = self.token.read_bytes()
        gmail.import_token(self.token)
        self.assertEqual(self.token.read_bytes(), before)
        self.token.unlink()  # Refresh no longer depends on the original file.
        with mock.patch.object(gmail.httpx, "post", return_value=Response()) as post:
            self.assertEqual(gmail.access_token(), "fresh")
            self.assertEqual(gmail.access_token(), "fresh")  # segunda vez, desde la caché
        self.assertEqual(post.call_count, 1)
        sent = post.call_args.kwargs["data"]
        self.assertEqual((sent["refresh_token"], sent["client_id"], sent["client_secret"]), ("refresh", "cid", "csecret"))
        state = runtime.oauth_state("GMAIL_SESSION_JSON")
        self.assertEqual(state["refresh_token"], "refresh")
        self.assertEqual(state["access_token"], "fresh")
        self.assertEqual((runtime.ROOT / ".env").stat().st_mode & 0o777, 0o600)

    def test_rejects_tokens_without_send_scope_or_with_another_token_uri(self):
        for change in ({"scopes": ["https://www.googleapis.com/auth/gmail.readonly"]},
                       {"token_uri": "https://evil.example.test/token"}, {"refresh_token": ""}):
            self.write_token({**TOKEN, **change})
            with mock.patch.object(gmail.httpx, "post") as post, self.assertRaises(private.CoachError):
                gmail.import_token(self.token)
            post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
