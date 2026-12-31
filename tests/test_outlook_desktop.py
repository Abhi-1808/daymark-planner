import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.connectors.outlook_desktop import DesktopOutlookError
from backend.main import create_app
from backend.models import Record
from backend.store import Store

ORIGIN = "http://localhost:8000"
ACCOUNT = "fixture@bennett.edu.in"


class ClassicOutlookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
        env.update(DAYMARK_ORIGIN=ORIGIN, DAYMARK_SYNC_SECONDS="0",
                   DAYMARK_DB=str(Path(self.temp.name) / "fixture.db"),
                   DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="", DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="")
        with patch.dict(os.environ, env, clear=True):
            self.config = Settings()

    def client(self, host="127.0.0.1"):
        return TestClient(create_app(self.config), base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(host, 12345))

    def snapshot(self, title="Class"):
        day = (date.today() + timedelta(days=1)).isoformat()
        return {"account": ACCOUNT, "offline": False,
                "events": [{"id": "class", "subject": title, "start": {"dateTime": day + "T04:00:00Z"},
                            "end": {"dateTime": day + "T05:00:00Z"}}],
                "tasks": [{"id": "task", "title": "Local Outlook task", "due": day, "done": False}]}

    @patch("backend.providers.desktop_request")
    def test_connect_restart_refresh_and_failure_without_graph_registration(self, reader):
        reader.return_value = self.snapshot()
        with self.client() as client:
            self.assertFalse(client.get("/api/workspace").json()["connections"]["microsoft"]["available"])
            response = client.post("/api/connections/microsoft/desktop")
            self.assertEqual(response.status_code, 200, response.text)
            workspace = client.get("/api/workspace").json()
            self.assertEqual(workspace["connections"]["microsoft"]["mode"], "desktop")
            self.assertEqual({r["title"] for r in workspace["records"]}, {"Class", "Local Outlook task"})
            self.assertNotIn(ACCOUNT, workspace["connections"]["microsoft"].get("notice", ""))
            token = Store(self.config.db).connection("microsoft")["token"]
            self.assertTrue(token.startswith("desktop:"))
            self.assertNotIn(ACCOUNT, token)

        reader.return_value = self.snapshot("Updated class")
        with self.client() as client:
            self.assertEqual(client.post("/api/connections/microsoft/sync").status_code, 200)
            self.assertEqual(reader.call_args.kwargs["account"], ACCOUNT)
            records = client.get("/api/workspace").json()["records"]
            self.assertEqual({r["title"] for r in records}, {"Updated class", "Local Outlook task"})
            reader.side_effect = DesktopOutlookError("Classic Outlook is closed.")
            self.assertEqual(client.post("/api/connections/microsoft/desktop").status_code, 422)
            self.assertEqual(client.get("/api/workspace").json()["records"], records)
            self.assertEqual(client.post("/api/connections/microsoft/sync").json()["sync_state"], "error")
            self.assertEqual(client.get("/api/workspace").json()["records"], records)

    @patch("backend.providers.desktop_request")
    def test_remote_request_and_mismatched_account_rejected(self, reader):
        with self.client("192.168.1.2") as client:
            self.assertEqual(client.post("/api/connections/microsoft/desktop").status_code, 403)
        reader.assert_not_called()
        reader.return_value = self.snapshot()
        with self.client() as client:
            result = client.post("/api/connections/microsoft/desktop", json={"account": "other@bennett.edu.in"})
            self.assertEqual(result.status_code, 422)
            self.assertIsNone(Store(self.config.db).connection("microsoft"))

    @patch("backend.providers.desktop_request")
    @patch("backend.providers.local_token_key", side_effect=PermissionError("Access is denied"))
    def test_token_key_permission_error_reports_key_failure_and_preserves_data(self, _key_loader, reader):
        reader.return_value = self.snapshot()
        store = Store(self.config.db)
        store.init()
        store.connect("microsoft", "desktop:previous-token")
        store.import_records("outlook", {
            "prev": Record(
                kind="event", title="Previous class",
                start="2026-12-20T04:00:00Z", end="2026-12-20T05:00:00Z",
            )
        })
        previous_records = store.snapshot()["records"]
        previous_token = store.connection("microsoft")["token"]

        with self.client() as client:
            response = client.post("/api/connections/microsoft/desktop")
            self.assertEqual(response.status_code, 422, response.text)
            detail = response.json()["detail"]
            self.assertIn("local encryption key", detail)
            self.assertNotIn("incomplete snapshot", detail)
            self.assertEqual(store.sync_states()["microsoft"]["state"], "error")
            self.assertIn("local encryption key", store.sync_states()["microsoft"]["error"])
            self.assertEqual(store.connection("microsoft")["token"], previous_token)
            self.assertEqual(store.snapshot()["records"], previous_records)
