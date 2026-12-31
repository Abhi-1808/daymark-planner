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
        prior_sync = self.store.sync_states()["microsoft"]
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
        self.assertEqual(self.store.sync_states()["microsoft"], prior_sync)

    def test_mail_preserves_rotated_token_and_timestamps_when_subsequent_mail_fails(self):
        token = self.providers.seal({
            "access_token": "expired",
            "refresh_token": "refresh-old",
            "expires_at": 0,
            "scope": "Calendars.ReadBasic Tasks.Read Mail.ReadBasic",
        })
        self.store.connect("microsoft", token)
        self.store.mark_sync("microsoft", "success", imported=4, updated=2)
        prior_sync = self.store.sync_states()["microsoft"]
        prior_synced = self.store.connection("microsoft")["synced"]

        def handler(request):
            if request.url.path.endswith("/token"):
                return httpx.Response(200, json={"access_token": "rotated", "refresh_token": "refresh-new", "expires_in": 3600})
            return httpx.Response(503)

        self.providers.transport = httpx.MockTransport(handler)
        with self.assertRaises(httpx.HTTPStatusError):
            self.providers.microsoft_mail()
        stored = json.loads(self.providers.cipher.decrypt(self.store.connection("microsoft")["token"].encode()))
        self.assertEqual(stored["access_token"], "rotated")
        self.assertEqual(stored["refresh_token"], "refresh-new")
        self.assertEqual(self.store.connection("microsoft")["synced"], prior_synced)
        self.assertEqual(self.store.sync_states()["microsoft"], prior_sync)

    def test_mail_preserves_rotated_token_after_401_refresh_and_503_retry(self):
        self._connect_graph()
        prior_sync = self.store.sync_states()["microsoft"]
        attempts = {"mail": 0}

        def handler(request):
            if request.url.path.endswith("/token"):
                return httpx.Response(200, json={"access_token": "rotated-401", "refresh_token": "refresh-401", "expires_in": 3600})
            attempts["mail"] += 1
            if attempts["mail"] == 1:
                return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})
            return httpx.Response(503)

        self.providers.transport = httpx.MockTransport(handler)
        with self.assertRaises(httpx.HTTPStatusError):
            self.providers.microsoft_mail()
        stored = json.loads(self.providers.cipher.decrypt(self.store.connection("microsoft")["token"].encode()))
        self.assertEqual(stored["access_token"], "rotated-401")
        self.assertEqual(stored["refresh_token"], "refresh-401")
        self.assertEqual(self.store.sync_states()["microsoft"], prior_sync)

    def test_mail_concurrent_disconnect_never_resurrects_connection_or_state(self):
        token = self.providers.seal({
            "access_token": "expired",
            "refresh_token": "refresh-old",
            "expires_at": 0,
            "scope": "Calendars.ReadBasic Tasks.Read Mail.ReadBasic",
        })
        self.store.connect("microsoft", token)
        self.store.mark_sync("microsoft", "success", imported=1, updated=0)

        def handler(request):
            if request.url.path.endswith("/token"):
                return httpx.Response(200, json={"access_token": "rotated", "refresh_token": "refresh-new", "expires_in": 3600})
            self.store.disconnect("microsoft")
            return httpx.Response(200, json={"value": [{"id": "old-msg", "subject": "Old"}]})

        self.providers.transport = httpx.MockTransport(handler)
        with self.assertRaisesRegex(ProviderError, "connection changed"):
            self.providers.microsoft_mail()
        self.assertIsNone(self.store.connection("microsoft"))
        self.assertNotIn("microsoft", self.store.sync_states())

    def test_mail_concurrent_reconnect_never_overwrites_new_account_token(self):
        old_token = self.providers.seal({
            "access_token": "expired",
            "refresh_token": "refresh-old",
            "expires_at": 0,
            "scope": "Calendars.ReadBasic Tasks.Read Mail.ReadBasic",
        })
        new_token = self.providers.seal({
            "access_token": "new-account",
            "refresh_token": "refresh-account-2",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": "Calendars.ReadBasic Tasks.Read Mail.ReadBasic",
        })
        self.store.connect("microsoft", old_token)
        self.store.mark_sync("microsoft", "success", imported=1, updated=0)

        def handler(request):
            if request.url.path.endswith("/token"):
                return httpx.Response(200, json={"access_token": "old-rotated", "refresh_token": "old-refresh-2", "expires_in": 3600})
            self.store.connect("microsoft", new_token)
            return httpx.Response(200, json={"value": [{"id": "old-msg", "subject": "Old"}]})

        self.providers.transport = httpx.MockTransport(handler)
        with self.assertRaisesRegex(ProviderError, "connection changed"):
            self.providers.microsoft_mail()
        self.assertEqual(self.store.connection("microsoft")["token"], new_token)
        self.assertNotIn("microsoft", self.store.sync_states())

    def test_mail_without_prior_sync_state_leaves_no_row(self):
        token = self.providers.seal({
            "access_token": "first",
            "refresh_token": "refresh-1",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": "Calendars.ReadBasic Tasks.Read Mail.ReadBasic",
        })
        self.store.connect("microsoft", token)
        self.assertNotIn("microsoft", self.store.sync_states())
        self.providers.transport = httpx.MockTransport(lambda _req: httpx.Response(200, json={"value": []}))
        self.assertEqual(self.providers.microsoft_mail(), [])
        self.assertNotIn("microsoft", self.store.sync_states())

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
        prior_sync = self.store.sync_states()["microsoft"]
        with patch.object(self.store, "finish_sync", wraps=self.store.finish_sync) as finish_spy, \
                patch.object(self.store, "restore_sync_state", wraps=self.store.restore_sync_state) as restore_spy:
            with self.assertRaisesRegex(ProviderError, "approve email header access") as ctx:
                self.providers.microsoft_mail()
        self.assertEqual(finish_spy.call_count, 1)
        self.assertEqual(restore_spy.call_count, 1)
        self.assertFalse(ctx.exception.needs_sign_in)
        self.assertEqual(self.store.sync_states()["microsoft"], prior_sync)
        self.assertFalse(self.providers.should_skip_automatic("microsoft"))

    def test_mail_concurrent_disconnect_finalizes_exactly_once(self):
        self._connect_graph()

        def handler(_request):
            self.store.disconnect("microsoft")
            return httpx.Response(200, json={"value": []})

        self.providers.transport = httpx.MockTransport(handler)
        with patch.object(self.store, "finish_sync", wraps=self.store.finish_sync) as finish_spy:
            with self.assertRaisesRegex(ProviderError, "connection changed"):
                self.providers.microsoft_mail()
        self.assertEqual(finish_spy.call_count, 1)
        self.assertIsNone(self.store.connection("microsoft"))
        self.assertNotIn("microsoft", self.store.sync_states())

    def test_mail_restore_sync_state_false_raises_connection_changed(self):
        self._connect_graph()
        self.providers.transport = httpx.MockTransport(lambda _req: httpx.Response(200, json={"value": []}))
        with patch.object(self.store, "restore_sync_state", return_value=False) as restore_spy:
            with self.assertRaisesRegex(ProviderError, "connection changed"):
                self.providers.microsoft_mail()
        self.assertEqual(restore_spy.call_count, 1)

    def test_mail_503_restores_prior_sync_state_and_never_sticks_running(self):
        self._connect_graph()
        prior_sync = self.store.sync_states()["microsoft"]
        self.providers.transport = httpx.MockTransport(lambda _req: httpx.Response(503))
        with self.assertRaises(httpx.HTTPStatusError):
            self.providers.microsoft_mail()
        self.assertEqual(self.store.sync_states()["microsoft"], prior_sync)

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

    def test_graph_body_text_handles_formatting_and_malformed_html(self):
        cases = (
            ("nested_inline_and_nbsp", "<div><p><b>Bold</b>&nbsp;&amp;&nbsp;<i>italic</i></p></div>", "Bold & italic"),
            ("br_variants_and_entities", "One<br/>Two<BR>Three&nbsp;&#39;quoted&#39;&nbsp;&#x2014;&nbsp;&quot;done&quot;", "One\nTwo\nThree 'quoted' — \"done\""),
            ("unclosed_block_tags", "<p>First<p>Second<div>Third", "First\nSecond\nThird"),
            ("unclosed_script_drops_tail", "<p>Visible</p><script>bad()", "Visible"),
            ("self_closing_script_keeps_after", "<script/>After", "After"),
            ("stray_closing_tags", "</script></div>Hello</span>", "Hello"),
            ("whitespace_and_blank_lines", "<div>  <p>  A   B  </p>  <br><br>  <p>C</p> </div>", "A B\nC"),
        )
        for label, raw_html, expected in cases:
            with self.subTest(case=label):
                self.assertEqual(graph_body_text({"contentType": "html", "content": raw_html}), expected)
        long_html = "<p>" + ("x" * 12000) + "</p>"
        self.assertEqual(len(graph_body_text({"contentType": "html", "content": long_html})), 10000)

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
