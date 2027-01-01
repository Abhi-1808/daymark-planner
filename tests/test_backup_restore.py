import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.backup import WorkspaceBackup
from backend.config import Settings
from backend.main import MAX_BACKUP, create_app
from backend.models import Preferences, Record
from backend.store import Store

ORIGIN = "http://localhost:8000"
BENNETT_URL = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=1&authtoken=synth-secret"


class BackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.key = Fernet.generate_key().decode()

    def make_config(self, name="daymark.sqlite3", *, password="", bennett_url=""):
        with patch.dict(os.environ, {
            "DAYMARK_ORIGIN": ORIGIN,
            "DAYMARK_DB": str(Path(self.temp.name) / name),
            "DAYMARK_SYNC_SECONDS": "0",
            "DAYMARK_PASSWORD": password,
            "DAYMARK_CAMU_FILE": "",
            "DAYMARK_BENNETT_ICS": bennett_url,
            "DAYMARK_GOOGLE_CLIENT_ID": "",
            "DAYMARK_GOOGLE_CLIENT_SECRET": "",
            "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "",
            "DAYMARK_MICROSOFT_CLIENT_ID": "",
            "DAYMARK_MICROSOFT_CLIENT_SECRET": "",
            "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": "",
            "DAYMARK_TOKEN_KEY": self.key,
        }):
            return Settings()

    def client(self, cfg):
        return TestClient(create_app(cfg), base_url=ORIGIN, headers={"Origin": ORIGIN})

    def valid_backup_dict(self, *, name="Restored Student", record_title="Restored Lecture"):
        rec_id = uuid4().hex
        mate_id = uuid4().hex
        record = Record(
            kind="event",
            title=record_title,
            notes="Synthetic notes",
            course="CSE101",
            category="class",
            color="blue",
            start="2027-01-10T09:00:00+00:00",
            end="2027-01-10T10:00:00+00:00",
            location="Room 101",
            priority="normal",
            minutes=60,
            busy=True,
        ).model_dump()
        return {
            "version": 1,
            "preferences": {
                "name": name,
                "timezone": "Europe/London",
                "buffer": 15,
                "day_start": 7,
                "day_end": 22,
            },
            "records": [
                {
                    **record,
                    "id": rec_id,
                    "source": "manual",
                    "external_id": None,
                    "modified": 1700000000000000000,
                }
            ],
            "dismissed": [
                {"id": rec_id, "mate": mate_id, "expected": "dup-hash-1"}
            ],
        }

    def post_backup(self, client, payload):
        body = payload if isinstance(payload, (bytes, bytearray)) else json.dumps(payload).encode()
        return client.post("/api/backup", content=body, headers={"Origin": ORIGIN, "Content-Type": "application/json"})

    def test_valid_backup_export_and_restore_round_trip(self):
        src_cfg = self.make_config("source.sqlite3")
        with self.client(src_cfg) as src:
            prefs = src.put("/api/preferences", json={
                "name": "Ada Lovelace", "timezone": "Europe/London",
                "buffer": 20, "day_start": 7, "day_end": 22,
            })
            self.assertEqual(prefs.status_code, 200)
            task = src.post("/api/records", json={
                "kind": "task", "title": "Write proofs", "due": "2027-01-15",
                "priority": "high", "notes": "Synthetic Unicode \u2014 caf\u00e9",
            }).json()
            ev = src.post("/api/records", json={
                "kind": "event", "title": "Seminar",
                "start": "2027-01-12T10:00:00+00:00", "end": "2027-01-12T11:30:00+00:00",
            }).json()
            store = Store(src_cfg.db)
            store.import_records("csv", {
                "ext-row-1": Record(kind="task", title="Imported CSV Task", due="2027-01-20"),
            })
            with store.tx() as conn:
                conn.execute("INSERT INTO dismissed VALUES (?, ?, ?)", (task["id"], ev["id"], "expected-sig"))

            exported = src.get("/api/backup.json")
            self.assertEqual(exported.status_code, 200)
            self.assertEqual(exported.headers.get("cache-control"), "no-store")
            self.assertIn("daymark-backup.json", exported.headers.get("content-disposition", ""))
            payload = exported.json()
            self.assertEqual(set(payload.keys()), {"version", "preferences", "records", "dismissed"})
            self.assertEqual(payload["version"], 1)
            self.assertEqual(len(payload["records"]), 3)

        dst_cfg = self.make_config("dest.sqlite3")
        with self.client(dst_cfg) as dst:
            ws_before = dst.get("/api/workspace").json()
            self.assertTrue(ws_before["can_restore"])
            res = self.post_backup(dst, payload)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), {"count": 3})

            ws_after = dst.get("/api/workspace").json()
            self.assertFalse(ws_after["can_restore"])
            self.assertEqual(ws_after["preferences"], payload["preferences"])
            self.assertEqual(len(ws_after["records"]), 3)
            self.assertEqual(ws_after["dismissed"], payload["dismissed"])
            # Verify external_id survived SQLite restore intact.
            dst_store = Store(dst_cfg.db)
            with dst_store.tx() as conn:
                ext = conn.execute("SELECT source, external_id FROM records WHERE source='csv'").fetchone()
            self.assertEqual((ext["source"], ext["external_id"]), ("csv", "ext-row-1"))

    def test_backup_export_excludes_credentials_tokens_sessions_and_feed_urls(self):
        cfg = self.make_config("secrets.sqlite3", bennett_url=BENNETT_URL)
        with self.client(cfg) as client:
            store = Store(cfg.db)
            store.connect("google", "SUPER_SECRET_GOOGLE_REFRESH_TOKEN")
            store.connect("microsoft", "SUPER_SECRET_MS_REFRESH_TOKEN")
            store.connect("camu", "camu:SUPER_SECRET_CAMU_COOKIE")
            store.issue_session("RAW_SESSION_TOKEN_SECRET")
            with store.tx() as conn:
                conn.execute("INSERT INTO sessions VALUES (?, ?)",
                             ("SESSION_ROW_DIGEST_SECRET", int(time.time()) + 300))
                conn.execute("INSERT INTO oauth_states VALUES (?, ?, ?, ?, ?)",
                             ("STATE_NONCE_SECRET", "google", "SESSION_DIGEST_SECRET", "PKCE_VERIFIER_SECRET", int(time.time()) + 300))
                conn.execute("INSERT OR REPLACE INTO sync_state(provider, state, error) VALUES ('google', 'error', 'SYNC_SECRET_NOTE')")

            raw = client.get("/api/backup.json").text
            for forbidden in (
                "SUPER_SECRET_GOOGLE_REFRESH_TOKEN",
                "SUPER_SECRET_MS_REFRESH_TOKEN",
                "SUPER_SECRET_CAMU_COOKIE",
                "RAW_SESSION_TOKEN_SECRET",
                "SESSION_ROW_DIGEST_SECRET",
                "SESSION_DIGEST_SECRET",
                "synth-secret",
                "lms.bennett.edu.in",
                "STATE_NONCE_SECRET",
                "PKCE_VERIFIER_SECRET",
                "SYNC_SECRET_NOTE",
                '"connections"',
                '"sessions"',
                '"oauth_states"',
                '"sync_state"',
            ):
                self.assertNotIn(forbidden, raw)

        # Also verify a saved sealed feed:... Bennett connection token is excluded.
        cfg_feed = self.make_config("secrets-feed.sqlite3")
        with self.client(cfg_feed) as client_feed:
            feed_store = Store(cfg_feed.db)
            feed_store.connect("bennett", "feed:SEALED_BENNETT_FEED_SECRET")
            raw_feed = client_feed.get("/api/backup.json").text
            self.assertNotIn("SEALED_BENNETT_FEED_SECRET", raw_feed)
            self.assertNotIn("feed:", raw_feed)

    def test_nonempty_workspace_rejects_restore_and_retains_snapshot(self):
        cfg = self.make_config("nonempty.sqlite3")
        with self.client(cfg) as client:
            client.put("/api/preferences", json={
                "name": "KeepMe", "timezone": "UTC", "buffer": 5, "day_start": 9, "day_end": 17,
            })
            kept = client.post("/api/records", json={"kind": "task", "title": "Existing Task", "due": "2027-01-11"}).json()
            before = client.get("/api/workspace").json()
            self.assertFalse(before["can_restore"])

            res = self.post_backup(client, self.valid_backup_dict(name="Overwrite"))
            self.assertEqual(res.status_code, 409)
            after = client.get("/api/workspace").json()
            self.assertEqual(after["preferences"]["name"], "KeepMe")
            self.assertEqual([r["id"] for r in after["records"]], [kept["id"]])

    def test_connected_provider_and_running_sync_reject_restore_and_retain_state(self):
        # Connected provider with empty records
        cfg_conn = self.make_config("conn.sqlite3")
        with self.client(cfg_conn) as client:
            client.put("/api/preferences", json={
                "name": "KeepConn", "timezone": "UTC", "buffer": 10, "day_start": 8, "day_end": 20,
            })
            store = Store(cfg_conn.db)
            store.connect("google", "synthetic-token")
            ws = client.get("/api/workspace").json()
            self.assertFalse(ws["can_restore"])
            res = self.post_backup(client, self.valid_backup_dict(name="Bad"))
            self.assertEqual(res.status_code, 409)
            self.assertEqual(client.get("/api/workspace").json()["preferences"]["name"], "KeepConn")

        # Empty records and empty connections, but sync_state is running
        cfg_run = self.make_config("running.sqlite3")
        with self.client(cfg_run) as client:
            client.put("/api/preferences", json={
                "name": "KeepRun", "timezone": "UTC", "buffer": 10, "day_start": 8, "day_end": 20,
            })
            store = Store(cfg_run.db)
            with store.tx() as conn:
                conn.execute("INSERT INTO sync_state(provider, state) VALUES ('google', 'running')")
            ws = client.get("/api/workspace").json()
            self.assertFalse(ws["can_restore"])
            res = self.post_backup(client, self.valid_backup_dict(name="Bad"))
            self.assertEqual(res.status_code, 409)
            self.assertEqual(client.get("/api/workspace").json()["preferences"]["name"], "KeepRun")
            with store.tx() as conn:
                state = conn.execute("SELECT state FROM sync_state WHERE provider='google'").fetchone()["state"]
            self.assertEqual(state, "running")

        # Inactive and expired sessions rejected directly by Store.restore_backup
        cfg_sess = self.make_config("sess.sqlite3")
        store = Store(cfg_sess.db)
        store.init()
        store.preferences(Preferences(name="KeepSess"))
        with store.tx() as conn:
            conn.execute("INSERT INTO sessions VALUES (?, ?)",
                         (__import__("hashlib").sha256(b"expired-session").hexdigest(), int(time.time()) - 10))
        for bad_session in ("nonexistent-session", "expired-session"):
            ok = store.restore_backup(
                WorkspaceBackup.model_validate(self.valid_backup_dict(name="Bad")),
                session=bad_session,
            )
            self.assertFalse(ok)
        self.assertEqual(store.read_preferences()["name"], "KeepSess")

    def test_restore_succeeds_with_non_running_sync_state_and_empty_backup(self):
        cfg = self.make_config("nonrunning.sqlite3")
        with self.client(cfg) as client:
            store = Store(cfg.db)
            for provider, state in (
                ("google", "error"),
                ("microsoft", "idle"),
                ("bennett", "needs_sign_in"),
                ("camu", "success"),
            ):
                with store.tx() as conn:
                    conn.execute("INSERT OR REPLACE INTO sync_state(provider, state) VALUES (?, ?)", (provider, state))
            ws = client.get("/api/workspace").json()
            self.assertTrue(ws["can_restore"])

            empty_backup = {
                "version": 1,
                "preferences": {"name": "EmptyOK", "timezone": "UTC", "buffer": 5, "day_start": 9, "day_end": 18},
                "records": [],
                "dismissed": [],
            }
            res = self.post_backup(client, empty_backup)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), {"count": 0})
            self.assertEqual(client.get("/api/workspace").json()["preferences"]["name"], "EmptyOK")
            with store.tx() as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM sync_state").fetchone()[0], 0)

    def test_revision_tracks_restore_precondition_tables(self):
        cfg = self.make_config("rev-track.sqlite3")
        store = Store(cfg.db)
        store.init()
        r0 = store.revision()
        with store.tx() as conn:
            conn.execute("INSERT INTO sync_state(provider, state) VALUES ('google', 'running')")
        r1 = store.revision()
        self.assertNotEqual(r0, r1)
        with store.tx() as conn:
            conn.execute("DELETE FROM sync_state")
            conn.execute("INSERT INTO connections(provider, token) VALUES ('bennett', 'orphan-digest')")
        r2 = store.revision()
        self.assertNotEqual(r0, r2)
        self.assertNotEqual(r1, r2)
        with store.tx() as conn:
            conn.execute("DELETE FROM connections")
        self.assertEqual(store.revision(), r0)

    def test_orphaned_bennett_env_connection_reports_cannot_restore(self):
        # Step 1: start with DAYMARK_BENNETT_ICS configured (creates connections row without 'feed:' prefix)
        cfg1 = self.make_config("bennett-orphan.sqlite3", bennett_url=BENNETT_URL)
        with self.client(cfg1) as c1:
            self.assertTrue(c1.get("/api/workspace").json()["connections"]["bennett"]["connected"])
            c1.put("/api/preferences", json={
                "name": "KeepOrphan", "timezone": "Asia/Kolkata", "buffer": 10, "day_start": 8, "day_end": 21,
            })

        # Step 2: restart with DAYMARK_BENNETT_ICS cleared (connection appears disconnected, row remains)
        cfg2 = self.make_config("bennett-orphan.sqlite3", bennett_url="")
        with self.client(cfg2) as c2:
            ws = c2.get("/api/workspace").json()
            self.assertFalse(ws["connections"]["bennett"]["connected"])
            self.assertFalse(any(c.get("connected") for c in ws["connections"].values()))
            self.assertEqual(ws["records"], [])
            # Backend predicate is exposed so UI does not falsely enable Restore.
            self.assertFalse(ws["can_restore"])
            res = self.post_backup(c2, self.valid_backup_dict(name="Overwrite"))
            self.assertEqual(res.status_code, 409)
            self.assertEqual(c2.get("/api/workspace").json()["preferences"]["name"], "KeepOrphan")

    def test_malformed_and_invalid_backup_payloads_rejected_atomically(self):
        cfg = self.make_config("invalid.sqlite3")
        with self.client(cfg) as client:
            client.put("/api/preferences", json={
                "name": "Baseline", "timezone": "UTC", "buffer": 10, "day_start": 8, "day_end": 21,
            })
            base = self.valid_backup_dict()

            def mutate(fn):
                copy = json.loads(json.dumps(base))
                fn(copy)
                return copy

            bad_cases = [
                ("malformed_json", b"{not valid json"),
                ("wrong_version", mutate(lambda d: d.__setitem__("version", 2))),
                ("extra_field", mutate(lambda d: d.__setitem__("unexpected", True))),
                ("bad_hours", mutate(lambda d: d["preferences"].update(day_start=18, day_end=9))),
                ("bad_timezone", mutate(lambda d: d["preferences"].update(timezone="Mars/Olympus"))),
                ("bad_record_dates", mutate(lambda d: d["records"][0].update(
                    start="2027-01-10T11:00:00+00:00", end="2027-01-10T10:00:00+00:00"))),
                ("bad_record_id", mutate(lambda d: d["records"][0].update(id="not-hex"))),
                ("bad_source", mutate(lambda d: d["records"][0].update(source="unknown"))),
                ("manual_with_ext_id", mutate(lambda d: d["records"][0].update(source="manual", external_id="abc"))),
                ("imported_without_ext_id", mutate(lambda d: d["records"][0].update(source="csv", external_id=None))),
                ("duplicate_record_id", mutate(lambda d: d["records"].append(dict(d["records"][0])))),
                ("duplicate_source_key", mutate(lambda d: (
                    d["records"][0].update(source="csv", external_id="dup-1"),
                    d["records"].append({**d["records"][0], "id": uuid4().hex}),
                ))),
                ("duplicate_dismissed_id", mutate(lambda d: d["dismissed"].append(
                    {"id": d["dismissed"][0]["id"], "mate": uuid4().hex, "expected": "other"}))),
                ("bad_dismissed_mate", mutate(lambda d: d["dismissed"][0].update(mate="xyz"))),
                ("empty_dismissed_expected", mutate(lambda d: d["dismissed"][0].update(expected=""))),
                ("missing_version", mutate(lambda d: d.pop("version"))),
                ("missing_preferences", mutate(lambda d: d.pop("preferences"))),
                ("missing_records", mutate(lambda d: d.pop("records"))),
                ("missing_dismissed", mutate(lambda d: d.pop("dismissed"))),
                ("json_array_root", b"[]"),
                ("json_null_root", b"null"),
                ("non_utf8_bytes", b"\xff\xfe\x00"),
                ("connections_key_forbidden", mutate(lambda d: d.__setitem__("connections", {}))),
                ("nested_extra_pref", mutate(lambda d: d["preferences"].update(extra=1))),
                ("modified_negative", mutate(lambda d: d["records"][0].update(modified=-1))),
                ("modified_overflow", mutate(lambda d: d["records"][0].update(modified=2**63))),
                ("modified_bool", mutate(lambda d: d["records"][0].update(modified=True))),
            ]
            for label, payload in bad_cases:
                with self.subTest(label=label):
                    res = self.post_backup(client, payload)
                    self.assertEqual(res.status_code, 422)
                    ws = client.get("/api/workspace").json()
                    self.assertEqual(ws["preferences"]["name"], "Baseline")
                    self.assertEqual(ws["records"], [])
                    self.assertEqual(ws["dismissed"], [])

            oversized = client.post(
                "/api/backup",
                content=b" " * (MAX_BACKUP + 1),
                headers={"Origin": ORIGIN, "Content-Type": "application/json"},
            )
            self.assertEqual(oversized.status_code, 413)
            self.assertEqual(client.get("/api/workspace").json()["preferences"]["name"], "Baseline")

    def test_mid_restore_sqlite_failure_rolls_back_completely(self):
        cfg = self.make_config("rollback.sqlite3")
        store = Store(cfg.db)
        store.init()
        session = "synthetic-session-token"
        store.issue_session(session)
        store.preferences(Preferences(name="OriginalPrefs", timezone="UTC", buffer=12, day_start=9, day_end=18))
        orig_id, orig_mate = uuid4().hex, uuid4().hex
        with store.tx() as conn:
            conn.execute("INSERT INTO dismissed VALUES (?, ?, ?)", (orig_id, orig_mate, "orig-sig"))
            conn.execute("INSERT INTO sync_state(provider, state, error) VALUES ('google', 'error', 'kept')")
            conn.execute("""
                CREATE TRIGGER fail_dismissed_insert
                BEFORE INSERT ON dismissed
                BEGIN
                    SELECT RAISE(ABORT, 'simulated failure');
                END
            """)

        backup = WorkspaceBackup.model_validate(self.valid_backup_dict(name="ShouldRollback"))
        with self.assertRaises(sqlite3.IntegrityError):
            store.restore_backup(backup, session=session)

        self.assertEqual(store.read_preferences()["name"], "OriginalPrefs")
        snap = store.snapshot()
        self.assertEqual(snap["records"], [])
        self.assertEqual(snap["dismissed"], [{"id": orig_id, "mate": orig_mate, "expected": "orig-sig"}])
        with store.tx() as conn:
            row = conn.execute("SELECT state, error FROM sync_state WHERE provider='google'").fetchone()
        self.assertEqual((row["state"], row["error"]), ("error", "kept"))

    def test_restore_and_export_require_auth_when_password_protected(self):
        cfg = self.make_config("protected.sqlite3", password="strong-synthetic-pass")
        with self.client(cfg) as client:
            self.assertEqual(client.get("/api/backup.json").status_code, 401)
            self.assertEqual(self.post_backup(client, self.valid_backup_dict()).status_code, 401)

    def test_restore_rejects_missing_or_cross_origin_csrf(self):
        cfg = self.make_config("csrf.sqlite3")
        with self.client(cfg) as client:
            body = json.dumps(self.valid_backup_dict()).encode()
            cross = client.post(
                "/api/backup",
                content=body,
                headers={"Origin": "https://evil.example", "Content-Type": "application/json"},
            )
            self.assertEqual(cross.status_code, 403)
            self.assertEqual(client.get("/api/workspace").json()["records"], [])


if __name__ == "__main__":
    unittest.main()
