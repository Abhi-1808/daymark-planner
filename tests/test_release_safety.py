"""Independent regression tests for the community beta release blockers."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.models import Record
from backend.providers import Providers
from backend.store import Store

ORIGIN = "http://localhost:8000"


class ReleaseSafetyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        env = {key: value for key, value in os.environ.items() if not key.startswith("DAYMARK_")}
        env.update(DAYMARK_ORIGIN=ORIGIN, DAYMARK_SYNC_SECONDS="0",
                   DAYMARK_DB=str(Path(temporary.name) / "workspace.sqlite3"),
                   DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="", DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="")
        with patch.dict(os.environ, env, clear=True):
            self.config = Settings()
        self.config.key = Fernet.generate_key().decode()
        self.store = Store(self.config.db)

    def client(self, transport=None):
        return TestClient(create_app(self.config, transport), base_url=ORIGIN, headers={"Origin": ORIGIN})

    @staticmethod
    def titles(client):
        return {row["title"] for row in client.get("/api/workspace").json()["records"]}

    def test_file_preview_binds_content_and_coverage_and_default_merges(self):
        url = "/api/import/camu?format=csv"
        first = b"kind,title,start,end,external_id\nevent,Week one,2026-12-29,2026-12-30,w1\n"
        second = b"kind,title,start,end,external_id\nevent,Week two,2027-01-05,2027-01-06,w2\n"
        with self.client() as client:
            self.assertEqual(client.post(url, content=first).status_code, 200)
            preview = client.post(url + "&preview=true", content=second).json()
            self.assertEqual((preview["imported"], preview["removed"]), (1, 0))
            self.assertEqual(self.titles(client), {"Week one"})
            self.assertEqual(client.post(url + "&revision=" + preview["revision"], content=first).status_code, 409)
            self.assertEqual(client.post(url + "&revision=" + preview["revision"], content=second).status_code, 200)
            self.assertEqual(self.titles(client), {"Week one", "Week two"})
            replacement = url + "&mode=replace"
            self.assertEqual(client.post(replacement, content=second).status_code, 409)
            reviewed = client.post(replacement + "&preview=true", content=second).json()
            self.assertEqual(reviewed["removed"], 1)
            self.assertEqual(client.post(replacement + "&revision=" + reviewed["revision"], content=second).status_code, 200)
            self.assertEqual(self.titles(client), {"Week two"})
            self.assertEqual(client.post(replacement + "&revision=" + reviewed["revision"], content=second).status_code, 409)

    def test_google_unrecognized_response_keeps_snapshot_and_valid_empty_clears(self):
        self.config.google_id = "fixture"
        self.config.google_secret = "fixture"
        self.store.init()
        providers = Providers(self.config, self.store)
        self.store.connect("google", providers.seal({"access_token": "fixture", "refresh_token": "fixture",
            "expires_at": time.time() + 3600, "scope": "https://www.googleapis.com/auth/calendar.events.readonly",
            "google_sub": "fixture"}))
        day = date.today() + timedelta(days=1)
        payload = {"items": [{"id": "fixture", "summary": "Fixture class", "start": {"date": day.isoformat()},
                             "end": {"date": (day + timedelta(days=1)).isoformat()}}]}

        def handler(request):
            self.assertTrue(request.url.path.endswith("/events"))
            return httpx.Response(200, json=payload)

        with self.client(httpx.MockTransport(handler)) as client:
            self.assertEqual(client.post("/api/connections/google/sync").json()["sync_state"], "success")
            self.assertEqual(self.titles(client), {"Fixture class"})
            payload.clear()
            payload["unexpected"] = "fixture"
            self.assertEqual(client.post("/api/connections/google/sync").json()["sync_state"], "error")
            self.assertEqual(self.titles(client), {"Fixture class"})
            payload.clear()
            payload["kind"] = "calendar#events"
            self.assertEqual(client.post("/api/connections/google/sync").json()["sync_state"], "success")
            self.assertEqual(self.titles(client), set())

    def test_old_attempt_cannot_overwrite_newer_snapshot(self):
        self.store.init()
        self.store.connect("bennett", "fixture")
        first = self.store.begin_sync("bennett", expected_token="fixture")
        self.store.recover_interrupted_syncs()
        second = self.store.begin_sync("bennett", expected_token="fixture")
        self.assertNotEqual(first, second)
        now = datetime.now(timezone.utc).isoformat()
        self.assertIsNotNone(self.store.finish_sync("bennett", "fixture", "fixture",
            {"bennett-feed": {"one": Record(kind="task", title="Newer")}}, now, state="success", attempt=second))
        self.assertIsNone(self.store.finish_sync("bennett", "fixture", "fixture",
            {"bennett-feed": {"one": Record(kind="task", title="Older")}}, now, state="success", attempt=first))
        self.assertEqual(self.store.snapshot()["records"][0]["title"], "Newer")

    def test_workspace_lock_rejects_second_process(self):
        code = (
            "from pathlib import Path; from backend.store import Store; import sys\n"
            "with Store(Path(sys.argv[1])).workspace_lock(): pass"
        )
        with self.store.workspace_lock():
            other = subprocess.run([sys.executable, "-B", "-c", code, str(self.config.db)],
                                   capture_output=True, text=True, timeout=15)
            self.assertNotEqual(other.returncode, 0)
            self.assertIn("already owns this workspace", other.stderr)
        other = subprocess.run([sys.executable, "-B", "-c", code, str(self.config.db)],
                               capture_output=True, text=True, timeout=15)
        self.assertEqual(other.returncode, 0, other.stderr)

    def test_purge_revokes_other_sessions_and_prevents_stale_connection(self):
        self.config.password = "fixture-password"
        with self.client() as client:
            self.assertEqual(client.post("/api/login", json={"password": self.config.password}).status_code, 200)
            previous_cookie = client.cookies.get("daymark_session")
            client.post("/api/login", json={"password": self.config.password})
            client.put("/api/preferences", json={"name": "Private fixture"})
            client.post("/api/records", json={"kind": "task", "title": "Private fixture"})
            self.store.issue_session("fixture-pending")
            self.store.oauth_state("state", "google", "fixture-pending", "verifier")
            self.assertEqual(client.post("/api/logout?purge=true").status_code, 200)
            client.cookies.clear()
            client.cookies.set("daymark_session", previous_cookie)
            self.assertEqual(client.get("/api/workspace").status_code, 401)
            self.assertEqual(self.store.read_preferences()["name"], "Student")
            self.assertEqual(self.store.snapshot()["records"], [])
            self.assertIsNone(self.store.consume_state("state", "google", "fixture-pending"))
            self.assertFalse(self.store.connect("google", "fixture", session="fixture-pending"))
