"""Synthetic regression tests for Microsoft mail reliability, EntryID guard, and To Do HTML bodies."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet

from backend.config import Settings
from backend.connectors.outlook_desktop_worker import DELIVERY_TIME, DesktopUnavailable, collect_messages
from backend.providers import ProviderError, Providers, graph_body_text
from backend.store import Store


class FakeItems:
    def __init__(self, rows):
        self._rows = list(rows)
        self._index = -1

    def Sort(self, _field, _descending=False):
        pass

    def GetFirst(self):
        self._index = 0
        return self._rows[0] if self._rows else None

    def GetNext(self):
        self._index += 1
        return self._rows[self._index] if self._index < len(self._rows) else None


class MicrosoftMailReliabilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
        env.update(
            DAYMARK_ORIGIN="http://localhost:8000",
            DAYMARK_SYNC_SECONDS="0",
            DAYMARK_DB=str(Path(temp.name) / "workspace.sqlite3"),
            DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="",
            DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
        )
        with patch.dict(os.environ, env, clear=True):
            self.config = Settings()
        self.config.key = Fernet.generate_key().decode()
        self.config.microsoft_id = "fixture-client"
        self.config.microsoft_secret = "fixture-secret"
        self.config.microsoft_mail = True
        self.store = Store(self.config.db)
        self.store.init()
        self.providers = Providers(self.config, self.store)

    def _connect_graph(self, scope="Calendars.ReadBasic Tasks.Read Mail.ReadBasic", access="first"):
        token = self.providers.seal({
            "access_token": access,
            "refresh_token": "refresh-1",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": scope,
        })
        self.store.connect("microsoft", token)
        self.store.mark_sync("microsoft", "success", imported=1, updated=0)

    def test_mail_refuses_when_sync_already_running(self):
        self._connect_graph()
        self.store.mark_sync("microsoft", "running")
        with self.assertRaisesRegex(ProviderError, "already running"):
            self.providers.microsoft_mail()
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "running")

    def test_mail_401_retries_once_and_persists_rotated_token(self):
        self._connect_graph()
        calls = {"token": 0, "mail": 0}

        def handler(request):
            if request.url.path.endswith("/token"):
                calls["token"] += 1
                return httpx.Response(200, json={"access_token": "renewed", "refresh_token": "refresh-2", "expires_in": 3600})
            if request.url.path.endswith("/inbox/messages"):
                calls["mail"] += 1
                if request.headers["Authorization"] == "Bearer first":
                    return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})
                self.assertEqual(request.headers["Authorization"], "Bearer renewed")
                return httpx.Response(200, json={"value": [{
                    "id": "m1", "subject": "", "from": {"emailAddress": {"address": "prof@example.test"}},
                    "receivedDateTime": "2026-12-20T09:00:00Z",
                }]})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)
        headers = self.providers.microsoft_mail()
        self.assertEqual(calls, {"token": 1, "mail": 2})
        self.assertEqual(headers, [{
            "id": "m1", "subject": "Untitled message", "sender": "prof@example.test",
            "received": "2026-12-20T09:00:00Z",
        }])
        stored = json.loads(self.providers.cipher.decrypt(self.store.connection("microsoft")["token"].encode()))
        self.assertEqual(stored["access_token"], "renewed")
        self.assertEqual(stored["refresh_token"], "refresh-2")
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "success")

    def test_mail_persistent_401_sets_needs_sign_in(self):
        self._connect_graph()

        def handler(request):
            if request.url.path.endswith("/token"):
                return httpx.Response(200, json={"access_token": "still-bad", "expires_in": 3600})
            return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})

        self.providers.transport = httpx.MockTransport(handler)
        with self.assertRaises(ProviderError) as ctx:
            self.providers.microsoft_mail()
        self.assertTrue(ctx.exception.needs_sign_in)
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "needs_sign_in")
        self.assertTrue(self.providers.should_skip_automatic("microsoft"))

    def test_mail_missing_scope_does_not_pause_calendar_or_todo_sync(self):
        self._connect_graph(scope="Calendars.ReadBasic Tasks.Read")
        with self.assertRaises(ProviderError) as ctx:
            self.providers.microsoft_mail()
        self.assertFalse(ctx.exception.needs_sign_in)
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "success")
        self.assertFalse(self.providers.should_skip_automatic("microsoft"))

    def test_mail_503_restores_prior_sync_state_and_never_sticks_running(self):
        self._connect_graph()
        self.providers.transport = httpx.MockTransport(lambda _req: httpx.Response(503))
        with self.assertRaises(httpx.HTTPStatusError):
            self.providers.microsoft_mail()
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "success")

    @patch("backend.providers.desktop_request")
    def test_desktop_mail_uses_shared_formatter_and_rejects_missing_id(self, reader):
        encrypted = "desktop:" + self.providers.seal({"account": "student@bennett.edu.in", "tasks": True})
        self.store.connect("microsoft", encrypted)
        reader.return_value = {
            "account": "student@bennett.edu.in",
            "messages": [{"id": "d1", "subject": "", "from": {"emailAddress": None}, "receivedDateTime": "2026-12-20T09:00:00Z"}],
        }
        result = self.providers.microsoft_mail()
        self.assertEqual(result, [{"id": "d1", "subject": "Untitled message", "sender": "", "received": "2026-12-20T09:00:00Z"}])
        self.assertNotIn("microsoft", self.store.sync_states())

        reader.return_value = {"account": "student@bennett.edu.in", "messages": [{"id": "", "subject": "No ID"}]}
        with self.assertRaisesRegex(ProviderError, "without an identifier"):
            self.providers.microsoft_mail()

    def test_collect_messages_rejects_empty_entry_id(self):
        msg = SimpleNamespace(
            Class=43, EntryID="", Subject="Missing ID", SenderName="Faculty", UnRead=False,
            PropertyAccessor=SimpleNamespace(GetProperty=lambda tag: datetime(2026, 12, 20, 12, 0) if tag == DELIVERY_TIME else None),
        )
        folder = SimpleNamespace(Items=FakeItems([msg]))
        with self.assertRaisesRegex(DesktopUnavailable, "without an identifier"):
            collect_messages(folder, datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc))


class GraphTodoBodyTests(unittest.TestCase):
    def test_graph_body_text_strips_html_and_preserves_plain_text(self):
        html_body = {
            "contentType": "HTML",
            "content": "<html><head><style>body{color:red}</style></head><body><script>alert(1)</script><p>Read &amp; review</p><p>Chapter &lt;3&gt;</p><ul><li>Item 1</li><li>Item 2</li></ul></body></html>",
        }
        self.assertEqual(graph_body_text(html_body), "Read & review\nChapter <3>\nItem 1\nItem 2")
        self.assertEqual(graph_body_text({"contentType": "text", "content": "<b>Keep literal</b>"}), "<b>Keep literal</b>")
        self.assertEqual(graph_body_text({"content": "No type"}), "No type")
        for empty in (None, "not-a-dict", {}, {"contentType": "html", "content": None}):
            with self.subTest(body=empty):
                self.assertEqual(graph_body_text(empty), "")

    def test_microsoft_tasks_strips_html_body_end_to_end(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
        env.update(
            DAYMARK_ORIGIN="http://localhost:8000", DAYMARK_SYNC_SECONDS="0",
            DAYMARK_DB=str(Path(temp.name) / "workspace.sqlite3"),
            DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="", DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
        )
        with patch.dict(os.environ, env, clear=True):
            config = Settings()
        config.key = Fernet.generate_key().decode()
        store = Store(config.db)
        store.init()
        providers = Providers(config, store)

        def handler(request):
            if request.url.path == "/v1.0/me/todo/lists":
                return httpx.Response(200, json={"value": [{"id": "l1"}]})
            return httpx.Response(200, json={"value": [{
                "id": "t1", "title": "Read notes", "status": "notStarted",
                "body": {"contentType": "html", "content": "<div>Line 1<br>Line 2 &amp; more</div>"},
            }]})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            tasks = providers.microsoft_tasks(client, ZoneInfo("Asia/Kolkata"))
        task = next(iter(tasks.values()))
        self.assertEqual(task.notes, "Line 1\nLine 2 & more")


if __name__ == "__main__":
    unittest.main()
