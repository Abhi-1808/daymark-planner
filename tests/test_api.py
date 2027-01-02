import json
import os
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.campus import parse_week
from backend.config import Settings
from backend.connectors.camo import (
    CamuError,
    connect_browser_session,
    fetch_weeks,
    login,
    parse_timetable,
)
from backend.main import create_app
from backend.models import Record
from backend.providers import ProviderError, Providers
from backend.store import Store
from backend.transfer import parse_ics

ORIGIN = "http://localhost:8000"


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {
            "DAYMARK_ORIGIN": ORIGIN, "DAYMARK_DB": str(Path(self.temp.name) / "daymark.sqlite3"),
            "DAYMARK_SYNC_SECONDS": "0", "DAYMARK_PASSWORD": "", "DAYMARK_CAMU_FILE": "",
            "DAYMARK_BENNETT_ICS": "", "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
            "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "",
            "DAYMARK_MICROSOFT_CLIENT_ID": "", "DAYMARK_MICROSOFT_CLIENT_SECRET": "", "DAYMARK_TOKEN_KEY": "",
            "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": "",
        }):
            self.config = Settings()

    def client(self, transport=None):
        return TestClient(create_app(self.config, transport), base_url=ORIGIN, headers={"Origin": ORIGIN})

    def test_record_lifecycle_persistence_and_separate_sources(self):
        with self.client() as client:
            created = client.post("/api/records", json={"kind": "task", "title": "DBMS notes", "due": "2026-11-26"}).json()
            record = {k: v for k, v in created.items() if k not in ("source", "id")}
            record["done"] = True
            self.assertEqual(client.put(f"/api/records/{created['id']}", json=record).status_code, 200)
        with self.client() as client:
            data = client.get("/api/workspace").json()
            self.assertTrue(data["records"][0]["done"])
            self.assertEqual(client.delete(f"/api/records/{created['id']}").status_code, 200)
            self.assertEqual(client.get("/api/workspace").json()["records"], [])

    def test_authentication_origin_and_host_checks(self):
        self.config.password = " a test password "
        with self.client() as client:
            self.assertEqual(client.get("/api/workspace").status_code, 401)
            self.assertEqual(client.post("/api/login", json={"password": self.config.password.strip()}).status_code, 401)
            login = client.post("/api/login", json={"password": self.config.password})
            self.assertIn("HttpOnly", login.headers["set-cookie"])
            self.assertEqual(client.post("/api/demo", headers={"Origin": "http://example.com"}).status_code, 403)
            self.assertEqual(client.get("/api/workspace", headers={"Host": "example.com"}).status_code, 400)
            self.assertEqual(client.get("/api/workspace").headers["cache-control"], "no-store")
            self.assertEqual(client.post("/api/logout").status_code, 200)
            self.assertEqual(client.get("/api/workspace").status_code, 401)

    def test_import_is_atomic_repeatable_read_only_and_export_safe(self):
        with self.client() as client:
            path = "/api/import/camu?format=csv"
            content = b"kind,title,course,due,external_id\ntask,=2+3,CSE245,2026-11-27,task1\n"
            invalid = content + b"task,Bad,CSE245,not-a-date,task2\n"
            bad = client.post(path, content=invalid)
            self.assertEqual(bad.status_code, 422)
            self.assertIn("CSV row 3", bad.json()["detail"])
            self.assertEqual(client.get("/api/workspace").json()["records"], [])
            self.assertEqual(client.post(path, content=content).json()["count"], 1)
            original = client.get("/api/workspace").json()
            self.assertEqual(client.post(path, content=content).status_code, 200)
            self.assertEqual(client.get("/api/workspace").json()["revision"], original["revision"])
            record = original["records"][0]
            self.assertEqual(client.delete(f"/api/records/{record['id']}").status_code, 404)
            export = client.get("/api/export.csv")
            self.assertIn("'=2+3", export.text)
            self.assertEqual(client.post("/api/import/csv?format=csv", content=export.content).status_code, 200)
            self.assertEqual([r["title"] for r in client.get("/api/workspace").json()["records"]], ["=2+3", "=2+3"])

    def test_plan_rejects_stale_or_repeated_confirmation(self):
        with self.client() as client:
            first = datetime.now(timezone.utc) + timedelta(hours=1)
            block = {"kind": "event", "title": "Review SQL", "category": "study",
                     "start": first.isoformat(), "end": (first + timedelta(minutes=30)).isoformat()}
            revision = client.get("/api/workspace").json()["revision"]
            now = int(time.time() * 1000)
            payload = {"revision": revision, "created": now, "blocks": [block]}
            self.assertEqual(client.post("/api/plan", json={**payload, "created": now - 310000}).status_code, 409)
            self.assertEqual(client.post("/api/plan", json={**payload, "blocks": [block, block]}).status_code, 422)
            self.assertEqual(client.post("/api/plan", json=payload).json()["count"], 1)
            self.assertEqual(client.post("/api/plan", json=payload).status_code, 409)
            self.assertEqual(len(client.get("/api/workspace").json()["records"]), 1)

    def test_oauth_state_refresh_and_failed_sync_preserve_last_data(self):
        self.config.key = Fernet.generate_key().decode()
        self.config.google_id = "test-client"
        self.config.google_secret = "test-secret"
        state = {"broken": False, "requests": []}

        def handler(request):
            state["requests"].append(request)
            path = request.url.path
            if path == "/token":
                grant = parse_qs(request.content.decode())
                if grant["grant_type"] == ["authorization_code"]:
                    self.assertIn("code_verifier", grant)
                    return httpx.Response(200, json={"access_token": "live", "refresh_token": "refresh", "expires_in": 1})
                self.assertEqual(grant["refresh_token"], ["refresh"])
                return httpx.Response(200, json={"access_token": "renewed", "expires_in": 3600})
            if request.url.host == "openidconnect.googleapis.com":
                return httpx.Response(200, json={"sub": "google-user"})
            if path.endswith("/calendarList"):
                if state["broken"]:
                    return httpx.Response(503, json={})
                if "pageToken" not in request.url.params:
                    return httpx.Response(200, json={"items": [], "nextPageToken": "second"})
                return httpx.Response(200, json={"items": [{"id": "primary"}]})
            if path.endswith("/events"):
                return httpx.Response(200, json={"items": [{"id": "event", "summary": "Remote event",
                    "start": {"date": "2026-11-27"}, "end": {"date": "2026-11-28"}}]})
            if path.endswith("/lists"):
                return httpx.Response(200, json={"items": [{"id": "list"}]})
            if path.endswith("/tasks"):
                return httpx.Response(200, json={"items": [{"id": "task", "title": "Remote task",
                    "due": "2026-11-27T00:00:00Z", "status": "completed"}]})
            self.fail(str(request.url))

        with self.client(httpx.MockTransport(handler)) as client:
            result = client.post("/api/connections/google/start").json()
            query = parse_qs(urlsplit(result["url"]).query)
            self.assertEqual(query["code_challenge_method"], ["S256"])
            self.assertEqual(query["prompt"], ["select_account consent"])
            self.assertEqual(query["access_type"], ["offline"])
            endpoint = "/api/connections/google/callback"
            self.assertEqual(client.get(endpoint, params={"code": "yes", "state": "wrong"}).status_code, 400)
            valid = {"code": "yes", "state": query["state"][0]}
            response = client.get(endpoint, params=valid, follow_redirects=False)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(client.get(endpoint, params=valid).status_code, 400)
            workspace = client.get("/api/workspace").json()
            self.assertEqual({row["source"] for row in workspace["records"]}, {"google-calendar", "google-tasks"})
            stored_token = json.loads(Fernet(self.config.key).decrypt(
                Store(self.config.db).connection("google")["token"].encode()))
            self.assertEqual(stored_token["google_sub"], "google-user")
            self.assertNotIn("access_token", client.get("/api/workspace").text)
            cipher = Store(self.config.db).connection("google")["token"]
            self.assertNotIn("refresh", cipher)
            state["broken"] = True
            self.assertTrue(client.post("/api/connections/google/sync").json()["error"])
            self.assertEqual(client.get("/api/workspace").json()["records"], workspace["records"])
            self.assertEqual(client.delete("/api/connections/google").status_code, 200)
            self.assertEqual(client.get("/api/workspace").json()["records"], [])

    def test_desktop_google_client_imports_and_reuses_its_local_key(self):
        install_dir = Path(self.temp.name)
        local_app_data = install_dir / "app-data"
        client_file = install_dir / "google-desktop-client.json"
        client_file.write_text(json.dumps({"installed": {"client_id": "desktop-client", "client_secret": "desktop-credential"}}), encoding="utf-8")
        with patch("backend.config.ROOT", install_dir), patch.dict(os.environ, {
            "DAYMARK_ORIGIN": ORIGIN, "LOCALAPPDATA": str(local_app_data), "DAYMARK_SYNC_SECONDS": "0",
            "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "", "DAYMARK_TOKEN_KEY": "",
            "DAYMARK_PASSWORD": "", "DAYMARK_BENNETT_ICS": "", "DAYMARK_CAMU_FILE": "",
        }):
            os.environ.pop("DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE", None)
            os.environ.pop("DAYMARK_DB", None)
            self.config = Settings()
        self.assertTrue(self.config.google_desktop)
        self.assertFalse(self.config.key)
        self.assertEqual(self.config.db, local_app_data / "Daymark" / "daymark.sqlite3")
        callback = "/api/connections/google/callback"

        def handler(request):
            if request.url.path == "/token":
                grant = parse_qs(request.content.decode())
                self.assertEqual(grant["client_id"], ["desktop-client"])
                self.assertEqual(grant["redirect_uri"], [ORIGIN + callback])
                self.assertIn("code_verifier", grant)
                return httpx.Response(200, json={"access_token": "desktop-access", "refresh_token": "desktop-refresh"})
            if request.url.host == "openidconnect.googleapis.com":
                return httpx.Response(200, json={"sub": "desktop-user"})
            self.assertEqual(request.headers["Authorization"], "Bearer desktop-access")
            return httpx.Response(200, json={"items": []})

        transport = httpx.MockTransport(handler)
        with self.client(transport) as client:
            self.assertTrue(client.get("/api/workspace").json()["connections"]["google"]["available"])
            query = parse_qs(urlsplit(client.post("/api/connections/google/start?onboarding=true").json()["url"]).query)
            self.assertEqual(query["client_id"], ["desktop-client"])
            self.assertEqual(query["redirect_uri"], [ORIGIN + callback])
            result = client.get(callback, params={"state": query["state"][0], "code": "yes"}, follow_redirects=False)
            self.assertEqual(result.headers["location"], "/?connection=connected&provider=google#connect")
            replay = client.get(callback, params={"state": query["state"][0], "code": "yes"}, follow_redirects=False)
            self.assertEqual(replay.headers["location"], "/?connection=expired&provider=google#connect")

        key_path = self.config.db.with_name(f"{self.config.db.name}.token-key")
        original_key = key_path.read_bytes()
        with self.client(transport) as client:
            state = client.post("/api/connections/google/sync").json()
            self.assertIsNone(state["error"])
            self.assertIsNotNone(state["synced"])
        self.assertEqual(key_path.read_bytes(), original_key)

    def test_google_reconnect_respects_granted_scopes_and_recovers_from_failure(self):
        self.config.google_id = "test-client"
        self.config.google_secret = "test-secret"
        self.config.key = Fernet.generate_key().decode()
        prefix = "https://www.googleapis.com/auth/"
        scope = prefix + "calendar.events.readonly"
        failed = False
        subject = "account-one"

        def respond(request):
            if request.url.path == "/token":
                return httpx.Response(200, json={
                    "access_token": "a", "refresh_token": "r",
                    "scope": "openid " + scope,
                })
            if request.url.host == "openidconnect.googleapis.com":
                return httpx.Response(200, json={"sub": subject})
            if request.url.path.endswith("/primary/events"):
                self.assertIn("calendar.events.readonly", scope)
                return httpx.Response(200, json={"items": [{"id": "event", "summary": "Lecture",
                    "start": {"date": "2026-12-18"}, "end": {"date": "2026-12-19"}}]})
            self.assertIn("tasks.readonly", scope)
            if failed:
                return httpx.Response(503)
            if request.url.path.endswith("/lists"):
                return httpx.Response(200, json={"items": [{"id": "list"}]})
            self.assertTrue(request.url.path.endswith("/tasks"))
            return httpx.Response(200, json={"items": [{"id": "t", "title": "Exam"}]})

        with self.client(httpx.MockTransport(respond)) as client:
            def consent(expected="connected"):
                url = client.post("/api/connections/google/start").json()["url"]
                query = parse_qs(urlsplit(url).query)
                self.assertIn("tasks.readonly", query["scope"][0])
                self.assertIn("calendar.events.readonly", query["scope"][0])
                self.assertIn("openid", query["scope"][0].split())
                response = client.get("/api/connections/google/callback", params={"state": query["state"][0], "code": "ok"},
                                      follow_redirects=False)
                self.assertIn(f"connection={expected}", response.headers["location"])
                return client.get("/api/workspace").json()

            first = consent()
            self.assertEqual(first["records"][0]["title"], "Lecture")
            self.assertIn("Tasks", first["connections"]["google"]["notice"])
            scope = prefix + "tasks.readonly"
            failed = True
            self.assertEqual(consent()["records"], first["records"])
            failed = False
            client.post("/api/connections/google/sync")
            updated = client.get("/api/workspace").json()
            self.assertIn("Only Tasks", updated["connections"]["google"]["notice"])
            self.assertEqual([row["title"] for row in updated["records"]], ["Exam"])
            scope = prefix + "calendar.calendarlist.readonly"
            previous = Store(self.config.db).connection("google")["token"]
            self.assertEqual(consent("failed")["records"], updated["records"])
            self.assertEqual(Store(self.config.db).connection("google")["token"], previous)

    def test_google_account_switch_and_legacy_reconnect_clear_stale_records(self):
        self.config.google_id = "test-client"
        self.config.google_secret = "test-secret"
        self.config.key = Fernet.generate_key().decode()
        state = {"subject": "account-one", "sync_fails": False}
        scope = ("https://www.googleapis.com/auth/calendar.calendarlist.readonly "
                 "https://www.googleapis.com/auth/calendar.events.readonly "
                 "https://www.googleapis.com/auth/tasks.readonly")

        def handler(request):
            if request.url.path == "/token":
                return httpx.Response(200, json={
                    "access_token": "a", "refresh_token": "r",
                    "scope": "openid " + scope,
                })
            if request.url.host == "openidconnect.googleapis.com":
                return httpx.Response(200, json={"sub": state["subject"]})
            if request.url.path.endswith("/calendarList"):
                if state["sync_fails"]:
                    return httpx.Response(503)
                return httpx.Response(200, json={"items": [{"id": "primary"}]})
            if request.url.path.endswith("/events"):
                return httpx.Response(200, json={"items": [{
                    "id": "event", "summary": state["subject"],
                    "start": {"date": "2026-12-25"}, "end": {"date": "2026-12-26"},
                }]})
            if request.url.path.endswith("/lists"):
                return httpx.Response(200, json={"items": []})
            self.fail(str(request.url))

        with self.client(httpx.MockTransport(handler)) as client:
            def consent():
                url = client.post("/api/connections/google/start").json()["url"]
                query = parse_qs(urlsplit(url).query)
                self.assertIn("openid", query["scope"][0].split())
                response = client.get("/api/connections/google/callback",
                                      params={"state": query["state"][0], "code": "ok"},
                                      follow_redirects=False)
                self.assertEqual(response.status_code, 303)
                return client.get("/api/workspace").json()

            first = consent()
            self.assertEqual(
                [row["title"] for row in first["records"]], ["account-one"])

            state["subject"] = "account-two"
            state["sync_fails"] = True
            switched = consent()
            self.assertEqual(switched["records"], [])
            self.assertEqual(switched["connections"]["google"]["sync_state"], "error")

            state["sync_fails"] = False
            self.assertFalse(client.post("/api/connections/google/sync").json()["error"])
            store = Store(self.config.db)
            providers = Providers(self.config, store)
            encrypted = store.connection("google")["token"].encode()
            token = json.loads(providers.cipher.decrypt(encrypted))
            token.pop("google_sub")
            store.connect("google", providers.seal(token), keep_records=True)
            self.assertTrue(client.get("/api/workspace").json()["records"])

            state["subject"] = "account-three"
            state["sync_fails"] = True
            legacy = consent()
            self.assertEqual(legacy["records"], [])
            self.assertEqual(legacy["connections"]["google"]["sync_state"], "error")

    @patch("backend.campus.browser_available", return_value=True)
    @patch("backend.campus.school_import")
    def test_desktop_school_sign_in_is_local_and_validates_bennett_before_replacing(self, school, available):
        path = "/api/connections/bennett/browser"
        school.return_value = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=private-fixture"
        start = date.today().strftime("%Y%m%d")
        body = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:lecture\r\n"
                f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:First\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")

        def respond(request):
            if request.url.params["authtoken"] == "bad":
                return httpx.Response(302, headers={"Location": "https://example.com/"})
            return httpx.Response(200, text=body)

        with self.client() as remote:
            self.assertEqual(remote.post(path).status_code, 403)
            school.assert_not_called()
        app = create_app(self.config, httpx.MockTransport(respond))
        with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1234)) as client:
            self.assertEqual(client.post(path, headers={"Origin": "https://example.com"}).status_code, 403)
            self.assertEqual(client.post("/api/connections/google/browser").status_code, 422)
            school.assert_not_called()
            self.assertEqual(client.post(path).json(), {"totals": {"event": 1}})
            self.assertNotIn("private-fixture", client.get("/api/workspace").text)
            saved = Store(self.config.db).connection("bennett")["token"]
            self.assertNotIn("private-fixture", saved)
            school.return_value = school.return_value.replace("private-fixture", "bad")
            self.assertEqual(client.post(path).status_code, 422)
            self.assertEqual(saved, Store(self.config.db).connection("bennett")["token"])
            body = body.replace("First", "Refreshed")
            self.assertEqual(client.post("/api/connections/bennett/sync").json()["state"], "ready")
            self.assertEqual(client.get("/api/workspace").json()["records"][0]["title"], "Refreshed")

    def test_mycamu_import_is_scoped_to_validated_week_ranges(self):
        row = {"title": "Physics", "course": "P101", "start": "2026-12-14T03:30:00Z",
               "end": "2026-12-14T04:30:00Z", "cancelled": False, "allDay": False}
        view = {"start": "2026-12-12T18:30:00Z", "end": "2026-12-19T18:30:00Z",
                "rows": [row, {**row, "cancelled": True, "title": "Cancelled"}]}
        week, entries = parse_week(view)
        self.assertEqual(week, "2026-12-13")
        self.assertEqual(len(entries), 1)
        for bad in [[], [{**row, "start": "2026-11-01T01:30:00Z"}], [{**row, "end": None}]]:
            with self.assertRaises(ProviderError):
                parse_week({**view, "rows": bad})
        store = Store(self.config.db)
        store.init()
        store.import_week("2026-12-06", {"old": Record(kind="task", title="Previous week")})
        self.assertEqual(store.import_week(week, entries)["imported"], 1)
        before = store.snapshot()["revision"]
        self.assertEqual(store.import_week(week, entries)["unchanged"], 1)
        self.assertEqual(store.snapshot()["revision"], before)
        row["location"] = "Room 2"
        changed_week, changed_entries = parse_week(view)
        self.assertEqual(store.import_week(changed_week, changed_entries)["updated"], 1)
        records = {record["title"]: record for record in store.snapshot()["records"]}
        self.assertEqual(set(records), {"Previous week", "Physics"})
        self.assertEqual(records["Physics"]["location"], "Room 2")

    def test_camu_weeks_import_endpoint_validates_multiple_weeks(self):
        row = {"title": "Physics", "course": "P101", "start": "2026-12-14T03:30:00Z",
               "end": "2026-12-14T04:30:00Z", "cancelled": False, "allDay": False}
        week_one = {"start": "2026-12-12T18:30:00Z", "end": "2026-12-19T18:30:00Z", "rows": [row]}
        week_two = {"start": "2026-12-19T18:30:00Z", "end": "2026-12-26T18:30:00Z",
                    "rows": [{**row, "title": "Chem", "start": "2026-12-21T03:30:00Z", "end": "2026-12-21T04:30:00Z"}]}
        with TestClient(create_app(self.config), base_url=ORIGIN, headers={"Origin": ORIGIN},
                        client=("127.0.0.1", 1234)) as client:
            self.assertEqual(client.post("/api/import/camu-weeks", json=[]).status_code, 422)
            result = client.post("/api/import/camu-weeks", json=[week_one, week_two])
            self.assertEqual(result.status_code, 200)
            body = result.json()
            self.assertEqual(body["count"], 2)
            self.assertEqual(body["weeks"], ["2026-12-13", "2026-12-20"])
            titles = sorted(r["title"] for r in client.get("/api/workspace").json()["records"])
            self.assertEqual(titles, ["Chem", "Physics"])
            bad = {**week_two, "rows": [{**row, "start": "2026-01-01T03:30:00Z"}]}
            self.assertEqual(client.post("/api/import/camu-weeks", json=[week_one, bad]).status_code, 422)
            self.assertEqual(len(client.get("/api/workspace").json()["records"]), 2)

    @patch("backend.campus.school_import")
    def test_mycamu_browser_signin_is_disabled_and_preserves_existing_data(self, school):
        old_token = "camu:previous-session"
        old_record = Record(kind="event", category="class", title="Existing class",
                            start="2026-12-27T09:00:00+05:30", end="2026-12-27T10:00:00+05:30")
        with self.client() as client:
            store = Store(self.config.db)
            store.connect("camu", old_token, keep_records=True)
            store.import_week("2026-12-27", {"existing": old_record})

            response = client.post("/api/connections/camu/browser")
            self.assertEqual(response.status_code, 410, response.text)
            self.assertIn("supported integration", response.json()["detail"])
            self.assertEqual(store.connection("camu")["token"], old_token)
            workspace = client.get("/api/workspace").json()
            self.assertEqual([record["title"] for record in workspace["records"]], ["Existing class"])
            self.assertTrue(workspace["connections"]["camu"]["connected"])
            self.assertFalse(workspace["connections"]["camu"]["available"])
            self.assertIn("DAYMARK_CAMU_FILE", workspace["connections"]["camu"]["notice"])
            self.assertNotEqual(store.sync_states().get("camu", {}).get("state"), "running")
        school.assert_not_called()

    @patch("backend.connectors.camo.CamuSession.request")
    def test_mycamu_direct_login_never_stores_password_and_supports_otp(self, request):
        from backend.connectors.camo import request_otp, verify_otp
        password_response = {
            "logindetails": {"enblMfa": True, "portalMfa": True, "t": "pre-mfa-key",
                             "prtMfaEmail": True, "prtMfaSms": False},
        }
        verified = {
            "logindetails": {"Type": "student", "t": "private-api-key",
                             "Student": [{"StuID": "student-1"}]},
            "progressionData": [{"StuID": "student-1", "InId": "institute-1"}],
        }
        request.side_effect = [password_response, {"sent": True}, verified,
                               [{"StuID": "student-1", "InId": "institute-1"}]]
        pending, result = login("student@example.test", "not-a-saved-password")
        self.assertTrue(result["requires_otp"])
        self.assertEqual(result["methods"], ["email"])
        self.assertTrue(result["challenge"])
        self.assertEqual(request.call_args_list[0].args[1]["Email"], "student@example.test")
        request_otp(pending, "email")
        self.assertEqual(request.call_args_list[1].args[0], "/api/login/create-login-otp")
        payload = verify_otp(pending, result["challenge"], "123456")
        self.assertEqual(payload["student_ids"], ["student-1"])
        with self.assertRaisesRegex(CamuError, "expired"):
            verify_otp(pending, "wrong-challenge", "123456")
        self.assertNotIn("not-a-saved-password", json.dumps(payload))

    @patch("backend.connectors.camo.CamuSession.request")
    def test_mycamu_direct_login_without_mfa_finishes_immediately(self, request):
        request.side_effect = [
            {"logindetails": {"Type": "student", "t": "private-api-key",
                              "Student": [{"StuID": "student-1"}]},
             "progressionData": [{"StuID": "student-1", "InId": "institute-1"}]},
            [{"StuID": "student-1", "InId": "institute-1"}],
        ]
        pending, result = login("student@example.test", "password")
        self.assertIsNone(pending)
        self.assertEqual(result["payload"]["student_ids"], ["student-1"])

    @patch("backend.connectors.camo.CamuSession.request")
    def test_mycamu_direct_login_rejects_bad_credentials_and_lockout(self, request):
        request.return_value = {"code": "INVALID_CRED"}
        with self.assertRaisesRegex(CamuError, "rejected those credentials"):
            login("student@example.test", "wrong")
        request.return_value = {"code": "ACC_LOCKED"}
        with self.assertRaisesRegex(CamuError, "locked sign-in"):
            login("student@example.test", "wrong")

    @patch("backend.providers.login")
    def test_experimental_mycamu_auth_endpoints_are_disabled(self, start_login):
        requests = (
            ("/api/connections/camu/login", {"email": "student@example.test", "password": "fixture"}),
            ("/api/connections/camu/otp/request", {"challenge": "fixture", "method": "email"}),
            ("/api/connections/camu/otp/verify", {"challenge": "fixture", "otp": "123456"}),
        )
        with self.client() as client:
            for path, body in requests:
                response = client.post(path, json=body)
                self.assertEqual(response.status_code, 410, response.text)
                self.assertIn("supported integration", response.json()["detail"])
            self.assertNotEqual(Store(self.config.db).sync_states().get("camu", {}).get("state"), "running")
        start_login.assert_not_called()

    def test_camu_otp_verification_returns_payload_for_shared_completion(self):
        from backend.connectors.camo import PendingLogin

        provider = Providers(self.config, Store(self.config.db))
        payload = {
            "portal_url": "https://student.camu.in", "api_key": "test-key",
            "student_ids": ["student-1"], "progression": {"StuID": "student-1"}, "cookies": [],
        }
        provider.camu_pending["challenge"] = PendingLogin(
            None, "challenge", ["email"], time.monotonic() + 60,
        )
        with patch("backend.providers.verify_otp", return_value=payload), \
                patch.object(provider, "connect_camu_session") as install:
            self.assertEqual(provider.camu_verify_otp("challenge", "123456"), payload)
        install.assert_not_called()
        self.assertNotIn("challenge", provider.camu_pending)

    def test_mycamu_parser_uses_ist_timetable_wall_times(self):
        row = {
            "_id": "class-1", "title": "Lecture", "start": "2026-10-27T02:50:00Z",
            "end": "2026-10-27T03:40:00Z", "eventDate": "2026-10-27",
            "FrTime": "08:20", "ToTime": "09:10",
        }
        record = next(iter(parse_timetable([[row]], "student-1").values()))
        self.assertEqual(record.start, "2026-10-27T02:50:00.000+00:00")
        self.assertEqual(record.end, "2026-10-27T03:40:00.000+00:00")

    def test_mycamu_parser_rejects_incomplete_groups_but_accepts_empty_groups(self):
        self.assertEqual(parse_timetable([[]], "student-1"), {})
        with self.assertRaisesRegex(CamuError, "incomplete timetable"):
            parse_timetable([None], "student-1")

    def test_mycamu_candidate_refresh_preserves_old_session_until_atomic_publish(self):
        store = Store(self.config.db)
        store.init()
        provider = Providers(self.config, store)
        provider.cipher = Fernet(Fernet.generate_key())
        old_token = "camu:previous-session"
        candidate = {
            "portal_url": "https://student.camu.in", "api_key": "candidate-key",
            "student_ids": ["student-1"], "progression": {"StuID": "student-1"}, "cookies": [],
        }
        store.connect("camu", old_token, keep_records=True)
        week = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        week -= timedelta(days=(week.weekday() + 1) % 7)
        old_start = datetime.combine(week, datetime.min.time(), ZoneInfo("Asia/Kolkata")) + timedelta(hours=9)
        store.import_week(week.isoformat(), {"old": Record(
            kind="event", category="class", title="Existing class",
            start=old_start.isoformat(), end=(old_start + timedelta(hours=1)).isoformat(),
        )})

        attempt = store.begin_sync("camu", expected_token=old_token)
        with patch("backend.connectors.camo.CamuSession.request",
                   side_effect=[[{"StuID": "student-1"}], [None]]), \
                self.assertRaisesRegex(ProviderError, "incomplete timetable"):
            provider.connect_camu_session(candidate, old_token, attempt)
        self.assertEqual(store.connection("camu")["token"], old_token)
        self.assertEqual([item["title"] for item in store.snapshot()["records"]], ["Existing class"])
        store.mark_sync("camu", "error", "Candidate timetable was incomplete.", attempt=attempt)

        attempt = store.begin_sync("camu", expected_token=old_token)
        new_start = old_start + timedelta(hours=2)
        weeks = {week.isoformat(): {"new": Record(
            kind="event", category="class", title="Replacement class",
            start=new_start.isoformat(), end=(new_start + timedelta(hours=1)).isoformat(),
        )}}
        with patch("backend.providers.fetch_weeks", return_value=(weeks, candidate)):
            counts = provider.connect_camu_session(candidate, old_token, attempt)
        self.assertEqual(counts["imported"], 1)
        self.assertNotEqual(store.connection("camu")["token"], old_token)
        self.assertEqual([item["title"] for item in store.snapshot()["records"]], ["Replacement class"])
        self.assertEqual(store.sync_states()["camu"]["state"], "success")

    @patch("backend.connectors.camo.CamuSession.request")
    def test_mycamu_fetch_requests_four_consecutive_weeks(self, request):
        request.side_effect = [[{"StuID": "student-1"}], [], [], [], []]
        payload = {
            "portal_url": "https://student.camu.in", "api_key": "test-key",
            "student_ids": ["student-1"], "progression": {"StuID": "student-1"}, "cookies": [],
        }
        weeks, _ = fetch_weeks(payload)
        starts = [call.args[1]["start"] for call in request.call_args_list[1:]]
        first = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        first -= timedelta(days=(first.weekday() + 1) % 7)
        self.assertEqual(len(weeks), 4)
        self.assertEqual(
            starts,
            [(first + timedelta(weeks=offset)).isoformat() for offset in range(4)],
        )

    @patch("backend.connectors.camo.CamuSession.request")
    def test_mycamu_browser_session_accepts_only_trusted_student_session(self, request):
        request.return_value = [{"StuID": "student-1", "InId": "institute-1"}]
        data = {
            "portal_url": "https://student.camu.in",
            "logindetails": {"Type": "student", "t": "private-key", "Student": [{"StuID": "student-1"}]},
            "progressionData": [{"StuID": "student-1", "InId": "institute-1"}],
        }
        cookies = [
            {"name": "session", "value": "private-cookie", "domain": ".student.camu.in", "expires": -1},
            {"name": "foreign", "value": "not-accepted", "domain": "example.com", "expires": -1},
        ]
        payload = connect_browser_session(data, cookies)
        self.assertEqual(payload["student_ids"], ["student-1"])
        self.assertEqual([cookie["name"] for cookie in payload["cookies"]], ["session"])
        request.assert_called_once_with("/api/studentprog/getStudProg", ["student-1"])
        with self.assertRaises(CamuError):
            connect_browser_session({**data, "portal_url": "https://example.com"}, cookies)
        request.assert_called_once()

    def test_school_sign_in_returns_counts_in_sync_status(self):
        self.config.bennett_url = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=fixture"
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        calendar = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:fixture\r\n"
                    f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:An assignment\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        def handler(request):
            return httpx.Response(200, text=calendar)
        with self.client(httpx.MockTransport(handler)) as client:
            client.post("/api/connections/bennett/sync")
            bennett = client.get("/api/workspace").json()["connections"]["bennett"]
            self.assertEqual(bennett["imported"], 1)
            self.assertEqual(bennett["updated"], 0)
            self.assertIsNotNone(bennett["last_success"])
            client.post("/api/connections/bennett/sync")
            bennett = client.get("/api/workspace").json()["connections"]["bennett"]
            self.assertEqual(bennett["imported"], 0)
            self.assertEqual(bennett["updated"], 0)
            self.assertFalse(client.get("/api/sync/status").json()["busy"])

    def test_sync_status_records_per_provider_state(self):
        self.config.bennett_url = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=fixture"
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        calendar = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:fixture\r\n"
                    f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:An assignment\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        def handler(request):
            return httpx.Response(200, text=calendar)
        with self.client(httpx.MockTransport(handler)) as client:
            client.post("/api/connections/bennett/sync")
            status = client.get("/api/sync/status").json()
            self.assertEqual(status["interval_seconds"], 0)
            by_name = {item["name"]: item for item in status["sources"]}
            self.assertEqual(by_name["bennett"]["sync_state"], "success")
            self.assertIsNotNone(by_name["bennett"]["last_success"])
            self.assertEqual(by_name["google"]["sync_state"], "idle")
            # A failing sync records an error without discarding prior records.
            broken = False
            def fail(request):
                if broken:
                    return httpx.Response(503)
                return httpx.Response(200, text=calendar)
        with self.client(httpx.MockTransport(fail)) as client:
            client.post("/api/connections/bennett/sync")
            broken = True
            self.assertTrue(client.post("/api/connections/bennett/sync").json()["error"])
            state = client.get("/api/sync/status").json()
            bennett = next(item for item in state["sources"] if item["name"] == "bennett")
            self.assertEqual(bennett["sync_state"], "error")
            self.assertIsNotNone(bennett["error"])
            self.assertEqual(len(client.get("/api/workspace").json()["records"]), 1)

    def test_microsoft_sync_normalizes_all_day_outside_utc_and_fetches_headers(self):
        self.config.key = Fernet.generate_key().decode()
        self.config.microsoft_id = "test-client"
        self.config.microsoft_secret = "test-secret"
        self.config.microsoft_mail = True

        def handler(request):
            path = request.url.path
            if path.endswith("/token"):
                self.assertEqual(parse_qs(request.content.decode())["client_secret"], ["test-secret"])
                return httpx.Response(200, json={"access_token": "test", "refresh_token": "refresh", "scope": "Calendars.ReadBasic Mail.ReadBasic"})
            if path.endswith("/calendars"):
                return httpx.Response(200, json={"value": [{"id": "primary"}]})
            if path.endswith("/calendarView"):
                return httpx.Response(200, json={"value": [{
                    "id": "day", "subject": "Day off", "isAllDay": True, "showAs": "free",
                    "start": {"dateTime": "2026-11-26T18:30:00.0000000", "timeZone": "UTC"},
                    "end": {"dateTime": "2026-11-27T18:30:00.0000000", "timeZone": "UTC"},
                    "originalStartTimeZone": "India Standard Time", "originalEndTimeZone": "India Standard Time",
                }]})
            if path.endswith("/messages"):
                return httpx.Response(200, json={"value": [{"id": "message", "subject": "Room update",
                    "from": {"emailAddress": {"address": "fixture@example.test"}}, "body": "private body"}]})
            self.fail(str(request.url))

        with self.client(httpx.MockTransport(handler)) as client:
            query = parse_qs(urlsplit(client.post("/api/connections/microsoft/start").json()["url"]).query)
            self.assertIn("Mail.ReadBasic", query["scope"][0])
            result = client.get("/api/connections/microsoft/callback",
                params={"code": "yes", "state": query["state"][0]}, follow_redirects=False)
            self.assertEqual(result.status_code, 303)
            event = client.get("/api/workspace").json()["records"][0]
            self.assertEqual((event["start"], event["end"]), ("2026-11-27", "2026-11-28"))
            self.assertFalse(event["busy"])
            inbox = client.get("/api/outlook/mail")
            self.assertEqual(inbox.json()[0]["subject"], "Room update")
            self.assertNotIn("private body", inbox.text)

    def test_microsoft_todo_paginates_and_preserves_task_snapshots(self):
        self.config.key = Fernet.generate_key().decode()
        self.config.microsoft_id = "test-client"
        self.config.microsoft_secret = "test-secret"
        phase = "initial"

        def handler(request):
            path = request.url.path
            if path.endswith("/token"):
                form = parse_qs(request.content.decode())
                self.assertEqual(form["client_secret"], ["test-secret"])
                grant = form["grant_type"][0]
                if grant == "refresh_token":
                    return httpx.Response(200, json={"access_token": "refreshed"})
                return httpx.Response(200, json={"access_token": "first", "refresh_token": "refresh", "expires_in": 1})
            self.assertEqual(request.headers["Authorization"], "Bearer refreshed")
            if path == "/v1.0/me/calendars":
                return httpx.Response(200, json={"value": []})
            if path == "/v1.0/me/todo/lists":
                if "page" not in request.url.params:
                    return httpx.Response(200, json={"value": [], "@odata.nextLink": str(request.url.copy_merge_params({"page": "2"}))})
                return httpx.Response(200, json={"value": [{"id": "personal"}]})
            if path.endswith("/personal/tasks"):
                if phase == "failed":
                    return httpx.Response(503)
                if "page" in request.url.params:
                    return httpx.Response(200, json={"value": [{"id": "n2", "title": "Revision", "status": "completed"}]})
                self.assertEqual(request.url.params["$top"], "100")
                task = {"id": "n1", "title": "Term paper", "status": "notStarted", "body": {"content": "Review chapter 3"},
                        "dueDateTime": {"dateTime": "2026-12-19T23:00:00.0000000", "timeZone": "India Standard Time"}}
                return httpx.Response(200, json={"value": [task] if phase == "initial" else [],
                    "@odata.nextLink": str(request.url.copy_merge_params({"page": "2"}))})
            self.fail(str(request.url))

        with self.client(httpx.MockTransport(handler)) as client:
            started = client.post("/api/connections/microsoft/start").json()
            query = parse_qs(urlsplit(started["url"]).query)
            self.assertIn("https://graph.microsoft.com/Tasks.Read", query["scope"][0].split())
            result = client.get("/api/connections/microsoft/callback", params={"state": query["state"][0], "code": "yes"}, follow_redirects=False)
            self.assertEqual(result.status_code, 303)
            first = client.get("/api/workspace").json()
            self.assertEqual(first["connections"]["microsoft"]["state"], "ready")
            self.assertEqual(first["connections"]["microsoft"]["counts"], {"outlook": 0, "outlook-tasks": 2})
            records = {record["title"]: record for record in first["records"]}
            self.assertEqual(records["Term paper"]["due"], "2026-12-19")
            self.assertEqual(records["Term paper"]["notes"], "Review chapter 3")
            self.assertFalse(records["Term paper"]["done"])
            self.assertIsNone(records["Revision"]["due"])
            self.assertTrue(records["Revision"]["done"])
            self.assertEqual(client.delete(f"/api/records/{records['Revision']['id']}").status_code, 404)

            phase = "failed"
            self.assertEqual(client.post("/api/connections/microsoft/sync").json()["state"], "failed")
            self.assertEqual(client.get("/api/workspace").json()["records"], first["records"])
            phase = "deleted"
            self.assertEqual(client.post("/api/connections/microsoft/sync").json()["totals"]["task"], 1)
            self.assertEqual(client.get("/api/workspace").json()["records"], [records["Revision"]])
            client.delete("/api/connections/microsoft")
            self.assertEqual(client.get("/api/workspace").json()["records"], [])

    def test_microsoft_local_public_client_uses_pkce_and_persists_a_local_key(self):
        install_dir = Path(self.temp.name) / "install"
        local_app_data = Path(self.temp.name) / "app-data"
        with patch("backend.config.ROOT", install_dir), patch.dict(os.environ, {
            "DAYMARK_ORIGIN": ORIGIN, "LOCALAPPDATA": str(local_app_data), "DAYMARK_SYNC_SECONDS": "0",
            "DAYMARK_PASSWORD": "", "DAYMARK_DB": "", "DAYMARK_TOKEN_KEY": "",
            "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
            "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "", "DAYMARK_MICROSOFT_CLIENT_ID": "public-client",
            "DAYMARK_MICROSOFT_CLIENT_SECRET": "", "DAYMARK_MICROSOFT_TENANT": "common",
            "DAYMARK_MICROSOFT_MAIL": "0", "DAYMARK_BENNETT_ICS": "", "DAYMARK_CAMU_FILE": "",
        }):
            os.environ.pop("DAYMARK_DB", None)
            self.config = Settings()

        self.assertTrue(self.config.microsoft_public_client)
        self.assertFalse(self.config.key)
        self.assertEqual(self.config.db, local_app_data / "Daymark" / "daymark.sqlite3")
        token_requests = []

        def handler(request):
            if request.url.path.endswith("/token"):
                form = parse_qs(request.content.decode())
                self.assertNotIn("client_secret", form)
                token_requests.append(form)
                if form["grant_type"] == ["authorization_code"]:
                    self.assertIn("code_verifier", form)
                    return httpx.Response(200, json={
                        "access_token": "first", "refresh_token": "refresh", "expires_in": 1,
                        "scope": "Calendars.ReadBasic Tasks.Read offline_access",
                    })
                self.assertEqual(form["grant_type"], ["refresh_token"])
                self.assertEqual(form["refresh_token"], ["refresh"])
                return httpx.Response(200, json={"access_token": "refreshed", "expires_in": 3600})
            self.assertEqual(request.headers["Authorization"], "Bearer refreshed")
            if request.url.path == "/v1.0/me/calendars":
                return httpx.Response(200, json={"value": []})
            if request.url.path == "/v1.0/me/todo/lists":
                return httpx.Response(200, json={"value": []})
            self.fail(str(request.url))

        with self.client(httpx.MockTransport(handler)) as client:
            self.assertTrue(client.get("/api/workspace").json()["connections"]["microsoft"]["available"])
            started = client.post("/api/connections/microsoft/start").json()
            query = parse_qs(urlsplit(started["url"]).query)
            self.assertEqual(query["client_id"], ["public-client"])
            self.assertEqual(query["redirect_uri"], [ORIGIN + "/api/connections/microsoft/callback"])
            self.assertEqual(query["code_challenge_method"], ["S256"])
            self.assertIn("https://graph.microsoft.com/Tasks.Read", query["scope"][0].split())
            callback = client.get("/api/connections/microsoft/callback",
                                  params={"state": query["state"][0], "code": "yes"},
                                  follow_redirects=False)
            self.assertEqual(callback.status_code, 303)
            self.assertEqual([request["grant_type"][0] for request in token_requests],
                             ["authorization_code", "refresh_token"])

        key_path = self.config.db.with_name(f"{self.config.db.name}.token-key")
        key = key_path.read_bytes()
        stored = Store(self.config.db).connection("microsoft")["token"]
        token = json.loads(Fernet(key).decrypt(stored.encode()))
        self.assertEqual(token["refresh_token"], "refresh")
        self.assertNotIn("client_secret", token)

    def test_campus_file_sync_removes_old_rows_only_after_success(self):
        timetable = Path(self.temp.name) / "timetable.csv"
        self.config.camu_file = timetable
        timetable.write_text("kind,title,course,start,end,category,external_id\nevent,DBMS,CSE245,2026-11-26T09:00,2026-11-26T10:00,class,c1\n")
        with self.client() as client:
            self.assertFalse(client.post("/api/connections/camu/sync").json()["error"])
            records = client.get("/api/workspace").json()["records"]
            self.assertEqual(records[0]["source"], "camu-feed")
            self.assertEqual(records[0]["start"], "2026-11-26T03:30:00.000+00:00")
            timetable.write_text("invalid headers\n")
            self.assertTrue(client.post("/api/connections/camu/sync").json()["error"])
            self.assertEqual(client.get("/api/workspace").json()["records"], records)
            timetable.write_text("kind,title\n")
            self.assertFalse(client.post("/api/connections/camu/sync").json()["error"])
            self.assertFalse(client.get("/api/workspace").json()["records"])

    def test_bennett_feed_rejects_redirects_and_preserves_calendar(self):
        self.config.bennett_url = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=fixture"
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        calendar = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:fixture\r\n"
                    f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:An assignment\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        broken = False
        def handler(request):
            if broken:
                return httpx.Response(302, headers={"Location": "https://example.test/redirect"})
            self.assertEqual(request.url.host, "lms.bennett.edu.in")
            self.assertEqual(request.url.params["authtoken"], "fixture")
            return httpx.Response(200, text=calendar)

        with self.client(httpx.MockTransport(handler)) as client:
            self.assertFalse(client.post("/api/connections/bennett/sync").json()["error"])
            record = client.get("/api/workspace").json()["records"][0]
            self.assertEqual(record["category"], "assignment")
            broken = True
            self.assertTrue(client.post("/api/connections/bennett/sync").json()["error"])
            self.assertEqual(client.get("/api/workspace").json()["records"][0], record)
            self.assertNotIn("authtoken", client.get("/api/workspace").text)
        self.config.bennett_url = ""
        with self.client(httpx.MockTransport(handler)) as client:
            workspace = client.get("/api/workspace").json()
            self.assertEqual(workspace["connections"]["bennett"]["state"], "disconnected")
            self.assertEqual(workspace["records"], [record])
            self.assertEqual(client.post("/api/connections/bennett/sync").status_code, 409)

    def test_bennett_onboarding_link_is_private_and_syncs_after_restart(self):
        url = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=private-fixture"
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        calendar = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:onboarding\r\n"
                    f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:College schedule\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")

        def handler(request):
            self.assertEqual(str(request.url), url)
            return httpx.Response(200, text=calendar)

        transport = httpx.MockTransport(handler)
        with self.client(transport) as client:
            bennett = client.get("/api/workspace").json()["connections"]["bennett"]
            self.assertTrue(bennett["available"])
            self.assertFalse(bennett["configured"])
            self.assertEqual(bennett["state"], "disconnected")
            missing = client.post("/api/connections/bennett/start")
            self.assertEqual(missing.status_code, 422)
            self.assertIsNone(Store(self.config.db).connection("bennett"))
            invalid = client.post("/api/connections/bennett/start", json={"subscription_url": "https://example.test/calendar.ics"})
            self.assertEqual(invalid.status_code, 422)
            self.assertEqual(client.post("/api/connections/bennett/start", json={"subscription_url": url}).status_code, 200)
            workspace = client.get("/api/workspace")
            self.assertTrue(workspace.json()["connections"]["bennett"]["configured"])
            self.assertEqual(workspace.json()["connections"]["bennett"]["totals"]["event"], 1)
            self.assertNotIn("private-fixture", workspace.text)
            self.assertNotIn("private-fixture", Store(self.config.db).connection("bennett")["token"])
        with self.client(transport) as client:
            self.assertEqual(client.post("/api/connections/bennett/sync").json()["state"], "ready")
            self.assertEqual(len(client.get("/api/workspace").json()["records"]), 1)

    def test_ics_recurrence_respects_exceptions_and_dst(self):
        content = b"""BEGIN:VCALENDAR\r
VERSION:2.0\r
BEGIN:VEVENT\r
UID:dst-class\r
DTSTART;TZID=America/New_York:20260301T090000\r
DTEND;TZID=America/New_York:20260301T100000\r
RRULE:FREQ=WEEKLY;COUNT=3\r
EXDATE;TZID=America/New_York:20260308T090000\r
SUMMARY:Data structures\r
END:VEVENT\r
END:VCALENDAR\r
"""
        result = parse_ics(content, ZoneInfo("America/New_York"), "camu", date(2026, 3, 1))
        self.assertEqual([record.start for record in result.values()], [
            "2026-03-01T14:00:00.000+00:00", "2026-03-15T13:00:00.000+00:00",
        ])

    def test_manual_dates_are_canonical_and_end_is_exclusive(self):
        record = Record(kind="event", title="Class", start="2026-11-27T12:00:00+05:30",
                        end="2026-11-27T12:00:00+04:30")
        self.assertEqual(record.start, "2026-11-27T06:30:00.000+00:00")
        self.assertEqual(record.end, "2026-11-27T07:30:00.000+00:00")


class AuditRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {
            "DAYMARK_ORIGIN": ORIGIN, "DAYMARK_DB": str(Path(self.temp.name) / "daymark.sqlite3"),
            "DAYMARK_SYNC_SECONDS": "0", "DAYMARK_PASSWORD": "", "DAYMARK_CAMU_FILE": "",
            "DAYMARK_BENNETT_ICS": "", "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
            "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "", "DAYMARK_MICROSOFT_CLIENT_ID": "",
            "DAYMARK_MICROSOFT_CLIENT_SECRET": "", "DAYMARK_TOKEN_KEY": "",
            "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": "",
        }):
            self.config = Settings()

    def client(self, transport=None):
        return TestClient(create_app(self.config, transport), base_url=ORIGIN, headers={"Origin": ORIGIN})

    def test_migration_adds_missing_count_columns_to_old_sync_table(self):
        import sqlite3
        db = Path(self.temp.name) / "old.sqlite3"
        conn = sqlite3.connect(db)
        conn.execute("""CREATE TABLE sync_state (
          provider TEXT PRIMARY KEY, state TEXT NOT NULL, error TEXT,
          last_started TEXT, last_finished TEXT, last_success TEXT)""")
        conn.execute("INSERT INTO sync_state VALUES ('bennett', 'success', NULL, 't0', 't1', 't1')")
        conn.commit()
        conn.close()
        store = Store(db)
        store.init()
        store.init()  # idempotent on reopen
        check = sqlite3.connect(db)
        try:
            cols = {row[1] for row in check.execute("PRAGMA table_info(sync_state)")}
        finally:
            check.close()
        self.assertTrue({"imported", "updated"}.issubset(cols))
        state = store.sync_states()["bennett"]
        self.assertEqual(state["imported"], 0)
        self.assertEqual(state["last_success"], "t1")
        store.mark_sync("bennett", "success", imported=2, updated=1)

    def test_revoked_grant_is_classified_as_needs_sign_in_and_skipped(self):
        import json as _json
        self.config.google_id = "test-client"
        self.config.google_secret = "test-secret"
        self.config.key = Fernet.generate_key().decode()

        def handler(request):
            if request.url.path == "/token":
                body = request.content.decode()
                if "refresh_token" in body:
                    return httpx.Response(400, json={"error": "invalid_grant"})
                return httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
            if request.url.host == "openidconnect.googleapis.com":
                return httpx.Response(200, json={"sub": "google-user"})
            return httpx.Response(200, json={"items": []})

        with self.client(httpx.MockTransport(handler)) as client:
            query = parse_qs(urlsplit(client.post("/api/connections/google/start").json()["url"]).query)
            client.get("/api/connections/google/callback", params={"state": query["state"][0], "code": "ok"},
                       follow_redirects=False)
            # Expire the stored access token so the next sync refreshes and hits invalid_grant.
            store = Store(self.config.db)
            from backend.providers import Providers
            providers = Providers(self.config, store)
            token = _json.loads(providers.cipher.decrypt(store.connection("google")["token"].encode()))
            token["expires_at"] = 0
            store.connect("google", providers.seal(token), keep_records=True)
            client.post("/api/connections/google/sync")
            state = client.get("/api/workspace").json()["connections"]["google"]
            self.assertEqual(state["sync_state"], "needs_sign_in")
            self.assertTrue(providers.should_skip_automatic("google"))

    def test_unexpected_provider_failure_does_not_stop_other_providers(self):
        store = Store(self.config.db)
        store.init()
        store.mark_sync("google", "running")
        store.recover_interrupted_syncs()
        state = store.sync_states()["google"]
        self.assertEqual(state["state"], "error")
        self.assertIn("interrupted", state["error"])

    def test_disconnect_while_syncing_does_not_publish_success(self):
        self.config.bennett_url = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=fixture"
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        calendar = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:x\r\n"
                    f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:Lecture\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        with self.client(httpx.MockTransport(lambda request: httpx.Response(200, text=calendar))) as client:
            client.post("/api/connections/bennett/sync")
            self.assertEqual(client.delete("/api/connections/bennett").status_code, 200)
            bennett = client.get("/api/workspace").json()["connections"]["bennett"]
            self.assertFalse(bennett["connected"])
            self.assertEqual(bennett["sync_state"], "idle")

    def test_camu_weeks_rejects_duplicate_week(self):
        row = {"title": "Physics", "course": "P101", "start": "2026-12-14T03:30:00Z",
               "end": "2026-12-14T04:30:00Z", "cancelled": False, "allDay": False}
        view = {"start": "2026-12-12T18:30:00Z", "end": "2026-12-19T18:30:00Z", "rows": [row]}
        with self.client() as client:
            result = client.post("/api/import/camu-weeks", json=[view, view])
            self.assertEqual(result.status_code, 422)
            self.assertIn("only once", result.json()["detail"].lower())
            self.assertEqual(client.get("/api/workspace").json()["records"], [])

    def test_browser_import_records_sync_state(self):
        with TestClient(create_app(self.config), base_url=ORIGIN, headers={"Origin": ORIGIN},
                        client=("127.0.0.1", 1234)) as client:
            store = Store(self.config.db)
            store.import_week("2026-12-13", {"k": Record(kind="event", title="Class", start="2026-12-14T03:30:00+00:00",
                                                          end="2026-12-14T04:30:00+00:00")})
            store.mark_sync("camu", "success", imported=1, updated=0)
            status = client.get("/api/sync/status").json()
            camu = next(item for item in status["sources"] if item["name"] == "camu")
            self.assertEqual(camu["imported"], 1)
            self.assertFalse(status["busy"])

        # --- December 24 audit regressions -----------------------------------

    def test_overlapping_sunday_and_monday_weeks_do_not_duplicate_a_class(self):
        row = {"title": "Physics", "course": "P101", "start": "2026-12-14T03:30:00Z",
               "end": "2026-12-14T04:30:00Z", "cancelled": False, "allDay": False}
        sunday = {"start": "2026-12-12T18:30:00Z", "end": "2026-12-19T18:30:00Z", "rows": [row]}
        monday = {"start": "2026-12-13T18:30:00Z", "end": "2026-12-20T18:30:00Z", "rows": [row]}
        with self.client() as client:
            first = client.post("/api/import/camu-weeks", json=[sunday])
            second = client.post("/api/import/camu-weeks", json=[monday])
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 200)
            records = client.get("/api/workspace").json()["records"]
            self.assertEqual([r["title"] for r in records], ["Physics"])
            # The second view replaces the same lesson rather than adding a copy.
            self.assertEqual(second.json()["updated"], 0)
            self.assertEqual(second.json()["imported"], 0)
            self.assertEqual(second.json()["unchanged"], 1)

    def test_repeat_week_import_reports_real_counts_and_keeps_revision(self):
        row = {"title": "Physics", "course": "P101", "start": "2026-12-14T03:30:00Z",
               "end": "2026-12-14T04:30:00Z", "cancelled": False, "allDay": False}
        view = {"start": "2026-12-12T18:30:00Z", "end": "2026-12-19T18:30:00Z", "rows": [row]}
        with self.client() as client:
            first = client.post("/api/import/camu-weeks", json=[view]).json()
            before = client.get("/api/workspace").json()["revision"]
            again = client.post("/api/import/camu-weeks", json=[view]).json()
            after = client.get("/api/workspace").json()
            self.assertEqual(first["imported"], 1)
            self.assertEqual(again["imported"], 0)
            self.assertEqual(again["updated"], 0)
            self.assertEqual(again["unchanged"], 1)
            self.assertEqual(after["revision"], before)
            status = client.get("/api/sync/status").json()
            camu = next(item for item in status["sources"] if item["name"] == "camu")
            self.assertEqual((camu["imported"], camu["updated"]), (0, 0))

    def test_disconnect_between_commit_and_status_publishes_no_stale_success(self):
        self.config.bennett_url = "https://lms.bennett.edu.in/calendar/export_execute.php?authtoken=fixture"
        self.config.key = Fernet.generate_key().decode()
        start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        calendar = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:x\r\n"
                    f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:Lecture\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        app = create_app(self.config, httpx.MockTransport(lambda request: httpx.Response(200, text=calendar)))
        with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            store = Store(self.config.db)
            providers = Providers(self.config, store)
            providers.initialize()
            store.connect("bennett", providers.seal_feed(self.config.bennett_url))
            original = store.finish_sync

            def race(provider, old_token, token, feeds, synced, error=None, state=None, *, attempt=None, error_kind=None):
                original(provider, old_token, token, feeds, synced, error, state=state, attempt=attempt, error_kind=error_kind)
                # Disconnect lands after the data commit, before the status write.
                store.disconnect(provider)
                original(provider, old_token, token, {}, synced, error, state=state, attempt=attempt, error_kind=error_kind)

            with patch.object(store, "finish_sync", side_effect=race):
                providers.sync("bennett")
            status = client.get("/api/sync/status").json()
            bennett = next(item for item in status["sources"] if item["name"] == "bennett")
            workspace = client.get("/api/workspace").json()["connections"]["bennett"]
            self.assertFalse(bennett["connected"])
            self.assertFalse(workspace["connected"])
            self.assertIsNone(bennett["last_success"])
            self.assertNotEqual(bennett["sync_state"], "success")

    def test_resource_401_renews_once_then_pauses_as_needs_sign_in(self):
        import json as _json
        self.config.google_id = "test-client"
        self.config.google_secret = "test-secret"
        self.config.key = Fernet.generate_key().decode()
        calls = {"token": 0, "calendar": 0}

        def handler(request):
            if request.url.path == "/token":
                calls["token"] += 1
                return httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
            if request.url.host == "openidconnect.googleapis.com":
                return httpx.Response(200, json={"sub": "google-user"})
            calls["calendar"] += 1
            return httpx.Response(401, json={"error": {"code": 401, "message": "Invalid Credentials"}})

        app = create_app(self.config, httpx.MockTransport(handler))
        with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            query = parse_qs(urlsplit(client.post("/api/connections/google/start").json()["url"]).query)
            client.get("/api/connections/google/callback", params={"state": query["state"][0], "code": "ok"},
                       follow_redirects=False)
            store = Store(self.config.db)
            providers = Providers(self.config, store, httpx.MockTransport(handler))
            providers.cipher = Fernet(self.config.key)
            token = _json.loads(providers.cipher.decrypt(store.connection("google")["token"].encode()))
            token["expires_at"] = 0
            store.connect("google", providers.seal(token), keep_records=True)
            calls["token"] = calls["calendar"] = 0
            providers.sync("google")
            state = store.sync_states()["google"]
            self.assertEqual(state["state"], "needs_sign_in")
            self.assertTrue(providers.should_skip_automatic("google"))
            # One page attempt + one renewed attempt, then stop automatic retries.
            self.assertEqual(calls["calendar"], 2)
            self.assertEqual(calls["token"], 2)

    @patch("backend.providers.fetch_weeks")
    def test_mycamu_session_refresh_is_disabled_and_preserves_existing_data(self, fetch):
        with self.client() as client:
            store = Store(self.config.db)
            store.connect("camu", "camu:previous-session", keep_records=True)
            store.import_week("2026-12-27", {"existing": Record(
                kind="event", category="class", title="Existing class",
                start="2026-12-27T09:00:00+05:30", end="2026-12-27T10:00:00+05:30",
            )})

            response = client.post("/api/connections/camu/sync")
            self.assertEqual(response.status_code, 503, response.text)
            self.assertIn("supported integration", response.json()["detail"])
            self.assertEqual([record["title"] for record in client.get("/api/workspace").json()["records"]],
                             ["Existing class"])
            self.assertNotEqual(store.sync_states().get("camu", {}).get("state"), "running")
        fetch.assert_not_called()

    def test_status_and_workspace_agree_after_configured_feed_is_removed(self):
        # A Bennett row that only exists because DAYMARK_BENNETT_ICS was set must not
        # read as connected in sync status while the workspace reports disconnected.
        self.config.bennett_url = ""
        with self.client() as client:
            store = Store(self.config.db)
            store.connect("bennett", "unusable-token")
            status = client.get("/api/sync/status").json()
            bennett = next(item for item in status["sources"] if item["name"] == "bennett")
            workspace = client.get("/api/workspace").json()["connections"]["bennett"]
            self.assertFalse(bennett["connected"])
            self.assertFalse(workspace["connected"])

    def test_workspace_revision_token_is_lightweight_and_changes_with_data(self):
        with self.client() as client:
            first = client.get("/api/workspace/revision")
            self.assertEqual(first.status_code, 200)
            token = first.json()["revision"]
            # Revision payload carries only the token, never record bodies.
            self.assertEqual(set(first.json()), {"revision"})
            # The token matches the full workspace so the client can skip a fetch.
            workspace = client.get("/api/workspace").json()
            self.assertEqual(workspace["revision_token"], token)
            # Adding a record changes the token; an unchanged read does not.
            client.post("/api/records", json={"kind": "task", "title": "Changed"})
            after = client.get("/api/workspace/revision").json()["revision"]
            self.assertNotEqual(after, token)
            self.assertEqual(client.get("/api/workspace/revision").json()["revision"], after)
            self.assertEqual(client.get("/api/workspace").json()["revision_token"], after)
