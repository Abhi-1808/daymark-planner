"""Test installed-app connections with synthetic provider responses."""

import hashlib
import json
import os
import tempfile
import unittest
from base64 import urlsafe_b64encode
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.store import Store

ORIGIN = "http://localhost:8000"
CLIENT_ID = "00000000-0000-4000-8000-000000000001"


class DesktopConnections(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "microsoft-desktop-client.json").write_text(json.dumps({
            "client_id": CLIENT_ID, "tenant": "organizations", "shared_calendars": True,
        }))
        env = {name: value for name, value in os.environ.items() if not name.startswith("DAYMARK_")}
        env.update(DAYMARK_ORIGIN=ORIGIN, DAYMARK_SYNC_SECONDS="0", LOCALAPPDATA=str(self.root / "profile"))
        with patch("backend.config.ROOT", self.root), patch.dict(os.environ, env, clear=True):
            self.config = Settings()
        self.day = (date.today() + timedelta(days=1)).isoformat()

    def client(self, handler):
        return TestClient(create_app(self.config, httpx.MockTransport(handler)),
                          base_url=ORIGIN, headers={"Origin": ORIGIN})

    def test_publisher_config_and_scope_changes_across_restart(self):
        config = self.config
        self.assertTrue(config.microsoft_public_client)
        self.assertEqual(config.microsoft_id, CLIENT_ID)
        self.assertEqual(config.microsoft_tenant, "organizations")
        self.assertEqual(config.db, self.root / "profile" / "Daymark" / "daymark.sqlite3")
        calls = []
        phase = {"narrow": False, "malformed": False, "challenge": ""}

        def handler(request):
            path = request.url.path
            calls.append(path)
            if path.endswith("/token"):
                form = parse_qs(request.content.decode())
                self.assertEqual(form["client_id"], [CLIENT_ID])
                self.assertNotIn("client_secret", form)
                if form["grant_type"] == ["authorization_code"]:
                    verifier = form["code_verifier"][0]
                    challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
                    self.assertEqual(challenge, phase["challenge"])
                    return httpx.Response(200, json={"access_token": "first", "refresh_token": "refresh",
                        "scope": "Calendars.Read.Shared Tasks.Read offline_access"})
                self.assertEqual(form["refresh_token"], ["refresh"])
                return httpx.Response(200, json={"access_token": "renewed", "scope": "Tasks.Read"})
            if path == "/v1.0/me/calendars":
                if phase["malformed"]:
                    return httpx.Response(200, json={"error": {"message": "fixture"}})
                if phase["narrow"]:
                    return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})
                return httpx.Response(200, json={"value": [{"id": "college", "name": "Campus schedule"}]})
            if path.endswith("/calendarView"):
                return httpx.Response(200, json={"value": [{
                    "id": "class", "subject": "Campus lecture",
                    "start": {"dateTime": self.day + "T04:00:00", "timeZone": "UTC"},
                    "end": {"dateTime": self.day + "T05:00:00", "timeZone": "UTC"},
                }]})
            if path.endswith("/todo/lists"):
                return httpx.Response(200, json={"value": [{"id": "list"}]})
            if path.endswith("/list/tasks"):
                return httpx.Response(200, json={"value": [{"id": "task", "title": "Study task"}]})
            self.fail(path)

        with self.client(handler) as client:
            status = client.get("/api/workspace").json()["connections"]["microsoft"]
            self.assertTrue(status["available"])
            self.assertTrue(status["shared_calendars"])
            start = client.post("/api/connections/microsoft/start").json()
            query = parse_qs(urlsplit(start["url"]).query)
            self.assertIn("https://graph.microsoft.com/Calendars.Read.Shared", query["scope"][0])
            phase["challenge"] = query["code_challenge"][0]
            response = client.get("/api/connections/microsoft/callback",
                                  params={"state": query["state"][0], "code": "fixture"}, follow_redirects=False)
            self.assertIn("connection=connected", response.headers["location"])
            workspace = client.get("/api/workspace").json()
            self.assertEqual({r["title"] for r in workspace["records"]}, {"Campus lecture", "Study task"})
            self.assertTrue(workspace["connections"]["microsoft"]["access"]["shared"])
            replay = client.get("/api/connections/microsoft/callback",
                                params={"state": query["state"][0], "code": "fixture"}, follow_redirects=False)
            self.assertEqual(replay.status_code, 400)

        key_path = config.db.with_name(config.db.name + ".token-key")
        key_before = key_path.read_bytes()
        with self.client(handler) as client:
            phase["malformed"] = True
            failed = client.post("/api/connections/microsoft/sync").json()
            self.assertEqual(failed["sync_state"], "error")
            self.assertEqual({r["title"] for r in client.get("/api/workspace").json()["records"]},
                             {"Campus lecture", "Study task"})
            phase.update(narrow=True, malformed=False)
            result = client.post("/api/connections/microsoft/sync")
            self.assertEqual(result.status_code, 200)
            workspace = client.get("/api/workspace").json()
            self.assertEqual([r["title"] for r in workspace["records"]], ["Study task"])
            access = workspace["connections"]["microsoft"]["access"]
            self.assertFalse(access["calendar"])
            self.assertTrue(access["tasks"])
            self.assertIn("Outlook Calendar", workspace["connections"]["microsoft"]["notice"])
        self.assertEqual(key_path.read_bytes(), key_before)
        self.assertIsNotNone(Store(config.db).connection("microsoft"))

    def test_no_shared_access_requested_without_publisher_configuration(self):
        self.config.microsoft_shared_calendars = False
        with self.client(lambda request: self.fail("Unexpected network request")) as client:
            url = client.post("/api/connections/microsoft/start").json()["url"]
            scopes = parse_qs(urlsplit(url).query)["scope"][0]
            self.assertIn("Calendars.ReadBasic", scopes)
            self.assertNotIn("Calendars.Read.Shared", scopes)

    def test_recovered_registration_accepts_original_callback(self):
        self.config.microsoft_callback_path = "/api/outlook/callback"

        def handler(request):
            path = request.url.path
            if path.endswith("/token"):
                form = parse_qs(request.content.decode())
                self.assertEqual(form["redirect_uri"], [ORIGIN + "/api/outlook/callback"])
                self.assertNotIn("client_secret", form)
                return httpx.Response(200, json={"access_token": "fixture", "refresh_token": "fixture",
                    "scope": "Calendars.ReadBasic Tasks.Read"})
            if path in ("/v1.0/me/calendars", "/v1.0/me/todo/lists"):
                return httpx.Response(200, json={"value": []})
            self.fail(path)

        with self.client(handler) as client:
            start = client.post("/api/connections/microsoft/start").json()
            query = parse_qs(urlsplit(start["url"]).query)
            self.assertEqual(query["redirect_uri"], [ORIGIN + "/api/outlook/callback"])
            response = client.get("/api/outlook/callback", params={"state": query["state"][0], "code": "fixture"},
                                  follow_redirects=False)
            self.assertIn("connection=connected", response.headers["location"])
            replay = client.get("/api/outlook/callback", params={"state": query["state"][0], "code": "fixture"},
                                follow_redirects=False)
            self.assertEqual(replay.status_code, 400)
