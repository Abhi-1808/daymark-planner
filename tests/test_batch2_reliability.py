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
            False,
            0,
            "",
            "   ",
            [],
            {},
            "https://evil.example/v1.0/me/calendars?page=2",
            "http://graph.microsoft.com/v1.0/me/calendars?page=2",
            "https://user:pass@graph.microsoft.com/v1.0/me/calendars?page=2",
            "https://graph.microsoft.com/v1.0/me/calendars?page=2#frag",
            "https://graph.microsoft.com/v1.0/me/calendars?page=2\n",
            "https://graph.microsoft.com/v1.0/me/calendars?page=2 extra",
        )
        for next_link in bad_links:
            with self.subTest(next_link=next_link):
                transport = httpx.MockTransport(
                    lambda _req, link=next_link: httpx.Response(200, json={"value": [], "@odata.nextLink": link})
                )
                with httpx.Client(transport=transport) as client, self.assertRaisesRegex(ProviderError, "pagination URL"):
                    list(self.providers.pages(client, "https://graph.microsoft.com/v1.0/me/calendars", item_key="value"))

        for conflict in (
            {"@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendars?page=2", "nextPageToken": "p2"},
            {"@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendars?page=2", "nextPageToken": False},
        ):
            with self.subTest(conflict=conflict):
                transport = httpx.MockTransport(
                    lambda _req, extra=conflict: httpx.Response(200, json={"value": [], **extra})
                )
                with httpx.Client(transport=transport) as client, self.assertRaisesRegex(ProviderError, "conflicting pagination"):
                    list(self.providers.pages(client, "https://graph.microsoft.com/v1.0/me/calendars", item_key="value"))

        for cursor in (42, False, 0, "   ", [], {}):
            with self.subTest(cursor=cursor):
                transport = httpx.MockTransport(
                    lambda _req, c=cursor: httpx.Response(200, json={"items": [], "nextPageToken": c})
                )
                with httpx.Client(transport=transport) as client, self.assertRaisesRegex(ProviderError, "pagination cursor"):
                    list(self.providers.pages(client, "https://www.googleapis.com/calendar/v3/users/me/calendarList"))

        # Documented terminal values:
        # - Microsoft Graph @odata.nextLink: absent key or JSON null ("" remains invalid above).
        # - Google API nextPageToken: absent key, JSON null, or empty string "".
        for terminal in ({}, {"@odata.nextLink": None}):
            with self.subTest(ms_terminal=terminal):
                transport = httpx.MockTransport(
                    lambda _req, extra=terminal: httpx.Response(200, json={"value": [{"id": "1"}], **extra})
                )
                with httpx.Client(transport=transport) as client:
                    self.assertEqual(
                        list(self.providers.pages(client, "https://graph.microsoft.com/v1.0/me/calendars", item_key="value")),
                        [{"id": "1"}],
                    )
        for terminal in ({}, {"nextPageToken": None}, {"nextPageToken": ""}):
            with self.subTest(google_terminal=terminal):
                transport = httpx.MockTransport(
                    lambda _req, extra=terminal: httpx.Response(200, json={"items": [{"id": "1"}], **extra})
                )
                with httpx.Client(transport=transport) as client:
                    self.assertEqual(
                        list(self.providers.pages(client, "https://www.googleapis.com/calendar/v3/users/me/calendarList")),
                        [{"id": "1"}],
                    )

    def test_malformed_falsy_continuation_cannot_replace_complete_snapshot_with_partial_data(self):
        self._connect_microsoft()
        self._connect_google()
        day = (date.today() + timedelta(days=1)).isoformat()
        next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()

        # Seed complete 2-page Outlook snapshot.
        def seed_ms(request):
            path = request.url.path
            if path == "/v1.0/me/calendars":
                return httpx.Response(200, json={"value": [{"id": "cal-1"}]})
            if path.endswith("/calendarView"):
                if "page" not in request.url.params:
                    return httpx.Response(200, json={
                        "value": [{"id": "e1", "subject": "MS 1", "start": {"dateTime": f"{day}T04:00:00"}, "end": {"dateTime": f"{day}T05:00:00"}}],
                        "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendars/cal-1/calendarView?page=2",
                    })
                return httpx.Response(200, json={
                    "value": [{"id": "e2", "subject": "MS 2", "start": {"dateTime": f"{day}T06:00:00"}, "end": {"dateTime": f"{day}T07:00:00"}}],
                    "@odata.nextLink": None,
                })
            return httpx.Response(200, json={"value": []})

        self.providers.transport = httpx.MockTransport(seed_ms)
        self.providers.sync("microsoft")
        ms_saved = self.store.snapshot()["records"]
        self.assertEqual({r["title"] for r in ms_saved}, {"MS 1", "MS 2"})

        for bad_link in (False, 0, "", [], {}):
            with self.subTest(provider="microsoft", bad_link=bad_link):
                def broken_ms(request, link=bad_link):
                    if request.url.path == "/v1.0/me/calendars":
                        return httpx.Response(200, json={"value": [{"id": "cal-1"}]})
                    if request.url.path.endswith("/calendarView"):
                        return httpx.Response(200, json={
                            "value": [{"id": "e1", "subject": "MS 1", "start": {"dateTime": f"{day}T04:00:00"}, "end": {"dateTime": f"{day}T05:00:00"}}],
                            "@odata.nextLink": link,
                        })
                    return httpx.Response(200, json={"value": []})

                self.providers.transport = httpx.MockTransport(broken_ms)
                self.providers.sync("microsoft")
                self.assertEqual(self.store.sync_states()["microsoft"]["state"], "error")
                self.assertEqual(self.store.snapshot()["records"], ms_saved)

        # Seed complete 2-page Google snapshot.
        def seed_google(request):
            if request.url.path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": [{"id": "primary"}]})
            if request.url.path.endswith("/events"):
                if "pageToken" not in request.url.params:
                    return httpx.Response(200, json={
                        "kind": "calendar#events",
                        "items": [{"id": "g1", "summary": "G 1", "start": {"date": day}, "end": {"date": next_day}}],
                        "nextPageToken": "p2",
                    })
                return httpx.Response(200, json={
                    "kind": "calendar#events",
                    "items": [{"id": "g2", "summary": "G 2", "start": {"date": day}, "end": {"date": next_day}}],
                    "nextPageToken": None,
                })
            return httpx.Response(200, json={"kind": "tasks#taskLists", "items": []})

        self.providers.transport = httpx.MockTransport(seed_google)
        self.providers.sync("google")
        g_saved = [r for r in self.store.snapshot()["records"] if r["source"] == "google-calendar"]
        self.assertEqual({r["title"] for r in g_saved}, {"G 1", "G 2"})

        for bad_cursor in (False, 0, "   ", [], {}):
            with self.subTest(provider="google", bad_cursor=bad_cursor):
                def broken_google(request, cursor=bad_cursor):
                    if request.url.path.endswith("/calendarList"):
                        return httpx.Response(200, json={"kind": "calendar#calendarList", "items": [{"id": "primary"}]})
                    if request.url.path.endswith("/events"):
                        return httpx.Response(200, json={
                            "kind": "calendar#events",
                            "items": [{"id": "g1", "summary": "G 1", "start": {"date": day}, "end": {"date": next_day}}],
                            "nextPageToken": cursor,
                        })
                    return httpx.Response(200, json={"kind": "tasks#taskLists", "items": []})

                self.providers.transport = httpx.MockTransport(broken_google)
                self.providers.sync("google")
                self.assertEqual(self.store.sync_states()["google"]["state"], "error")
                current_g = [r for r in self.store.snapshot()["records"] if r["source"] == "google-calendar"]
                self.assertEqual(current_g, g_saved)

        # Valid empty string nextPageToken terminates Google pagination cleanly (AIP-158).
        def empty_cursor_google(request):
            if request.url.path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": [{"id": "primary"}]})
            if request.url.path.endswith("/events"):
                return httpx.Response(200, json={
                    "kind": "calendar#events",
                    "items": [{"id": "g-only", "summary": "G Only", "start": {"date": day}, "end": {"date": next_day}}],
                    "nextPageToken": "",
                })
            return httpx.Response(200, json={"kind": "tasks#taskLists", "items": []})

        self.providers.transport = httpx.MockTransport(empty_cursor_google)
        self.providers.sync("google")
        self.assertEqual(self.store.sync_states()["google"]["state"], "success")
        self.assertEqual(
            [r["title"] for r in self.store.snapshot()["records"] if r["source"] == "google-calendar"],
            ["G Only"],
        )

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
                self.assertEqual(request.url.params.get("showAssigned"), "true")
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

    def test_google_tasks_invalid_ids_malformed_due_and_page2_failure_preserve_snapshot(self):
        self._connect_google()
        phase = {"mode": "seed"}

        def handler(request):
            path = request.url.path
            if path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": []})
            if path.endswith("/lists"):
                return httpx.Response(200, json={"kind": "tasks#taskLists", "items": [{"id": "tl1"}]})
            if path.endswith("/tasks"):
                mode = phase["mode"]
                if mode == "seed":
                    if "pageToken" not in request.url.params:
                        return httpx.Response(200, json={
                            "kind": "tasks#tasks",
                            "items": [{"id": "t1", "title": "Task 1", "due": "2026-12-20T00:00:00.000Z"}],
                            "nextPageToken": "p2",
                        })
                    return httpx.Response(200, json={
                        "kind": "tasks#tasks",
                        "items": [{"id": "t2", "title": "Task 2", "due": "2026-12-21"}],
                    })
                if mode == "page2_fail":
                    if "pageToken" not in request.url.params:
                        return httpx.Response(200, json={
                            "kind": "tasks#tasks",
                            "items": [{"id": "t1", "title": "Task 1"}],
                            "nextPageToken": "p2",
                        })
                    return httpx.Response(503)
                if mode == "missing_id":
                    return httpx.Response(200, json={"kind": "tasks#tasks", "items": [{"title": "No ID"}]})
                if mode == "blank_id":
                    return httpx.Response(200, json={"kind": "tasks#tasks", "items": [{"id": "   ", "title": "Blank ID"}]})
                if mode == "non_str_id":
                    return httpx.Response(200, json={"kind": "tasks#tasks", "items": [{"id": 123, "title": "Int ID"}]})
                return httpx.Response(200, json={"kind": "tasks#tasks", "items": [{"id": "t1", "title": "Bad due", "due": mode}]})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)
        self.providers.sync("google")
        saved = self.store.snapshot()["records"]
        self.assertEqual({(r["title"], r["due"]) for r in saved}, {("Task 1", "2026-12-20"), ("Task 2", "2026-12-21")})

        for mode in (
            "page2_fail", "missing_id", "blank_id", "non_str_id",
            "2026-12-20GARBAGE", "2026-02-30", "2026-12-20T99:00:00Z", "not-a-date", "", 12345,
        ):
            with self.subTest(mode=mode):
                phase["mode"] = mode
                self.providers.sync("google")
                self.assertEqual(self.store.sync_states()["google"]["state"], "error")
                self.assertEqual(self.store.snapshot()["records"], saved)

    def test_google_tasks_includes_assigned_tasks_lifecycle_and_isolation(self):
        self._connect_google()
        seen_params = []
        state = {"phase": "initial"}

        def handler(request):
            path = request.url.path
            if path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": []})
            if path.endswith("/lists"):
                return httpx.Response(200, json={"kind": "tasks#taskLists", "items": [{"id": "tl-main"}]})
            if path.endswith("/tasks"):
                params = request.url.params
                seen_params.append(dict(params))
                # Mimic Google Tasks API: assigned tasks are returned ONLY when showAssigned=true.
                include_assigned = params.get("showAssigned") == "true"
                if "pageToken" not in params:
                    items = [
                        {"id": "ordinary-1", "title": "Ordinary active", "status": "needsAction", "due": "2027-01-07T00:00:00.000Z"},
                    ]
                    if include_assigned:
                        items.append({
                            "id": "assigned-chat",
                            "title": "Chat assigned task",
                            "status": "completed" if state["phase"] == "completed" else "needsAction",
                            "due": "2027-01-09T00:00:00.000Z",
                            "deleted": state["phase"] == "deleted",
                            "assignmentInfo": {"surfaceType": "SPACE", "linkToTask": "https://chat.google.com/room/example"},
                        })
                    return httpx.Response(200, json={"kind": "tasks#tasks", "items": items, "nextPageToken": "p2"})
                items = [
                    {"id": "ordinary-done", "title": "Ordinary completed", "status": "completed", "due": "2027-01-05T00:00:00.000Z"},
                ]
                if include_assigned and state["phase"] != "deleted":
                    items.append({
                        "id": "assigned-doc",
                        "title": "Doc assigned task",
                        "status": "needsAction",
                        "due": "2027-01-11T00:00:00.000Z",
                        "assignmentInfo": {"surfaceType": "DOCUMENT"},
                    })
                return httpx.Response(200, json={"kind": "tasks#tasks", "items": items})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)

        # 1. Initial paginated sync returns ordinary + assigned tasks with showAssigned=true on every page.
        self.providers.sync("google")
        self.assertEqual(len(seen_params), 2)
        for params in seen_params:
            self.assertEqual(params.get("showCompleted"), "true")
            self.assertEqual(params.get("showHidden"), "true")
            self.assertEqual(params.get("showAssigned"), "true")
        records = self.store.snapshot()["records"]
        by_title = {r["title"]: r for r in records}
        self.assertEqual(set(by_title), {"Ordinary active", "Ordinary completed", "Chat assigned task", "Doc assigned task"})
        self.assertEqual((by_title["Chat assigned task"]["due"], by_title["Chat assigned task"]["done"]), ("2027-01-09", False))
        self.assertEqual((by_title["Doc assigned task"]["due"], by_title["Doc assigned task"]["done"]), ("2027-01-11", False))

        # 2. Repeat sync creates no duplicates and preserves exact records.
        self.providers.sync("google")
        repeat = self.store.snapshot()["records"]
        self.assertEqual(repeat, records)
        self.assertEqual(len(repeat), 4)

        # 3. Completing an assigned task updates done=True cleanly.
        state["phase"] = "completed"
        self.providers.sync("google")
        comp = {r["title"]: r for r in self.store.snapshot()["records"]}
        self.assertTrue(comp["Chat assigned task"]["done"])
        self.assertFalse(comp["Doc assigned task"]["done"])

        # 4. Deletion (deleted=True and omitted) removes assigned tasks while retaining ordinary tasks.
        state["phase"] = "deleted"
        self.providers.sync("google")
        remaining = {r["title"] for r in self.store.snapshot()["records"]}
        self.assertEqual(remaining, {"Ordinary active", "Ordinary completed"})

        # 5. Reconnecting a different Google account (google_sub mismatch) clears all prior records safely.
        self.store.connect("google", self.providers.seal({"access_token": "other", "refresh_token": "r2", "expires_at": 9999999999, "scope": "openid https://www.googleapis.com/auth/tasks.readonly", "google_sub": "sub-other"}), keep_records=False)
        self.assertEqual(self.store.snapshot()["records"], [])

    def test_google_event_time_explicit_zone_dst_precedence_and_retention(self):
        self._connect_google()
        day = (date.today() + timedelta(days=1)).isoformat()
        next_day = (date.today() + timedelta(days=2)).isoformat()
        state = {"events": []}

        def handler(request):
            if request.url.path.endswith("/calendarList"):
                return httpx.Response(200, json={"kind": "calendar#calendarList", "items": [{"id": "primary"}]})
            if request.url.path.endswith("/events"):
                return httpx.Response(200, json={"kind": "calendar#events", "items": state["events"]})
            return httpx.Response(200, json={"kind": "tasks#taskLists", "items": []})

        self.providers.transport = httpx.MockTransport(handler)

        # 1. Valid set: naive + Asia/Kolkata, naive cross-midnight LA -> IST, explicit offset precedence (even with conflicting/ambiguous zone), all-day date.
        state["events"] = [
            {
                "id": "naive-ist",
                "summary": "Naive IST",
                "start": {"dateTime": "2027-01-02T10:00:00", "timeZone": "Asia/Kolkata"},
                "end": {"dateTime": "2027-01-02T11:00:00", "timeZone": "Asia/Kolkata"},
            },
            {
                "id": "cross-midnight-la",
                "summary": "LA to IST",
                "start": {"dateTime": "2027-01-01T10:00:00", "timeZone": "America/Los_Angeles"},
                "end": {"dateTime": "2027-01-01T11:00:00", "timeZone": "America/Los_Angeles"},
            },
            {
                "id": "explicit-offset-wins",
                "summary": "Explicit Offset",
                "start": {"dateTime": "2026-11-01T01:30:00-05:00", "timeZone": "America/New_York"},
                "end": {"dateTime": "2026-11-01T02:30:00-05:00", "timeZone": "America/New_York"},
            },
            {
                "id": "explicit-offset-ignores-bad-zone",
                "summary": "Offset Over Bad Zone",
                "start": {"dateTime": "2027-01-02T09:00:00Z", "timeZone": "Invalid/Zone"},
                "end": {"dateTime": "2027-01-02T10:00:00Z", "timeZone": "Invalid/Zone"},
            },
            {
                "id": "all-day",
                "summary": "All Day",
                "start": {"date": day, "timeZone": "Asia/Kolkata"},
                "end": {"date": next_day, "timeZone": "Asia/Kolkata"},
            },
            {
                "id": "dst-summer-ny",
                "summary": "NY Summer",
                "start": {"dateTime": "2026-07-15T10:00:00", "timeZone": "America/New_York"},
                "end": {"dateTime": "2026-07-15T11:00:00", "timeZone": "America/New_York"},
            },
        ]
        self.providers.sync("google")
        self.assertEqual(self.store.sync_states()["google"]["state"], "success")
        saved = self.store.snapshot()["records"]
        by_title = {r["title"]: r for r in saved}
        # 2027-01-02T10:00+05:30 == 2027-01-02T04:30:00.000+00:00
        self.assertEqual(by_title["Naive IST"]["start"], "2027-01-02T04:30:00.000+00:00")
        self.assertEqual(by_title["Naive IST"]["end"], "2027-01-02T05:30:00.000+00:00")
        # 2027-01-01T10:00-08:00 == 2027-01-01T18:00:00.000+00:00 (23:30 IST -> 00:30 IST next day)
        self.assertEqual(by_title["LA to IST"]["start"], "2027-01-01T18:00:00.000+00:00")
        self.assertEqual(by_title["LA to IST"]["end"], "2027-01-01T19:00:00.000+00:00")
        # Explicit offset (-05:00) resolves ambiguous fall-back hour unambiguously (06:30Z).
        self.assertEqual(by_title["Explicit Offset"]["start"], "2026-11-01T06:30:00.000+00:00")
        self.assertEqual(by_title["Offset Over Bad Zone"]["start"], "2027-01-02T09:00:00.000+00:00")
        # All-day stays exact date-only string.
        self.assertEqual((by_title["All Day"]["start"], by_title["All Day"]["end"]), (day, next_day))
        # Summer EDT (-04:00): 10:00 EDT == 14:00Z.
        self.assertEqual(by_title["NY Summer"]["start"], "2026-07-15T14:00:00.000+00:00")

        # 2. Fail-closed cases: missing zone, blank/non-str/unknown zone, DST ambiguous, DST nonexistent, malformed dateTime.
        bad_cases = (
            ("missing_zone", {"dateTime": "2027-01-02T10:00:00"}, {"dateTime": "2027-01-02T11:00:00"}),
            ("blank_zone", {"dateTime": "2027-01-02T10:00:00", "timeZone": "   "}, {"dateTime": "2027-01-02T11:00:00", "timeZone": "   "}),
            ("non_str_zone", {"dateTime": "2027-01-02T10:00:00", "timeZone": 123}, {"dateTime": "2027-01-02T11:00:00", "timeZone": 123}),
            ("unknown_zone", {"dateTime": "2027-01-02T10:00:00", "timeZone": "Mars/Olympus"}, {"dateTime": "2027-01-02T11:00:00", "timeZone": "Mars/Olympus"}),
            ("dst_ambiguous", {"dateTime": "2026-11-01T01:30:00", "timeZone": "America/New_York"}, {"dateTime": "2026-11-01T02:30:00", "timeZone": "America/New_York"}),
            ("dst_nonexistent", {"dateTime": "2026-03-08T02:30:00", "timeZone": "America/New_York"}, {"dateTime": "2026-03-08T03:30:00", "timeZone": "America/New_York"}),
            ("date_only_in_datetime", {"dateTime": "2027-01-02", "timeZone": "Asia/Kolkata"}, {"dateTime": "2027-01-03", "timeZone": "Asia/Kolkata"}),
            ("bad_datetime", {"dateTime": "2027-01-02Tbad", "timeZone": "Asia/Kolkata"}, {"dateTime": "2027-01-02T11:00:00", "timeZone": "Asia/Kolkata"}),
            ("empty_bounds", {}, {}),
        )
        for label, start_obj, end_obj in bad_cases:
            with self.subTest(case=label):
                state["events"] = [{"id": f"bad-{label}", "summary": "Bad", "start": start_obj, "end": end_obj}]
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

        # Valid ICS served with mislabeled octet-stream content-type still imports cleanly.
        self.providers.transport = httpx.MockTransport(
            lambda _req: httpx.Response(200, headers={"content-type": "application/octet-stream"}, text=ics)
        )
        self.assertEqual(len(self.providers.bennett_events(ZoneInfo("Asia/Kolkata"), BENNETT_URL)), 2)

        # Representative mislabeled HTML bodies (octet-stream, text/plain, missing header, UTF-8 BOM, <head>/<body>).
        html_cases = (
            ({"content-type": "application/octet-stream"}, b"  <!DOCTYPE html><html>Login</html>"),
            ({"content-type": "text/plain"}, b"\xef\xbb\xbf<!doctype html><html>SSO</html>"),
            ({}, b"<HTML><BODY>Sign in</BODY></HTML>"),
            ({"content-type": "text/calendar"}, b"  <head><title>Error</title></head>"),
            ({"content-type": "text/html; charset=utf-8"}, ics.encode()),
        )
        for headers, body in html_cases:
            with self.subTest(headers=headers, body=body[:24]):
                self.providers.transport = httpx.MockTransport(
                    lambda _req, h=headers, b=body: httpx.Response(200, headers=h, content=b)
                )
                self.providers.sync("bennett")
                self.assertEqual(self.store.sync_states()["bennett"]["state"], "error")
                self.assertIn("web page", self.store.sync_states()["bennett"]["error"])
                self.assertEqual(self.store.snapshot()["records"], saved)

        # Malformed/empty/truncated ICS preserves prior calendar.
        for label, bad_body in (
            ("empty", b""),
            ("truncated", b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nSUMMARY:Cut"),
            ("invalid_dtstart", b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:BAD\r\nSUMMARY:Bad\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"),
        ):
            with self.subTest(malformed=label):
                self.providers.transport = httpx.MockTransport(
                    lambda _req, b=bad_body: httpx.Response(200, headers={"content-type": "text/calendar"}, content=b)
                )
                self.providers.sync("bennett")
                self.assertEqual(self.store.sync_states()["bennett"]["state"], "error")
                self.assertEqual(self.store.snapshot()["records"], saved)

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

    def test_google_due_date_strict_rfc3339_leap_days_and_assigned_snapshot_safety(self):
        self._connect_google()
        from backend.models import Preferences
        # 1. Valid formats extract exact YYYY-MM-DD without shifting across UTC- or UTC+ user zones.
        for user_zone in ("America/New_York", "Asia/Kolkata", "UTC"):
            prefs = self.store.read_preferences()
            self.store.preferences(Preferences(**{**prefs, "timezone": user_zone}))
            tasks = [
                {"id": "no-due", "title": "No due"},
                {"id": "date-only", "title": "Date only", "due": "2027-01-09"},
                {"id": "leap-ok", "title": "Leap date", "due": "2028-02-29"},
                {"id": "leap-ts", "title": "Leap ts", "due": "2028-02-29T00:00:00.000Z"},
                {"id": "utc-mid", "title": "UTC midnight", "due": "2027-01-09T00:00:00.000Z"},
                {"id": "ist-late", "title": "IST late", "due": "2027-01-09T23:30:00+05:30"},
                {"id": "pst-early", "title": "PST early", "due": "2027-01-09T01:00:00-08:00"},
                {"id": "max-pos-offset", "title": "Max +23:59", "due": "2027-01-09T12:00:00+23:59"},
                {"id": "max-neg-offset", "title": "Max -23:59", "due": "2027-01-09T12:00:00-23:59"},
                {"id": "assigned", "title": "Assigned due", "due": "2027-01-12T00:00:00.000Z", "assignmentInfo": {"surfaceType": "SPACE"}},
            ]

            def seed(request, items=tasks):
                if request.url.path.endswith("/calendarList"):
                    return httpx.Response(200, json={"kind": "calendar#calendarList", "items": []})
                if request.url.path.endswith("/lists"):
                    return httpx.Response(200, json={"kind": "tasks#taskLists", "items": [{"id": "tl1"}]})
                if request.url.path.endswith("/tasks"):
                    self.assertEqual(request.url.params.get("showAssigned"), "true")
                    return httpx.Response(200, json={"kind": "tasks#tasks", "items": items})
                self.fail(str(request.url))

            with self.subTest(user_zone=user_zone):
                self.providers.transport = httpx.MockTransport(seed)
                self.providers.sync("google")
                self.assertEqual(self.store.sync_states()["google"]["state"], "success")
                by_title = {r["title"]: r["due"] for r in self.store.snapshot()["records"]}
                self.assertEqual(by_title, {
                    "No due": None,
                    "Date only": "2027-01-09",
                    "Leap date": "2028-02-29",
                    "Leap ts": "2028-02-29",
                    "UTC midnight": "2027-01-09",
                    "IST late": "2027-01-09",
                    "PST early": "2027-01-09",
                    "Max +23:59": "2027-01-09",
                    "Max -23:59": "2027-01-09",
                    "Assigned due": "2027-01-12",
                })

        saved = self.store.snapshot()["records"]

        # 2. Strict rejection (including offset-free AUD-06 case and invalid leap days) preserves prior snapshot.
        invalid_dues = (
            "2027-01-02T09:00:00",          # AUD-06: offset-free timestamp
            "2027-01-02T09:00Z",            # missing seconds
            "2027-01-02t09:00:00z",         # lowercase separators
            "2027-01-02 09:00:00Z",         # space separator
            "2027-01-02T09:00:00+05",       # incomplete offset
            "2027-01-02T09:00:00+05:60",    # invalid offset minutes
            "2027-01-02T09:00:00+00:99",    # invalid offset minutes
            "2027-01-02T09:00:00-01:75",    # invalid negative offset minutes
            "2027-01-02T09:00:00+24:00",    # invalid offset hour boundary
            "2027-01-02T09:00:00-24:00",    # invalid negative offset hour boundary
            "2027-01-02T09:00:00+25:00",    # out-of-range offset
            "2027-01-02Tbad",               # malformed time
            "2027-02-29",                   # invalid non-leap day
            "2027-02-29T00:00:00Z",         # invalid non-leap timestamp
            "2100-02-29T00:00:00Z",         # century non-leap year
            "2026-02-30",                   # impossible day
            "2027-1-5",                     # non-zero-padded date
            "2027-01-02GARBAGE",            # trailing garbage
            "",
            "   ",
            12345,
            True,
            {},
        )
        for bad_due in invalid_dues:
            with self.subTest(bad_due=bad_due):
                def broken(request, val=bad_due):
                    if request.url.path.endswith("/calendarList"):
                        return httpx.Response(200, json={"kind": "calendar#calendarList", "items": []})
                    if request.url.path.endswith("/lists"):
                        return httpx.Response(200, json={"kind": "tasks#taskLists", "items": [{"id": "tl1"}]})
                    return httpx.Response(200, json={"kind": "tasks#tasks", "items": [
                        {"id": "ordinary-ok", "title": "Valid", "due": "2027-01-09T00:00:00.000Z"},
                        {"id": "assigned-bad", "title": "Bad", "due": val, "assignmentInfo": {"surfaceType": "SPACE"}},
                    ]})

                self.providers.transport = httpx.MockTransport(broken)
                self.providers.sync("google")
                self.assertEqual(self.store.sync_states()["google"]["state"], "error")
                self.assertEqual(self.store.snapshot()["records"], saved)


if __name__ == "__main__":
    unittest.main()
