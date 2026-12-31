"""Synthetic reliability tests for pagination, Google Calendar/Tasks, and Bennett LMS."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet

from backend.config import Settings
from backend.providers import ProviderError, Providers
from backend.store import Store

BENNETT_URL = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=fixture&authtoken=synthetic"


class Batch2ReliabilityTests(unittest.TestCase):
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
        self.config.google_id = "google-fixture"
        self.config.google_secret = "google-secret"
        self.config.microsoft_id = "ms-fixture"
        self.config.microsoft_secret = "ms-secret"
        self.store = Store(self.config.db)
        self.store.init()
        self.providers = Providers(self.config, self.store)

    def _connect_google(self):
        prefix = "https://www.googleapis.com/auth/"
        token = self.providers.seal({
            "access_token": "g-access",
            "refresh_token": "g-refresh",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": f"{prefix}calendar.calendarlist.readonly {prefix}calendar.events.readonly {prefix}tasks.readonly",
            "google_sub": "g-sub-1",
        })
        self.store.connect("google", token)

    def _connect_microsoft(self):
        token = self.providers.seal({
            "access_token": "ms-access",
            "refresh_token": "ms-refresh",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": "Calendars.ReadBasic Tasks.Read",
        })
        self.store.connect("microsoft", token)

    def test_pages_rejects_unsafe_or_malformed_pagination_links_and_cursors(self):
        bad_links = (
            123,
            "https://evil.example/v1.0/me/calendars?page=2",
            "http://graph.microsoft.com/v1.0/me/calendars?page=2",
            "https://user:pass@graph.microsoft.com/v1.0/me/calendars?page=2",
            "https://graph.microsoft.com/v1.0/me/calendars?page=2#frag",
        )
        for next_link in bad_links:
            with self.subTest(next_link=next_link):
                transport = httpx.MockTransport(
                    lambda _req, link=next_link: httpx.Response(200, json={"value": [], "@odata.nextLink": link})
                )
                with httpx.Client(transport=transport) as client, self.assertRaisesRegex(ProviderError, "pagination URL"):
                    list(self.providers.pages(client, "https://graph.microsoft.com/v1.0/me/calendars", item_key="value"))

        for cursor in (42, "   "):
            with self.subTest(cursor=cursor):
                transport = httpx.MockTransport(
                    lambda _req, c=cursor: httpx.Response(200, json={"items": [], "nextPageToken": c})
                )
                with httpx.Client(transport=transport) as client, self.assertRaisesRegex(ProviderError, "pagination cursor"):
                    list(self.providers.pages(client, "https://www.googleapis.com/calendar/v3/users/me/calendarList"))

    def test_pages_rejects_repeated_page_and_page_limit(self):
        repeated = httpx.MockTransport(
            lambda _req: httpx.Response(200, json={"value": [], "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendars"})
        )
        with httpx.Client(transport=repeated) as client, self.assertRaisesRegex(ProviderError, "repeated a page"):
            list(self.providers.pages(client, "https://graph.microsoft.com/v1.0/me/calendars", item_key="value"))

        counter = {"n": 0}

        def endless(_req):
            counter["n"] += 1
            return httpx.Response(200, json={
                "value": [], "@odata.nextLink": f"https://graph.microsoft.com/v1.0/me/calendars?p={counter['n']}",
            })

        with httpx.Client(transport=httpx.MockTransport(endless)) as client, self.assertRaisesRegex(ProviderError, "too many pages"):
            list(self.providers.pages(client, "https://graph.microsoft.com/v1.0/me/calendars", item_key="value"))

    def test_outlook_calendar_view_paginates_with_prefer_and_preserves_on_page2_failure(self):
        self._connect_microsoft()
        day = (date.today() + timedelta(days=1)).isoformat()
        seen_prefer = []
        fail_page2 = {"on": False}

        def handler(request):
            path = request.url.path
            if path == "/v1.0/me/calendars":
                seen_prefer.append(("calendars", request.headers.get("Prefer")))
                return httpx.Response(200, json={"value": [{"id": "cal-1"}]})
            if path.endswith("/cal-1/calendarView"):
                seen_prefer.append(("view", request.headers.get("Prefer")))
                if "page" not in request.url.params:
                    return httpx.Response(200, json={
                        "value": [{"id": "e1", "subject": "Page 1", "start": {"dateTime": f"{day}T04:00:00"}, "end": {"dateTime": f"{day}T05:00:00"}}],
                        "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendars/cal-1/calendarView?page=2",
                    })
                if fail_page2["on"]:
                    return httpx.Response(503)
                return httpx.Response(200, json={
                    "value": [{"id": "e2", "subject": "Page 2", "start": {"dateTime": f"{day}T06:00:00"}, "end": {"dateTime": f"{day}T07:00:00"}}],
                })
            if path.endswith("/todo/lists"):
                seen_prefer.append(("todo", request.headers.get("Prefer")))
                return httpx.Response(200, json={"value": []})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)
        self.providers.sync("microsoft")
        first = self.store.snapshot()["records"]
        self.assertEqual({r["title"] for r in first}, {"Page 1", "Page 2"})
        expected_prefer = 'outlook.timezone="UTC", IdType="ImmutableId"'
        self.assertIn(("calendars", expected_prefer), seen_prefer)
        self.assertEqual([v for k, v in seen_prefer if k == "view"], [expected_prefer, expected_prefer])
        self.assertEqual([v for k, v in seen_prefer if k == "todo"], [None])

        fail_page2["on"] = True
        self.providers.sync("microsoft")
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "error")
        self.assertEqual(self.store.snapshot()["records"], first)

    def test_google_403_quota_on_page2_keeps_snapshot_and_does_not_renew_or_pause(self):
        self._connect_google()
        day = (date.today() + timedelta(days=1)).isoformat()
        token_calls = {"n": 0}
        phase = {"quota": False}

        def handler(request):
            path = request.url.path
            if path == "/token":
                token_calls["n"] += 1
                self.fail("Quota 403 must not renew OAuth token")
            if path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": [{"id": "primary"}]})
            if path.endswith("/events"):
                if "pageToken" not in request.url.params:
                    return httpx.Response(200, json={
                        "kind": "calendar#events",
                        "items": [{"id": "g1", "summary": "Lecture", "start": {"date": day}, "end": {"date": (date.fromisoformat(day) + timedelta(days=1)).isoformat()}}],
                        "nextPageToken": "p2",
                    })
                if phase["quota"]:
                    return httpx.Response(403, json={"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "rateLimitExceeded"}})
                return httpx.Response(200, json={
                    "kind": "calendar#events",
                    "items": [{"id": "g2", "summary": "Lab", "start": {"date": day}, "end": {"date": (date.fromisoformat(day) + timedelta(days=1)).isoformat()}},
                              {"id": "g3", "summary": "Dropped", "status": "cancelled", "start": {"date": day}, "end": {"date": day}}],
                })
            if path.endswith("/lists"):
                return httpx.Response(200, json={"kind": "tasks#taskLists", "items": [{"id": "tl1"}]})
            if path.endswith("/tasks"):
                self.assertEqual(request.url.params.get("showCompleted"), "true")
                self.assertEqual(request.url.params.get("showHidden"), "true")
                return httpx.Response(200, json={"kind": "tasks#tasks", "items": [
                    {"id": "t1", "title": "HW 1", "due": "2026-12-20T00:00:00.000Z", "status": "completed"},
                    {"id": "t2", "title": "Deleted", "deleted": True},
                ]})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)
        self.providers.sync("google")
        initial = self.store.snapshot()["records"]
        self.assertEqual({r["title"] for r in initial}, {"Lecture", "Lab", "HW 1"})
        hw = next(r for r in initial if r["title"] == "HW 1")
        self.assertEqual((hw["due"], hw["done"]), ("2026-12-20", True))

        phase["quota"] = True
        self.providers.sync("google")
        self.assertEqual(token_calls["n"], 0)
        self.assertEqual(self.store.sync_states()["google"]["state"], "error")
        self.assertFalse(self.providers.should_skip_automatic("google"))
        self.assertEqual(self.store.snapshot()["records"], initial)

    def test_google_malformed_items_fail_safely_and_preserve_snapshot(self):
        self._connect_google()
        day = (date.today() + timedelta(days=1)).isoformat()

        def seed(_req):
            if _req.url.path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": [{"id": "primary"}]})
            if _req.url.path.endswith("/events"):
                return httpx.Response(200, json={"kind": "calendar#events", "items": [
                    {"id": "ok", "summary": "Saved", "start": {"date": day}, "end": {"date": (date.fromisoformat(day) + timedelta(days=1)).isoformat()}},
                ]})
            return httpx.Response(200, json={"kind": "tasks#taskLists", "items": []})

        self.providers.transport = httpx.MockTransport(seed)
        self.providers.sync("google")
        saved = self.store.snapshot()["records"]
        self.assertEqual([r["title"] for r in saved], ["Saved"])

        malformed_cases = (
            ("calendar_missing_id", {"kind": "calendar#calendarList", "items": [{"summary": "No ID"}]}, None, None),
            ("event_missing_id", {"kind": "calendar#calendarList", "items": [{"id": "primary"}]},
             {"kind": "calendar#events", "items": [{"summary": "No ID", "start": {"date": day}, "end": {"date": day}}]}, None),
            ("event_missing_dates", {"kind": "calendar#calendarList", "items": [{"id": "primary"}]},
             {"kind": "calendar#events", "items": [{"id": "e1", "summary": "No dates"}]}, None),
            ("task_list_missing_id", {"kind": "calendar#calendarList", "items": []}, None,
             {"kind": "tasks#taskLists", "items": [{"title": "No ID"}]}),
        )
        for label, cal_list, ev_list, task_lists in malformed_cases:
            with self.subTest(case=label):
                def handler(req, cl=cal_list, el=ev_list, tl=task_lists):
                    if req.url.path.endswith("/calendarList"):
                        return httpx.Response(200, json=cl)
                    if req.url.path.endswith("/events"):
                        return httpx.Response(200, json=el)
                    return httpx.Response(200, json=tl or {"kind": "tasks#taskLists", "items": []})

                self.providers.transport = httpx.MockTransport(handler)
                self.providers.sync("google")
                self.assertEqual(self.store.sync_states()["google"]["state"], "error")
                self.assertEqual(self.store.snapshot()["records"], saved)

    def test_bennett_sso_redirect_html_body_and_size_limit(self):
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        ics = (
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
            f"BEGIN:VEVENT\r\nUID:active\r\nDTSTART;VALUE=DATE:{start}\r\nSUMMARY:Quiz\r\nEND:VEVENT\r\n"
            f"BEGIN:VEVENT\r\nUID:cancel\r\nDTSTART;VALUE=DATE:{start}\r\nSUMMARY:Gone\r\nSTATUS:CANCELLED\r\nEND:VEVENT\r\n"
            f"BEGIN:VTODO\r\nUID:todo\r\nDUE;VALUE=DATE:{start}\r\nSUMMARY:Submit\r\nEND:VTODO\r\n"
            "END:VCALENDAR\r\n"
        )
        self.store.connect("bennett", self.providers.seal_feed(BENNETT_URL))
        self.providers.transport = httpx.MockTransport(lambda _req: httpx.Response(200, text=ics))
        self.providers.sync("bennett")
        saved = self.store.snapshot()["records"]
        self.assertEqual({r["title"] for r in saved}, {"Quiz", "Submit"})

        # Body sniffing catches HTML even with octet-stream content-type.
        self.providers.transport = httpx.MockTransport(
            lambda _req: httpx.Response(200, headers={"content-type": "application/octet-stream"}, text="  <!DOCTYPE html><html>Login</html>")
        )
        with self.assertRaisesRegex(ProviderError, "web page"):
            self.providers.bennett_events(ZoneInfo("Asia/Kolkata"), BENNETT_URL)

        # Oversized feed fails cleanly.
        self.providers.transport = httpx.MockTransport(
            lambda _req: httpx.Response(200, content=b"A" * 2_000_001)
        )
        with self.assertRaisesRegex(ProviderError, "exceeds 2 MB"):
            self.providers.bennett_events(ZoneInfo("Asia/Kolkata"), BENNETT_URL)

        # Microsoft SSO redirect sets needs_sign_in and preserves prior calendar.
        self.providers.transport = httpx.MockTransport(
            lambda _req: httpx.Response(302, headers={"Location": "https://login.microsoftonline.com/common/oauth2/authorize"})
        )
        self.providers.sync("bennett")
        self.assertEqual(self.store.sync_states()["bennett"]["state"], "needs_sign_in")
        self.assertTrue(self.providers.should_skip_automatic("bennett"))
        self.assertEqual(self.store.snapshot()["records"], saved)

        # External non-SSO redirect preserves prior calendar without following.
        self.store.mark_sync("bennett", "success")
        self.providers.transport = httpx.MockTransport(
            lambda _req: httpx.Response(302, headers={"Location": "https://example.test/other"})
        )
        self.providers.sync("bennett")
        self.assertEqual(self.store.sync_states()["bennett"]["state"], "error")
        self.assertEqual(self.store.snapshot()["records"], saved)


if __name__ == "__main__":
    unittest.main()
