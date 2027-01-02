"""Focused regression tests for structured connector error diagnostics (#25)."""

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.connectors.outlook_desktop import DesktopOutlookError, desktop_request
from backend.main import create_app
from backend.providers import ProviderError, Providers, classify_http_error
from backend.store import Store

ORIGIN = "http://localhost:8000"
BENNETT_SECRET_URL = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=1&authtoken=diag-secret-token"


class ConnectorErrorDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.key = Fernet.generate_key().decode()

    def make_config(self, name="diag.sqlite3", *, bennett_url="", google_client=False):
        env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
        env.update(
            DAYMARK_ORIGIN=ORIGIN,
            DAYMARK_DB=str(Path(self.temp.name) / name),
            DAYMARK_SYNC_SECONDS="0",
            DAYMARK_PASSWORD="",
            DAYMARK_TOKEN_KEY=self.key,
            DAYMARK_BENNETT_ICS=bennett_url,
            DAYMARK_GOOGLE_CLIENT_ID="synth-client-id" if google_client else "",
            DAYMARK_GOOGLE_CLIENT_SECRET="synth-client-secret" if google_client else "",
            DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="",
            DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
        )
        with patch.dict(os.environ, env, clear=True):
            return Settings()

    def _seed_google(self, cfg):
        store = Store(cfg.db)
        store.init()
        providers = Providers(cfg, store)
        encrypted = providers.seal({
            "access_token": "synth-access",
            "refresh_token": "synth-refresh",
            "scope": "https://www.googleapis.com/auth/calendar.events.readonly",
            "expires_at": 9999999999,
        })
        store.connect("google", encrypted)
        return store, providers, encrypted

    def test_classify_http_error_distinguishes_auth_quota_outage_and_unknown(self):
        def make_err(status, body):
            req = httpx.Request("GET", "https://example.invalid/api")
            res = httpx.Response(status, json=body, request=req)
            return httpx.HTTPStatusError("boom secret-body", request=req, response=res)

        kind, needs, msg = classify_http_error(make_err(401, {"error": {"status": "UNAUTHENTICATED"}}))
        self.assertEqual((kind, needs), ("auth", True))
        self.assertNotIn("secret-body", msg)

        kind, needs, _ = classify_http_error(make_err(429, {"error": {"message": "slow down"}}))
        self.assertEqual((kind, needs), ("rate_limit", False))

        kind, needs, _ = classify_http_error(make_err(403, {
            "error": {"errors": [{"reason": "rateLimitExceeded"}], "message": "quota"}
        }))
        self.assertEqual((kind, needs), ("rate_limit", False))

        kind, needs, _ = classify_http_error(make_err(503, {"error": {"message": "down"}}))
        self.assertEqual((kind, needs), ("unavailable", False))

        # Arbitrary text mentioning auth keywords must NOT be inferred as auth.
        kind, needs, msg = classify_http_error(make_err(400, {"error": {"message": "invalid_grant password unauthorized"}}))
        self.assertEqual((kind, needs), ("unknown", False))
        self.assertNotIn("password", msg.lower())

    def test_sync_failures_preserve_records_and_last_success_and_recover(self):
        cfg = self.make_config("google-diag.sqlite3", google_client=True)
        store, providers, _ = self._seed_google(cfg)

        mode = {"step": "ok"}

        def handler(request: httpx.Request):
            step = mode["step"]
            if request.url.path.endswith("/token"):
                if step == "auth":
                    return httpx.Response(401, json={"error": "invalid_grant"})
                return httpx.Response(200, json={"access_token": "synth-access-2", "expires_in": 3600})
            if step == "ok":
                return httpx.Response(200, json={
                    "kind": "calendar#events",
                    "items": [{
                        "id": "evt-1",
                        "summary": "Initial Event",
                        "start": {"date": "2027-01-20"},
                        "end": {"date": "2027-01-21"},
                    }],
                })
            if step == "recovered":
                return httpx.Response(200, json={
                    "kind": "calendar#events",
                    "items": [{
                        "id": "evt-1",
                        "summary": "Recovered Event",
                        "start": {"date": "2027-01-20"},
                        "end": {"date": "2027-01-21"},
                    }],
                })
            if step == "503":
                return httpx.Response(503, json={"error": {"message": "upstream-secret"}})
            if step == "429":
                return httpx.Response(429, json={"error": {"message": "rate-secret"}})
            if step == "timeout":
                raise httpx.ConnectTimeout("timeout secret-host", request=request)
            if step == "malformed":
                return httpx.Response(200, json={"unexpected": True})
            if step == "auth":
                return httpx.Response(401, json={"error": {"status": "UNAUTHENTICATED"}})
            raise AssertionError(step)

        providers.transport = httpx.MockTransport(handler)
        providers.sync("google")
        baseline = store.snapshot()
        baseline_sync = store.sync_states()["google"]
        self.assertEqual(baseline_sync["state"], "success")
        self.assertIsNone(baseline_sync["error_kind"])
        self.assertEqual([r["title"] for r in baseline["records"]], ["Initial Event"])
        saved_success = baseline_sync["last_success"]

        for step, expected_kind, expected_state, skip_auto in (
            ("503", "unavailable", "error", False),
            ("429", "rate_limit", "error", False),
            ("timeout", "unavailable", "error", False),
            ("malformed", "invalid_response", "error", False),
            ("auth", "auth", "needs_sign_in", True),
        ):
            mode["step"] = step
            providers.sync("google")
            snap = store.snapshot()
            sync = store.sync_states()["google"]
            self.assertEqual(sync["state"], expected_state, step)
            self.assertEqual(sync["error_kind"], expected_kind, step)
            self.assertEqual(sync["last_success"], saved_success, step)
            self.assertEqual(providers.should_skip_automatic("google"), skip_auto, step)
            self.assertEqual([r["title"] for r in snap["records"]], ["Initial Event"], step)
            for secret in ("upstream-secret", "rate-secret", "secret-host", "synth-access", "synth-refresh"):
                self.assertNotIn(secret, sync["error"] or "")

        # Successful recovery clears error & error_kind, updates record and last_success.
        mode["step"] = "recovered"
        providers.sync("google")
        rec_sync = store.sync_states()["google"]
        self.assertEqual(rec_sync["state"], "success")
        self.assertIsNone(rec_sync["error"])
        self.assertIsNone(rec_sync["error_kind"])
        self.assertEqual([r["title"] for r in store.snapshot()["records"]], ["Recovered Event"])

    def test_unknown_message_and_canceled_error_do_not_infer_auth(self):
        cfg = self.make_config("bennett-diag.sqlite3", bennett_url=BENNETT_SECRET_URL)
        store = Store(cfg.db)
        store.init()
        providers = Providers(cfg, store)
        store.connect("bennett", "env-feed")

        with patch.object(providers, "bennett_events", side_effect=ProviderError("Something failed with invalid_grant word")):
            providers.sync("bennett")
        s1 = store.sync_states()["bennett"]
        self.assertEqual(s1["state"], "error")
        self.assertEqual(s1["error_kind"], "unknown")
        self.assertFalse(providers.should_skip_automatic("bennett"))
        self.assertNotIn("diag-secret-token", s1["error"] or "")

        with patch.object(providers, "bennett_events", side_effect=ProviderError("Sign-in canceled. No changes were made.", error_kind="canceled")):
            providers.sync("bennett")
        s2 = store.sync_states()["bennett"]
        self.assertEqual(s2["state"], "error")
        self.assertEqual(s2["error_kind"], "canceled")
        self.assertFalse(providers.should_skip_automatic("bennett"))

        # HTML body instead of ICS -> invalid_response without leaking private feed URL.
        def html_handler(request):
            return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>login</html>")

        providers.transport = httpx.MockTransport(html_handler)
        providers.sync("bennett")
        s3 = store.sync_states()["bennett"]
        self.assertEqual(s3["error_kind"], "invalid_response")
        self.assertNotIn("diag-secret-token", s3["error"] or "")

    def test_desktop_request_allowlists_error_kind_and_migrates_legacy_db(self):
        class FakeProc:
            def __init__(self, stdout, returncode=1):
                self.stdout = stdout
                self.returncode = returncode

        with patch("backend.connectors.outlook_desktop.sys.platform", "win32"), \
             patch("backend.connectors.outlook_desktop.classic_outlook_installed", return_value=True), \
             patch("backend.connectors.outlook_desktop.find_spec", return_value=object()):
            with self.assertRaises(DesktopOutlookError) as ctx:
                desktop_request(
                    "read",
                    runner=lambda *a, **k: FakeProc(json.dumps({
                        "error": "Classic Outlook is not open.",
                        "error_kind": "desktop_closed",
                    })),
                )
            self.assertEqual(ctx.exception.error_kind, "desktop_closed")

            with self.assertRaises(DesktopOutlookError) as ctx2:
                desktop_request(
                    "read",
                    runner=lambda *a, **k: FakeProc(json.dumps({
                        "error": "raw stack trace secret",
                        "error_kind": "unrecognized_kind",
                    })),
                )
            self.assertEqual(ctx2.exception.error_kind, "unknown")
            self.assertNotIn("secret", str(ctx2.exception))

        # Legacy DB containing records, a connection, and non-null sync timestamps survives migration unchanged.
        legacy_db = Path(self.temp.name) / "legacy.sqlite3"
        con = sqlite3.connect(legacy_db)
        con.execute("""
            CREATE TABLE records (
                id TEXT PRIMARY KEY, source TEXT NOT NULL, external_id TEXT,
                payload TEXT NOT NULL, modified INTEGER NOT NULL,
                UNIQUE(source, external_id)
            )
        """)
        con.execute("""
            CREATE TABLE connections (
                provider TEXT PRIMARY KEY, token TEXT NOT NULL, synced TEXT, error TEXT
            )
        """)
        con.execute("""
            CREATE TABLE sync_state (
                provider TEXT PRIMARY KEY, state TEXT NOT NULL, error TEXT,
                last_started TEXT, last_finished TEXT, last_success TEXT
            )
        """)
        con.execute(
            "INSERT INTO records VALUES ('rec-1', 'manual', NULL, ?, 1700000000000000001)",
            (json.dumps({"kind": "task", "title": "Legacy Kept"}),),
        )
        con.execute("INSERT INTO connections VALUES ('google', 'legacy-tok', '2026-12-31T10:00:00+00:00', NULL)")
        con.execute(
            "INSERT INTO sync_state VALUES ('google', 'error', 'Old error', "
            "'2026-12-31T10:00:00+00:00', '2026-12-31T10:01:00+00:00', '2026-12-31T09:00:00+00:00')"
        )
        con.commit()
        con.close()

        cfg = self.make_config("legacy.sqlite3")
        # Running init()/migrate() twice must succeed and keep existing data intact.
        legacy_store = Store(cfg.db)
        legacy_store.init()
        legacy_store.init()
        snap = legacy_store.snapshot(with_connections=True)
        self.assertEqual([r["title"] for r in snap["records"]], ["Legacy Kept"])
        self.assertEqual(snap["connections"]["google"]["synced"], "2026-12-31T10:00:00+00:00")
        migrated_sync = legacy_store.sync_states()["google"]
        self.assertEqual(migrated_sync["state"], "error")
        self.assertEqual(migrated_sync["error"], "Old error")
        self.assertEqual(migrated_sync["last_started"], "2026-12-31T10:00:00+00:00")
        self.assertEqual(migrated_sync["last_finished"], "2026-12-31T10:01:00+00:00")
        self.assertEqual(migrated_sync["last_success"], "2026-12-31T09:00:00+00:00")
        self.assertIsNone(migrated_sync["error_kind"])

        with TestClient(create_app(cfg), base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            ws = client.get("/api/workspace")
            self.assertEqual(ws.status_code, 200)
            self.assertIn("error_kind", ws.json()["connections"]["google"])
            self.assertIsNone(ws.json()["connections"]["google"]["error_kind"])
            sync_res = client.get("/api/sync/status").json()
            g = next(s for s in sync_res["sources"] if s["name"] == "google")
            self.assertIn("error_kind", g)
            self.assertIsNone(g["error_kind"])

    def test_select_account_and_mk_e_unavailable_synthetic(self):
        """Synthetic unit tests for Classic Outlook worker account selection and COM HRESULT mapping."""
        from types import SimpleNamespace
        from backend.connectors import outlook_desktop_worker as worker

        def fake_session(addresses):
            return SimpleNamespace(Accounts=[SimpleNamespace(SmtpAddress=a) for a in addresses])

        # 1. Zero matching accounts -> desktop_unavailable (not desktop_closed)
        with self.assertRaises(worker.DesktopUnavailable) as zctx:
            worker.select_account(fake_session(["user@other.example"]), "")
        self.assertEqual(zctx.exception.error_kind, "desktop_unavailable")
        self.assertIn("No matching Bennett account", str(zctx.exception))

        # 2. Multiple matching accounts without explicit selection -> desktop_unavailable
        with self.assertRaises(worker.DesktopUnavailable) as mctx:
            worker.select_account(fake_session(["a@bennett.edu.in", "b@bennett.edu.in"]), "")
        self.assertEqual(mctx.exception.error_kind, "desktop_unavailable")
        self.assertIn("Multiple Bennett accounts", str(mctx.exception))

        # 3. Single matching account (and disambiguated selection) succeeds
        addr, _ = worker.select_account(fake_session(["a@bennett.edu.in", "b@bennett.edu.in"]), "b@bennett.edu.in")
        self.assertEqual(addr, "b@bennett.edu.in")

        # 4. Synthetic MK_E_UNAVAILABLE COM error maps to desktop_unavailable with non-conclusive message
        import io
        import sys
        import types

        class FakeComError(Exception):
            def __init__(self, hresult):
                super().__init__("synthetic COM failure")
                self.hresult = hresult

        fake_pythoncom = types.ModuleType("pythoncom")
        fake_pythoncom.com_error = FakeComError
        fake_pythoncom.CoInitialize = lambda: None
        fake_pythoncom.CoUninitialize = lambda: None
        fake_win32api = types.ModuleType("win32api")
        fake_win32com = types.ModuleType("win32com")
        fake_win32com_client = types.ModuleType("win32com.client")

        def raise_mk_e_unavailable(_prog_id):
            raise FakeComError(worker.MK_E_UNAVAILABLE)

        fake_win32com_client.GetActiveObject = raise_mk_e_unavailable
        fake_win32com.client = fake_win32com_client

        stdout_buf = io.StringIO()
        with patch.object(worker.sys, "platform", "win32"), \
             patch.dict(sys.modules, {
                 "pythoncom": fake_pythoncom,
                 "win32api": fake_win32api,
                 "win32com": fake_win32com,
                 "win32com.client": fake_win32com_client,
             }), \
             patch.object(sys, "stdin", io.StringIO(json.dumps({"action": "read"}))), \
             patch.object(sys, "stdout", stdout_buf):
            rc = worker.main()
        self.assertEqual(rc, 1)
        payload = json.loads(stdout_buf.getvalue())
        self.assertEqual(payload["error_kind"], "desktop_unavailable")
        self.assertEqual(
            payload["error"],
            "Daymark could not connect to Classic Outlook. Open Classic Outlook with the intended account, wait for it to finish starting, and retry.",
        )

    def test_stale_attempt_cannot_overwrite_newer_success_and_restore_preserves_full_state(self):
        cfg = self.make_config("restore-kind.sqlite3")
        store = Store(cfg.db)
        store.init()
        store.connect("microsoft", "tok")

        # Establish an older failed state with non-null timestamps, counts, and error_kind.
        att1 = store.begin_sync("microsoft", expected_token="tok")
        store.mark_sync("microsoft", "success", imported=4, updated=2, attempt=att1)
        att2 = store.begin_sync("microsoft", expected_token="tok")
        store.mark_sync("microsoft", "error", "Outlook unavailable", attempt=att2, error_kind="desktop_unavailable")
        prior = store.sync_states()["microsoft"]
        self.assertEqual(prior["error_kind"], "desktop_unavailable")
        self.assertEqual((prior["imported"], prior["updated"]), (4, 2))
        self.assertIsNotNone(prior["last_started"])
        self.assertIsNotNone(prior["last_finished"])
        self.assertIsNotNone(prior["last_success"])

        # restore_sync_state restores complete status, timestamps, counts, and error_kind.
        att3 = store.begin_sync("microsoft", expected_token="tok")
        self.assertTrue(store.restore_sync_state("microsoft", prior, attempt=att3))
        restored = store.sync_states()["microsoft"]
        for field in ("state", "error", "error_kind", "last_started", "last_finished", "last_success", "imported", "updated"):
            self.assertEqual(restored[field], prior[field], field)

        # A newer successful attempt clears error and error_kind; a stale attempt cannot overwrite it.
        stale_attempt = "stale-attempt-id"
        att_new = store.begin_sync("microsoft", expected_token="tok")
        store.mark_sync("microsoft", "success", imported=5, updated=1, attempt=att_new)
        winner = store.sync_states()["microsoft"]
        self.assertEqual(winner["state"], "success")
        self.assertIsNone(winner["error"])
        self.assertIsNone(winner["error_kind"])

        store.mark_sync("microsoft", "error", "Stale error", attempt=stale_attempt, error_kind="unavailable")
        self.assertIsNone(store.finish_sync(
            "microsoft", "tok", "tok", {}, None, "Stale error", state="error",
            attempt=stale_attempt, error_kind="unavailable",
        ))
        after = store.sync_states()["microsoft"]
        self.assertEqual(after, winner)

    def test_connect_desktop_outlook_preserves_error_kind_and_prior_snapshot(self):
        cfg = self.make_config("desktop-connect-kind.sqlite3")
        store = Store(cfg.db)
        store.init()
        providers = Providers(cfg, store)

        # Seed a prior successful Classic Outlook snapshot to verify failed reconnect retains it.
        with patch("backend.providers.desktop_request", return_value={
            "account": "student@bennett.edu.in",
            "events": [{
                "id": "ev-1", "subject": "Existing Outlook event", "isAllDay": False,
                "start": {"dateTime": "2027-01-12T09:00:00+05:30"},
                "end": {"dateTime": "2027-01-12T10:00:00+05:30"},
            }],
            "tasks": [],
        }):
            providers.connect_desktop_outlook("student@bennett.edu.in")
        prior_token = store.connection("microsoft")["token"]
        prior_success = store.sync_states()["microsoft"]["last_success"]
        self.assertIsNotNone(prior_success)

        # 1. DesktopOutlookError(error_kind="desktop_unavailable") must persist error_kind="desktop_unavailable".
        def fail_unavailable(*_args, **_kwargs):
            raise DesktopOutlookError(
                "Daymark could not connect to Classic Outlook. Open Classic Outlook with the intended account, wait for it to finish starting, and retry.",
                error_kind="desktop_unavailable",
            )

        with patch("backend.providers.desktop_request", side_effect=fail_unavailable):
            with self.assertRaises(ProviderError) as ctx:
                providers.connect_desktop_outlook("student@bennett.edu.in")
        self.assertEqual(ctx.exception.error_kind, "desktop_unavailable")
        state = store.sync_states()["microsoft"]
        self.assertEqual(state["state"], "error")
        self.assertEqual(state["error_kind"], "desktop_unavailable")
        self.assertEqual(state["last_success"], prior_success)
        self.assertEqual(store.connection("microsoft")["token"], prior_token)
        self.assertEqual([r["title"] for r in store.snapshot()["records"]], ["Existing Outlook event"])

        # 2. Incomplete/invalid snapshot (KeyError/ValueError) persists error_kind="invalid_response".
        with patch("backend.providers.desktop_request", return_value={
            "account": "student@bennett.edu.in",
            "events": [{"id": "bad", "subject": "Broken"}],
            "tasks": [],
        }):
            with self.assertRaises(ProviderError) as ctx:
                providers.connect_desktop_outlook("student@bennett.edu.in")
        self.assertEqual(ctx.exception.error_kind, "invalid_response")
        self.assertEqual(store.sync_states()["microsoft"]["error_kind"], "invalid_response")
        self.assertEqual(store.sync_states()["microsoft"]["last_success"], prior_success)

        # 3. Unexpected exception persists error_kind="unknown" (consistent with sync()).
        with patch("backend.providers.desktop_request", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                providers.connect_desktop_outlook("student@bennett.edu.in")
        self.assertEqual(store.sync_states()["microsoft"]["error_kind"], "unknown")
        self.assertEqual(store.sync_states()["microsoft"]["last_success"], prior_success)

        # 4. Recovery clears both error and error_kind and updates snapshot.
        with patch("backend.providers.desktop_request", return_value={
            "account": "student@bennett.edu.in",
            "events": [{
                "id": "ev-2", "subject": "Recovered Outlook event", "isAllDay": False,
                "start": {"dateTime": "2027-01-13T09:00:00+05:30"},
                "end": {"dateTime": "2027-01-13T10:00:00+05:30"},
            }],
            "tasks": [],
        }):
            providers.connect_desktop_outlook("student@bennett.edu.in")
        recovered = store.sync_states()["microsoft"]
        self.assertEqual(recovered["state"], "success")
        self.assertIsNone(recovered["error"])
        self.assertIsNone(recovered["error_kind"])
        self.assertEqual([r["title"] for r in store.snapshot()["records"]], ["Recovered Outlook event"])

    def test_save_bennett_feed_forwards_error_kind_and_recovers(self):
        from datetime import date, timedelta
        from contextlib import contextmanager

        cfg = self.make_config("bennett-save-kind.sqlite3")
        app = create_app(cfg)
        feed_url = BENNETT_SECRET_URL
        start_day = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        end_day = (date.today() + timedelta(days=2)).strftime("%Y%m%d")
        valid_ics = (
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:b-1\r\n"
            f"DTSTART;VALUE=DATE:{start_day}\r\nDTEND;VALUE=DATE:{end_day}\r\n"
            "SUMMARY:Original Bennett Deadline\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
        ).encode("utf-8")
        updated_ics = valid_ics.replace(b"Original Bennett Deadline", b"Recovered Bennett Deadline")

        class FakeClient:
            def __init__(self, handler):
                self._handler = handler

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            @contextmanager
            def stream(self, _method, _url):
                yield self._handler()

        with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000)) as client:
            store = Store(cfg.db)
            client.get("/api/workspace")
            headers = {"Origin": ORIGIN, "X-Daymark-CSRF": client.cookies.get("daymark_csrf", "")}

            # Seed a connected Bennett feed with 1 event and non-null last_success.
            with patch.object(Providers, "client", return_value=FakeClient(
                lambda: httpx.Response(200, headers={"content-type": "text/calendar"}, content=valid_ics,
                                       request=httpx.Request("GET", feed_url)),
            )):
                r0 = client.post("/api/connections/bennett/start", json={"subscription_url": feed_url}, headers=headers)
            self.assertEqual(r0.status_code, 200)
            prior_success = store.sync_states()["bennett"]["last_success"]
            self.assertIsNotNone(prior_success)
            self.assertEqual([r["title"] for r in store.snapshot()["records"]], ["Original Bennett Deadline"])

            def save_with(handler):
                with patch.object(Providers, "client", return_value=FakeClient(handler)):
                    return client.post("/api/connections/bennett/start", json={"subscription_url": feed_url}, headers=headers)

            # 1. Auth failure (401) -> needs_sign_in + error_kind="auth"
            r = save_with(lambda: httpx.Response(401, request=httpx.Request("GET", feed_url)))
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "auth")
            st = store.sync_states()["bennett"]
            self.assertEqual((st["state"], st["error_kind"], st["last_success"]), ("needs_sign_in", "auth", prior_success))
            self.assertEqual(client.get("/api/workspace").json()["connections"]["bennett"]["error_kind"], "auth")
            self.assertEqual([x["title"] for x in store.snapshot()["records"]], ["Original Bennett Deadline"])

            # 2. Rate limiting (429) -> error + error_kind="rate_limit"
            r = save_with(lambda: httpx.Response(429, request=httpx.Request("GET", feed_url)))
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "rate_limit")
            st = store.sync_states()["bennett"]
            self.assertEqual((st["state"], st["error_kind"], st["last_success"]), ("error", "rate_limit", prior_success))
            self.assertEqual([x["title"] for x in store.snapshot()["records"]], ["Original Bennett Deadline"])

            # 3. 500 containing misleading "unauthorized" text -> unavailable (never inferred as auth)
            r = save_with(lambda: httpx.Response(
                500, json={"error": "unauthorized expired token"},
                request=httpx.Request("GET", feed_url),
            ))
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "unavailable")
            st = store.sync_states()["bennett"]
            self.assertEqual((st["state"], st["error_kind"], st["last_success"]), ("error", "unavailable", prior_success))
            self.assertEqual([x["title"] for x in store.snapshot()["records"]], ["Original Bennett Deadline"])

            # 4. Transport error -> unavailable
            def raise_connect():
                raise httpx.ConnectError("network down", request=httpx.Request("GET", feed_url))

            r = save_with(raise_connect)
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "unavailable")
            self.assertEqual(store.sync_states()["bennett"]["error_kind"], "unavailable")
            self.assertEqual(store.sync_states()["bennett"]["last_success"], prior_success)

            # 5. Invalid ICS content (parse ValueError) -> invalid_response
            r = save_with(lambda: httpx.Response(
                200, headers={"content-type": "text/calendar"}, content=b"NOT A VALID CALENDAR",
                request=httpx.Request("GET", feed_url),
            ))
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "invalid_response")
            self.assertEqual(store.sync_states()["bennett"]["error_kind"], "invalid_response")
            self.assertEqual(store.sync_states()["bennett"]["last_success"], prior_success)
            self.assertEqual([x["title"] for x in store.snapshot()["records"]], ["Original Bennett Deadline"])

            # 6. HTML page response -> invalid_response
            r = save_with(lambda: httpx.Response(
                200, headers={"content-type": "text/html"}, content=b"<html>login</html>",
                request=httpx.Request("GET", feed_url),
            ))
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "invalid_response")
            self.assertEqual(store.sync_states()["bennett"]["error_kind"], "invalid_response")

            # 7. Unexpected RuntimeError -> error_kind="unknown" (not NULL)
            with patch.object(Providers, "verify_bennett", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    client.post("/api/connections/bennett/start", json={"subscription_url": feed_url}, headers=headers)
            self.assertEqual(store.sync_states()["bennett"]["error_kind"], "unknown")
            self.assertEqual(store.sync_states()["bennett"]["last_success"], prior_success)

            # 8. Recovery clears error and error_kind and updates records.
            r = save_with(lambda: httpx.Response(
                200, headers={"content-type": "text/calendar"}, content=updated_ics,
                request=httpx.Request("GET", feed_url),
            ))
            self.assertEqual(r.status_code, 200)
            st = store.sync_states()["bennett"]
            self.assertEqual(st["state"], "success")
            self.assertIsNone(st["error"])
            self.assertIsNone(st["error_kind"])
            self.assertEqual([x["title"] for x in store.snapshot()["records"]], ["Recovered Bennett Deadline"])

    def test_desktop_mail_forwards_error_kind_and_isolates_sync_state(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
        env.update(
            DAYMARK_ORIGIN=ORIGIN,
            DAYMARK_DB=str(Path(self.temp.name) / "desktop-mail-kind.sqlite3"),
            DAYMARK_SYNC_SECONDS="0",
            DAYMARK_PASSWORD="",
            DAYMARK_TOKEN_KEY=self.key,
            DAYMARK_MICROSOFT_MAIL="1",
            DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="",
            DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
        )
        with patch.dict(os.environ, env, clear=True):
            cfg = Settings()
        app = create_app(cfg)
        with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000)) as client:
            store = Store(cfg.db)
            providers = Providers(cfg, store)
            with patch("backend.providers.desktop_request", return_value={
                "account": "student@bennett.edu.in",
                "events": [{
                    "id": "ev-1", "subject": "Calendar Sentinel", "isAllDay": False,
                    "start": {"dateTime": "2027-01-12T09:00:00+05:30"},
                    "end": {"dateTime": "2027-01-12T10:00:00+05:30"},
                }],
                "tasks": [{"id": "t-1", "title": "Task Sentinel", "due": "2027-01-14", "done": False}],
            }):
                providers.connect_desktop_outlook("student@bennett.edu.in")

            def db_snapshot():
                return (
                    store.snapshot()["records"],
                    store.sync_states(),
                    store.connection("microsoft"),
                )

            before = db_snapshot()
            self.assertEqual(before[1]["microsoft"]["state"], "success")
            self.assertIsNotNone(before[1]["microsoft"]["last_success"])

            # 1. DesktopOutlookError(desktop_unavailable) -> HTTP 409, detail preserved, header set, DB unchanged
            with patch("backend.providers.desktop_request", side_effect=DesktopOutlookError(
                "Daymark could not connect to Classic Outlook.", error_kind="desktop_unavailable",
            )):
                r = client.get("/api/outlook/mail")
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json(), {"detail": "Daymark could not connect to Classic Outlook."})
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "desktop_unavailable")
            self.assertEqual(db_snapshot(), before)

            # 2. DesktopOutlookError(unavailable) -> HTTP 409, header set, DB unchanged
            with patch("backend.providers.desktop_request", side_effect=DesktopOutlookError(
                "Classic Outlook did not respond.", error_kind="unavailable",
            )):
                r = client.get("/api/outlook/mail")
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json(), {"detail": "Classic Outlook did not respond."})
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "unavailable")
            self.assertEqual(db_snapshot(), before)

            # 3. Incomplete snapshot -> HTTP 409, invalid_response, DB unchanged
            with patch("backend.providers.desktop_request", return_value={
                "account": "student@bennett.edu.in",
                "messages": "not-a-list",
            }):
                r = client.get("/api/outlook/mail")
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json(), {"detail": "Classic Outlook returned incomplete email headers."})
            self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "invalid_response")
            self.assertEqual(db_snapshot(), before)

            # 3b. Malformed individual desktop-mail headers -> HTTP 409, invalid_response, DB unchanged
            malformed_headers = [
                {"subject": "Missing id"},
                "not-a-dict",
                {"id": "m-bad-from", "from": "faculty@bennett.edu.in"},
                {"id": "m-bad-addr-obj", "from": {"emailAddress": ["bad"]}},
                {"id": "m-bad-addr-val", "from": {"emailAddress": {"address": 123}}},
                {"id": "m-bad-name-val", "from": {"emailAddress": {"name": 456}}},
                {"id": "m-bad-subject", "subject": 789},
                {"id": "m-bad-received", "receivedDateTime": 1700000000},
            ]
            for bad_item in malformed_headers:
                with self.subTest(bad_item=bad_item):
                    with patch("backend.providers.desktop_request", return_value={
                        "account": "student@bennett.edu.in",
                        "messages": [bad_item],
                    }):
                        r = client.get("/api/outlook/mail")
                    self.assertEqual(r.status_code, 409)
                    self.assertEqual(r.headers.get("X-Daymark-Error-Kind"), "invalid_response")
                    self.assertEqual(db_snapshot(), before)

            # 4. Successful mail fetch leaves sync_state, timestamps, counts, records, and token untouched
            with patch("backend.providers.desktop_request", return_value={
                "account": "student@bennett.edu.in",
                "messages": [{
                    "id": "m-1", "subject": "Lab reminder",
                    "from": {"emailAddress": {"address": "faculty@bennett.edu.in"}},
                    "receivedDateTime": "2027-01-01T09:00:00+00:00",
                }],
            }):
                r = client.get("/api/outlook/mail")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()[0]["subject"], "Lab reminder")
            self.assertEqual(db_snapshot(), before)

    def test_bennett_replacement_auth_failure_preserves_working_feed_auto_refresh(self):
        from datetime import date, timedelta
        from contextlib import contextmanager

        cfg = self.make_config("bennett-ab.sqlite3")
        app = create_app(cfg)
        feed_a = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=1&authtoken=feed-a-token"
        feed_b = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=1&authtoken=feed-b-token"
        start_day = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
        end_day = (date.today() + timedelta(days=2)).strftime("%Y%m%d")
        ics_a1 = (
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:ab-1\r\n"
            f"DTSTART;VALUE=DATE:{start_day}\r\nDTEND;VALUE=DATE:{end_day}\r\n"
            "SUMMARY:Feed A Deadline\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
        ).encode("utf-8")
        ics_a2 = ics_a1.replace(b"Feed A Deadline", b"Feed A Refreshed")

        class FakeClient:
            def __init__(self, handler):
                self._handler = handler

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            @contextmanager
            def stream(self, _method, url):
                yield self._handler(url)

        with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000)) as client:
            store = Store(cfg.db)
            providers = Providers(cfg, store)
            client.get("/api/workspace")
            headers = {"Origin": ORIGIN, "X-Daymark-CSRF": client.cookies.get("daymark_csrf", "")}

            # Save working feed A.
            with patch.object(Providers, "client", return_value=FakeClient(
                lambda url: httpx.Response(200, headers={"content-type": "text/calendar"}, content=ics_a1,
                                           request=httpx.Request("GET", url)),
            )):
                r_a = client.post("/api/connections/bennett/start", json={"subscription_url": feed_a}, headers=headers)
            self.assertEqual(r_a.status_code, 200)
            saved_token_a = store.connection("bennett")["token"]
            saved_state_a = store.sync_states()["bennett"]
            self.assertEqual(saved_state_a["state"], "success")
            self.assertIsNone(saved_state_a["error_kind"])
            self.assertFalse(providers.should_skip_automatic("bennett"))

            # Attempt to replace feed A with different candidate feed B that returns 401.
            with patch.object(Providers, "client", return_value=FakeClient(
                lambda url: httpx.Response(401, request=httpx.Request("GET", url)),
            )):
                r_b = client.post("/api/connections/bennett/start", json={"subscription_url": feed_b}, headers=headers)
            self.assertEqual(r_b.status_code, 422)
            self.assertEqual(r_b.headers.get("X-Daymark-Error-Kind"), "auth")

            # Feed A's token, records, sync_state, and automatic-refresh eligibility MUST remain intact.
            self.assertEqual(store.connection("bennett")["token"], saved_token_a)
            self.assertEqual(store.sync_states()["bennett"], saved_state_a)
            self.assertFalse(providers.should_skip_automatic("bennett"))
            self.assertEqual([r["title"] for r in store.snapshot()["records"]], ["Feed A Deadline"])

            # Automatic refresh continues to work on saved feed A.
            with patch.object(Providers, "client", return_value=FakeClient(
                lambda url: httpx.Response(200, headers={"content-type": "text/calendar"}, content=ics_a2,
                                           request=httpx.Request("GET", url)) if url == feed_a
                else httpx.Response(401, request=httpx.Request("GET", url)),
            )):
                providers.sync("bennett")
            self.assertEqual([r["title"] for r in store.snapshot()["records"]], ["Feed A Refreshed"])
            self.assertEqual(store.sync_states()["bennett"]["state"], "success")

            # Control: re-saving the SAME feed A when A itself fails auth MUST pause automatic refresh.
            with patch.object(Providers, "client", return_value=FakeClient(
                lambda url: httpx.Response(401, request=httpx.Request("GET", url)),
            )):
                r_a_fail = client.post("/api/connections/bennett/start", json={"subscription_url": feed_a}, headers=headers)
            self.assertEqual(r_a_fail.status_code, 422)
            self.assertEqual(r_a_fail.headers.get("X-Daymark-Error-Kind"), "auth")
            self.assertEqual(store.sync_states()["bennett"]["state"], "needs_sign_in")
            self.assertEqual(store.sync_states()["bennett"]["error_kind"], "auth")
            self.assertTrue(providers.should_skip_automatic("bennett"))


if __name__ == "__main__":
    unittest.main()
