"""Synthetic regression tests for integration readiness gaps (no live accounts or COM)."""

import json
import os
import subprocess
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
from backend.connectors import outlook_desktop
from backend.connectors.outlook_desktop import DesktopOutlookError, desktop_request
from backend.connectors.outlook_desktop_worker import (
    DELIVERY_TIME,
    MAX_EVENTS,
    MAX_MESSAGES,
    DesktopUnavailable,
    bennett_address,
    collect_calendar,
    collect_messages,
    collect_tasks,
    handle_request,
    select_account,
)
from backend.providers import Providers, graph_due_date
from backend.store import Store


class FakeCollection:
    """Minimal COM Items collection double for unit testing worker logic."""

    def __init__(self, rows):
        self._rows = list(rows)
        self._index = -1
        self.IncludeRecurrences = False
        self.sorts = []
        self.filters = []

    def Sort(self, field, descending=False):
        self.sorts.append((field, descending))

    def Restrict(self, query):
        self.filters.append(query)
        return self

    def GetFirst(self):
        self._index = 0
        return self._rows[0] if self._rows else None

    def GetNext(self):
        self._index += 1
        return self._rows[self._index] if self._index < len(self._rows) else None


class FakeFolder:
    def __init__(self, rows):
        self.Items = FakeCollection(rows)


class FakePropertyAccessor:
    def __init__(self, values):
        self._values = values

    def GetProperty(self, tag):
        return self._values[tag]


def fake_appointment(
    entry_id,
    subject,
    start_utc,
    end_utc,
    *,
    recurring=False,
    all_day=False,
    busy_status=2,
    meeting_status=0,
    location="Room 101",
    item_class=26,
):
    return SimpleNamespace(
        Class=item_class,
        EntryID=entry_id,
        Subject=subject,
        StartUTC=start_utc.replace(tzinfo=None),
        EndUTC=end_utc.replace(tzinfo=None),
        Start=start_utc.replace(tzinfo=None),
        End=end_utc.replace(tzinfo=None),
        AllDayEvent=all_day,
        BusyStatus=busy_status,
        MeetingStatus=meeting_status,
        Location=location,
        IsRecurring=recurring,
    )


class ClassicOutlookWorkerTests(unittest.TestCase):
    """Covers backend/connectors/outlook_desktop_worker.py (previously 0% direct coverage)."""

    def test_bennett_address_allowlist(self):
        self.assertEqual(bennett_address("  Student@Bennett.Edu.IN "), "student@bennett.edu.in")
        self.assertEqual(bennett_address("a@mail.bennett.edu.in"), "a@mail.bennett.edu.in")
        for rejected in (
            "",
            "student@gmail.com",
            "student@evil-bennett.edu.in",
            "student@bennett.edu.in.evil.com",
            "two words@bennett.edu.in",
            "missing-local@bennett.edu.in@evil.com",
        ):
            with self.subTest(value=rejected):
                self.assertEqual(bennett_address(rejected), "")

    def test_select_account_requires_unique_match(self):
        one = SimpleNamespace(SmtpAddress="a@bennett.edu.in")
        two = SimpleNamespace(SmtpAddress="b@bennett.edu.in")
        other = SimpleNamespace(SmtpAddress="personal@example.test")
        session_one = SimpleNamespace(Accounts=[other, one])
        address, chosen = select_account(session_one)
        self.assertEqual((address, chosen), ("a@bennett.edu.in", one))

        session_two = SimpleNamespace(Accounts=[one, two])
        with self.assertRaises(DesktopUnavailable):
            select_account(session_two)
        address, chosen = select_account(session_two, "b@bennett.edu.in")
        self.assertEqual((address, chosen), ("b@bennett.edu.in", two))

    def test_collect_calendar_disambiguates_recurrences_and_flags_cancelled(self):
        window_start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        window_end = datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc)
        first = fake_appointment(
            "series-1", "CS101",
            datetime(2026, 12, 2, 4, 0), datetime(2026, 12, 2, 5, 0),
            recurring=True, busy_status=0,
        )
        second = fake_appointment(
            "series-1", "CS101",
            datetime(2026, 12, 9, 4, 0), datetime(2026, 12, 9, 5, 0),
            recurring=True, meeting_status=5,
        )
        outside = fake_appointment(
            "old-1", "Old",
            datetime(2026, 11, 1, 4, 0), datetime(2026, 11, 1, 5, 0),
        )
        non_appt = fake_appointment(
            "mail-1", "Ignored",
            datetime(2026, 12, 3, 4, 0), datetime(2026, 12, 3, 5, 0),
            item_class=43,
        )
        folder = FakeFolder([first, second, outside, non_appt])
        rows = collect_calendar(folder, window_start, window_end, lambda dt: dt.strftime("%Y-%m-%d %H:%M"))
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertTrue(rows[0]["id"].startswith("series-1:"))
        self.assertEqual(rows[0]["showAs"], "free")
        self.assertFalse(rows[0]["isCancelled"])
        self.assertTrue(rows[1]["isCancelled"])
        self.assertTrue(folder.Items.IncludeRecurrences)

    def test_collect_calendar_rejects_reversed_times_and_read_limit(self):
        window_start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        window_end = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
        reversed_item = fake_appointment(
            "bad-1", "Reversed",
            datetime(2026, 12, 1, 10, 0), datetime(2026, 12, 1, 9, 0),
        )
        with self.assertRaisesRegex(DesktopUnavailable, "reversed appointment"):
            collect_calendar(FakeFolder([reversed_item]), window_start, window_end, str)

        too_many = [
            fake_appointment(f"e-{i}", "Item", datetime(2026, 12, 1, 10, 0), datetime(2026, 12, 1, 11, 0))
            for i in range(MAX_EVENTS + 1)
        ]
        with self.assertRaisesRegex(DesktopUnavailable, "read limit"):
            collect_calendar(FakeFolder(too_many), window_start, window_end, str)

    def test_collect_tasks_filters_sentinel_dates_and_non_tasks(self):
        rows = [
            SimpleNamespace(Class=48, EntryID="t1", Subject="Lab report", DueDate=datetime(2026, 12, 20), Complete=False),
            SimpleNamespace(Class=48, EntryID="t2", Subject="No due date", DueDate=datetime(4501, 1, 1), Complete=True),
            SimpleNamespace(Class=26, EntryID="e1", Subject="Not a task", DueDate=datetime(2026, 12, 20), Complete=False),
        ]
        result = collect_tasks(FakeFolder(rows))
        self.assertEqual(result, [
            {"id": "t1", "title": "Lab report", "due": "2026-12-20", "done": False},
            {"id": "t2", "title": "No due date", "due": None, "done": True},
        ])

    def test_collect_messages_enforces_cutoff_and_cap(self):
        cutoff = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)
        messages = [
            SimpleNamespace(
                Class=43,
                EntryID=f"m-{i}",
                Subject=f"Subject {i}",
                SenderName="Faculty",
                UnRead=(i % 2 == 0),
                PropertyAccessor=FakePropertyAccessor({DELIVERY_TIME: datetime(2026, 12, 20, 12, 0)}),
            )
            for i in range(MAX_MESSAGES + 5)
        ]
        messages.insert(
            3,
            SimpleNamespace(
                Class=43,
                EntryID="old",
                Subject="Too old",
                SenderName="Faculty",
                UnRead=False,
                PropertyAccessor=FakePropertyAccessor({DELIVERY_TIME: datetime(2026, 12, 1, 0, 0)}),
            ),
        )
        rows = collect_messages(FakeFolder(messages), cutoff)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["id"] != "old" for row in rows))

        recent_only = [m for m in messages if m.EntryID != "old"]
        self.assertEqual(len(collect_messages(FakeFolder(recent_only), cutoff)), MAX_MESSAGES)

    def test_handle_request_rejects_bad_inputs_and_handles_missing_tasks_folder(self):
        cal_folder = FakeFolder([])

        class FakeStore:
            def GetDefaultFolder(self, folder_id):
                if folder_id == 9:
                    return cal_folder
                if folder_id == 13:
                    raise RuntimeError("No local tasks store")
                raise AssertionError(folder_id)

        account = SimpleNamespace(SmtpAddress="student@bennett.edu.in", DeliveryStore=FakeStore())
        app = SimpleNamespace(Session=SimpleNamespace(Accounts=[account], Offline=False))

        with self.assertRaisesRegex(DesktopUnavailable, "Bennett email"):
            handle_request(app, {"action": "read", "account": "other@example.test"}, str)
        with self.assertRaisesRegex(DesktopUnavailable, "Unsupported Outlook"):
            handle_request(app, {"action": "delete"}, str)
        with self.assertRaisesRegex(DesktopUnavailable, "bounded Outlook"):
            handle_request(
                app,
                {"action": "read", "start": "2025-01-01T00:00:00Z", "end": "2027-01-01T00:00:00Z"},
                str,
            )

        snapshot = handle_request(
            app,
            {"action": "read", "start": "2026-12-01T00:00:00Z", "end": "2026-12-10T00:00:00Z"},
            str,
        )
        self.assertEqual(snapshot["account"], "student@bennett.edu.in")
        self.assertIsNone(snapshot["tasks"])
        self.assertEqual(snapshot["events"], [])

    def test_desktop_request_sanitizes_unlisted_worker_errors(self):
        def fake_runner(*_args, **_kwargs):
            return subprocess.CompletedProcess(
                args=[], returncode=1, stdout=json.dumps({"error": "Sensitive COM traceback detail"}), stderr="",
            )

        with patch.object(outlook_desktop.sys, "platform", "win32"), \
                patch.object(outlook_desktop, "classic_outlook_installed", return_value=True), \
                patch.object(outlook_desktop, "find_spec", return_value=object()):
            with self.assertRaises(DesktopOutlookError) as ctx:
                desktop_request("read", runner=fake_runner)
        self.assertNotIn("Sensitive COM", str(ctx.exception))
        self.assertIn("Classic Outlook could not refresh", str(ctx.exception))


class MicrosoftTodoTimezoneRegressionTests(unittest.TestCase):
    """Covers Microsoft Graph Prefer header scoping and To Do dueDateTime normalization."""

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
        self.config.microsoft_id = "fixture"
        self.config.microsoft_secret = "fixture"
        self.store = Store(self.config.db)
        self.store.init()
        self.providers = Providers(self.config, self.store)

    def _run_microsoft_feeds(self, access, tasks_payload=None, zone_name="Asia/Kolkata"):
        captured_prefer = {}
        payload = tasks_payload if tasks_payload is not None else [{
            "id": "todo-1",
            "title": "Submit lab sheet",
            "status": "notStarted",
            "dueDateTime": {"dateTime": "2026-12-19T18:30:00.0000000", "timeZone": "UTC"},
        }]

        def handler(request):
            path = request.url.path
            if path == "/v1.0/me/calendars":
                captured_prefer["calendars"] = request.headers.get("Prefer")
                return httpx.Response(200, json={"value": [{"id": "cal-1"}]})
            if path.endswith("/cal-1/calendarView"):
                captured_prefer["calendarView"] = request.headers.get("Prefer")
                return httpx.Response(200, json={"value": []})
            if path == "/v1.0/me/todo/lists":
                captured_prefer["lists"] = request.headers.get("Prefer")
                return httpx.Response(200, json={"value": [{"id": "list-1"}]})
            if path.endswith("/list-1/tasks"):
                captured_prefer["tasks"] = request.headers.get("Prefer")
                return httpx.Response(200, json={"value": payload})
            self.fail(str(request.url))

        transport = httpx.MockTransport(handler)
        with httpx.Client(transport=transport, headers={"Authorization": "Bearer fixture"}) as client:
            feeds = self.providers.microsoft_feeds(client, ZoneInfo(zone_name), access)
        return feeds, captured_prefer

    def test_outlook_prefer_header_is_scoped_to_calendar_requests(self):
        expected_prefer = 'outlook.timezone="UTC", IdType="ImmutableId"'
        _, with_cal = self._run_microsoft_feeds({"calendar": True, "tasks": True})
        self.assertEqual(with_cal["calendars"], expected_prefer)
        self.assertEqual(with_cal["calendarView"], expected_prefer)
        self.assertIsNone(with_cal["lists"])
        self.assertIsNone(with_cal["tasks"])

        _, without_cal = self._run_microsoft_feeds({"calendar": False, "tasks": True})
        self.assertIsNone(without_cal["lists"])
        self.assertIsNone(without_cal["tasks"])

    def test_todo_due_datetime_utc_and_zone_normalization_both_connection_modes(self):
        ist = ZoneInfo("Asia/Kolkata")
        ny = ZoneInfo("America/New_York")
        cases = (
            ("utc_ist_midnight", {"dateTime": "2026-12-19T18:30:00.0000000", "timeZone": "UTC"}, ist, "2026-12-20"),
            ("utc_z_offset", {"dateTime": "2026-12-19T18:30:00Z"}, ist, "2026-12-20"),
            ("iana_ist", {"dateTime": "2026-12-19T23:00:00.0000000", "timeZone": "Asia/Kolkata"}, ist, "2026-12-19"),
            ("windows_ist", {"dateTime": "2026-12-19T23:00:00.0000000", "timeZone": "India Standard Time"}, ist, "2026-12-19"),
            ("windows_ist_padded", {"dateTime": "2026-12-20T00:00:00.0000000", "timeZone": " India Standard Time "}, ny, "2026-12-19"),
            ("windows_est_to_ist", {"dateTime": "2026-12-20T00:00:00.0000000", "timeZone": "Eastern Standard Time"}, ist, "2026-12-20"),
            ("windows_pst_to_ist", {"dateTime": "2026-12-20T20:00:00.0000000", "timeZone": "Pacific Standard Time"}, ist, "2026-12-21"),
            ("utc_instant_to_new_york", {"dateTime": "2026-12-20T00:00:00.0000000", "timeZone": "UTC"}, ny, "2026-12-19"),
            ("date_only_ist", {"dateTime": "2026-12-20"}, ist, "2026-12-20"),
            ("date_only_utc_not_shifted_ny", {"dateTime": "2026-12-20", "timeZone": "UTC"}, ny, "2026-12-20"),
            ("date_only_est_not_shifted_ist", {"dateTime": "2026-12-20", "timeZone": "Eastern Standard Time"}, ist, "2026-12-20"),
            ("unknown_zone_fallback_ist", {"dateTime": "2026-12-20T23:30:00.0000000", "timeZone": "Mars/Olympus"}, ist, "2026-12-20"),
            ("custom_zone_fallback_ny", {"dateTime": "2026-12-20T23:30:00.0000000", "timeZone": "Customized Time Zone"}, ny, "2026-12-20"),
            ("missing_zone_fallback", {"dateTime": "2026-12-20T00:00:00.0000000"}, ist, "2026-12-20"),
            ("missing_due", None, ist, None),
            ("empty_dict_due", {}, ist, None),
            ("null_datetime", {"dateTime": None, "timeZone": "UTC"}, ist, None),
        )
        for label, value, zone, expected in cases:
            with self.subTest(case=label):
                self.assertEqual(graph_due_date(value, zone), expected)

        for mode_label, access in (
            ("calendar_plus_tasks", {"calendar": True, "tasks": True}),
            ("tasks_only", {"calendar": False, "tasks": True}),
        ):
            with self.subTest(mode=mode_label):
                feeds, _ = self._run_microsoft_feeds(access)
                task = next(iter(feeds["outlook-tasks"].values()))
                self.assertEqual(task.due, "2026-12-20")

    def test_malformed_due_datetime_raises_and_preserves_previous_snapshot(self):
        for bad in (
            "2026-12-20",
            {"dateTime": ""},
            {"dateTime": "not-a-date"},
            {"dateTime": "not-a-date", "timeZone": "Mars/Olympus"},
            {"dateTime": "2026-02-30"},
            {"dateTime": "20261220"},
            {"dateTime": "2026-12-20 00:00:00"},
            {"dateTime": 12345},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                graph_due_date(bad, ZoneInfo("Asia/Kolkata"))

        payload = [{
            "id": "todo-1",
            "title": "Submit lab sheet",
            "status": "notStarted",
            "dueDateTime": {"dateTime": "2026-12-19T18:30:00.0000000", "timeZone": "UTC"},
        }]
        token = self.providers.seal({
            "access_token": "fixture",
            "refresh_token": "refresh",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": "Calendars.ReadBasic Tasks.Read",
        })
        self.store.connect("microsoft", token)

        def handler(request):
            path = request.url.path
            if path == "/v1.0/me/calendars":
                return httpx.Response(200, json={"value": []})
            if path == "/v1.0/me/todo/lists":
                return httpx.Response(200, json={"value": [{"id": "list-1"}]})
            if path.endswith("/list-1/tasks"):
                return httpx.Response(200, json={"value": payload})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)
        self.providers.sync("microsoft")
        first = self.store.snapshot()["records"]
        self.assertEqual([r["due"] for r in first], ["2026-12-20"])

        # Subsequent sync with malformed dueDateTime fails safely and keeps prior record.
        payload[0]["dueDateTime"] = {"dateTime": "not-a-timestamp", "timeZone": "UTC"}
        self.providers.sync("microsoft")
        self.assertEqual(self.store.sync_states()["microsoft"]["state"], "error")
        self.assertEqual(self.store.snapshot()["records"], first)

    def test_repeated_sync_does_not_shift_due_date_or_advance_revision(self):
        token = self.providers.seal({
            "access_token": "fixture",
            "refresh_token": "refresh",
            "expires_at": datetime.now(timezone.utc).timestamp() + 3600,
            "scope": "Calendars.ReadBasic Tasks.Read",
        })
        self.store.connect("microsoft", token)

        def handler(request):
            path = request.url.path
            if path == "/v1.0/me/calendars":
                return httpx.Response(200, json={"value": []})
            if path == "/v1.0/me/todo/lists":
                return httpx.Response(200, json={"value": [{"id": "list-1"}]})
            if path.endswith("/list-1/tasks"):
                return httpx.Response(200, json={"value": [{
                    "id": "todo-1",
                    "title": "Submit lab sheet",
                    "status": "notStarted",
                    "dueDateTime": {"dateTime": "2026-12-19T18:30:00.0000000", "timeZone": "UTC"},
                }]})
            self.fail(str(request.url))

        self.providers.transport = httpx.MockTransport(handler)
        self.providers.sync("microsoft")
        initial_snapshot = self.store.snapshot()
        self.assertEqual([r["due"] for r in initial_snapshot["records"]], ["2026-12-20"])

        for _ in range(3):
            self.providers.sync("microsoft")
            current = self.store.snapshot()
            self.assertEqual([r["due"] for r in current["records"]], ["2026-12-20"])
            self.assertEqual(current["revision"], initial_snapshot["revision"])
            self.assertEqual(self.store.sync_states()["microsoft"]["imported"], 0)
            self.assertEqual(self.store.sync_states()["microsoft"]["updated"], 0)


if __name__ == "__main__":
    unittest.main()
