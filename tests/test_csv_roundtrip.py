"""Phase 2 PR C (#23): HTTP CSV round-trip, export safety, and format limitations."""

import csv
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.models import Record
from backend.store import Store
from backend.transfer import CSV_FIELDS

ORIGIN = "http://localhost:8000"
BENNETT_URL = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=1&authtoken=synth-csv-secret"


def _normalized(record: dict) -> dict:
    """Drop server-assigned identity/provenance fields not preserved by CSV round-trips."""
    return {k: record[k] for k in CSV_FIELDS}


class CsvRoundTripExportSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.key = Fernet.generate_key().decode()

    def make_config(self, name="daymark.sqlite3", *, password="", bennett_url=""):
        env = {key: value for key, value in os.environ.items() if not key.startswith("DAYMARK_")}
        env.update(
            DAYMARK_ORIGIN=ORIGIN,
            DAYMARK_DB=str(Path(self.temp.name) / name),
            DAYMARK_SYNC_SECONDS="0",
            DAYMARK_PASSWORD=password,
            DAYMARK_TOKEN_KEY=self.key,
            DAYMARK_BENNETT_ICS=bennett_url,
            DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="",
            DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
        )
        with patch.dict(os.environ, env, clear=True):
            return Settings()

    def client(self, cfg):
        return TestClient(create_app(cfg), base_url=ORIGIN, headers={"Origin": ORIGIN})

    def test_full_http_round_trip_covers_all_kinds_text_lists_recurrence_and_dates(self):
        payloads = [
            # Date-only all-day event with Unicode, commas, quotes, multiline notes, recurrence & lists
            {
                "kind": "event",
                "title": 'All-day "Summit", café — परीक्षा \U0001f4c5',
                "notes": "Line 1, with comma\r\nLine 2 \"quoted\"\rLine 3\n日本語テスト",
                "course": "CSE-101",
                "category": "holiday",
                "color": "blue",
                "start": "2027-01-10",
                "end": "2027-01-11",
                "location": 'Hall "A", Floor 2',
                "priority": "high",
                "repeat": "weekly",
                "repeat_until": "2027-03-10",
                "skip_days": ["2027-01-24", "2027-02-07"],
                "completed_days": ["2027-01-17"],
                "minutes": 90,
                "busy": False,
                "reminder": 0,
            },
            # Timed event with explicit offset -> canonical UTC, reminder=None, empty optional strings
            {
                "kind": "event",
                "title": "Timed Lab",
                "notes": "",
                "course": "",
                "category": "class",
                "color": "violet",
                "start": "2027-01-12T09:00:00+05:30",
                "end": "2027-01-12T10:30:00+05:30",
                "location": "",
                "priority": "low",
                "done": False,
                "minutes": 90,
                "busy": True,
                "reminder": None,
                "parent": "",
            },
            # Task with done=True, due date, list fields, recurrence, empty optional start/end
            {
                "kind": "task",
                "title": "Submit report",
                "notes": "Multi\nline\ntask notes",
                "course": "MATH201",
                "category": "assignment",
                "color": "amber",
                "due": "2027-01-20",
                "priority": "high",
                "done": True,
                "repeat": "daily",
                "repeat_until": "2027-01-25",
                "skip_days": ["2027-01-22"],
                "completed_days": ["2027-01-20", "2027-01-21"],
                "minutes": 45,
                "busy": False,
                "reminder": 30,
                "parent": "6d991b781f794d87ae8bb2c5e5d1d7a1",
            },
            # Course with minimal optional fields
            {
                "kind": "course",
                "title": "Operating Systems",
                "course": "CSE210",
                "category": "class",
                "color": "teal",
                "target": 80,
            },
            # Attendance record
            {
                "kind": "attendance",
                "title": "OS Lecture 3",
                "course": "CSE210",
                "due": "2027-01-13",
                "attendance": "excused",
                "color": "rose",
            },
        ]

        src_cfg = self.make_config("source.sqlite3")
        with self.client(src_cfg) as src:
            created = []
            for body in payloads:
                res = src.post("/api/records", json=body)
                self.assertEqual(res.status_code, 201, f"{body['title']}: {res.text}")
                created.append(res.json())

            exported = src.get("/api/export.csv")
            self.assertEqual(exported.status_code, 200)
            self.assertEqual(exported.headers["content-type"], "text/csv; charset=utf-8")
            self.assertEqual(exported.headers.get("content-disposition"), 'attachment; filename="daymark.csv"')
            self.assertEqual(exported.headers.get("cache-control"), "no-store")
            self.assertEqual(exported.headers.get("x-content-type-options"), "nosniff")
            csv_bytes = exported.content
            self.assertTrue(csv_bytes.startswith(b"\xef\xbb\xbf"))
            self.assertFalse(csv_bytes[3:].startswith(b"\xef\xbb\xbf"))
            self.assertEqual(int(exported.headers["content-length"]), len(csv_bytes))
            self.assertIn(b"\r\n", csv_bytes)
            decoded = csv_bytes.decode("utf-8-sig")
            self.assertFalse(decoded.startswith("\ufeff"))
            reader = csv.DictReader(io.StringIO(decoded, newline=""))
            self.assertEqual(tuple(reader.fieldnames), (*CSV_FIELDS, "source"))
            for col in ("id", "external_id", "modified"):
                self.assertNotIn(col, reader.fieldnames)

        # Import into a clean workspace and verify normalized semantic equality + identity/source behavior
        dst_cfg = self.make_config("dest.sqlite3")
        with self.client(dst_cfg) as dst:
            imp = dst.post("/api/import/csv?format=csv", content=csv_bytes)
            self.assertEqual(imp.status_code, 200)
            self.assertEqual((imp.json()["count"], imp.json()["imported"]), (len(created), len(created)))
            imported = dst.get("/api/workspace").json()["records"]
            self.assertEqual(len(imported), len(created))

            expected_by_title = {r["title"]: _normalized(r) for r in created}
            actual_by_title = {r["title"]: _normalized(r) for r in imported}
            self.assertEqual(actual_by_title, expected_by_title)

            # Verify date-only vs timed distinction explicitly
            all_day = actual_by_title[payloads[0]["title"]]
            timed = actual_by_title["Timed Lab"]
            self.assertEqual((len(all_day["start"]), len(all_day["end"])), (10, 10))
            self.assertEqual(timed["start"], "2027-01-12T03:30:00.000+00:00")
            self.assertEqual(timed["end"], "2027-01-12T05:00:00.000+00:00")
            self.assertIsNone(timed["reminder"])
            self.assertEqual(all_day["reminder"], 0)
            self.assertFalse(all_day["busy"])
            self.assertTrue(actual_by_title["Submit report"]["done"])

            # Documented round-trip limitation: id changes and source becomes target import source ('csv')
            orig_ids = {r["id"] for r in created}
            for row in imported:
                self.assertEqual(row["source"], "csv")
                self.assertNotIn(row["id"], orig_ids)

    def test_formula_prefixes_fullwidth_whitespace_and_no_apostrophe_accumulation(self):
        cases = [
            ("eq", "=SUM(1,2)"),
            ("plus", "+1+2"),
            ("minus", "-3-4"),
            ("at", "@cmd"),
            ("fw_eq", "\uff1dSUM(1,2)"),
            ("fw_plus", "\uff0b1"),
            ("fw_minus", "\uff0d1"),
            ("fw_at", "\uff20cmd"),
            ("lead_apos_formula", "'=keep_one"),
            ("double_apos_formula", "''=keep_two"),
            ("lead_apos_space_formula", "' =keep_space_formula"),
            ("lead_apos_plain", "'ordinary"),
        ]
        expected_labels = {label for label, _ in cases}
        self.assertEqual(len(expected_labels), len(cases))

        def checked_by_course(rows, labels_expected):
            rows = list(rows)
            labels = [row["course"] for row in rows]
            self.assertEqual(len(rows), len(labels_expected))
            self.assertEqual(set(labels), labels_expected)
            self.assertEqual(len(set(labels)), len(labels))
            return {row["course"]: row for row in rows}

        def read_csv_checked(raw_bytes, labels_expected):
            self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))
            self.assertFalse(raw_bytes[3:].startswith(b"\xef\xbb\xbf"))
            decoded = raw_bytes.decode("utf-8-sig")
            self.assertFalse(decoded.startswith("\ufeff"))
            reader = csv.DictReader(io.StringIO(decoded, newline=""))
            self.assertEqual(tuple(reader.fieldnames), (*CSV_FIELDS, "source"))
            return checked_by_course(reader, labels_expected)

        # Verify repeated HTTP export -> re-import cycles do not accumulate leading apostrophes
        cfg1 = self.make_config("trip1.sqlite3")
        with self.client(cfg1) as c1:
            for label, text in cases:
                r = c1.post("/api/records", json={"kind": "task", "title": text, "notes": text, "course": label})
                self.assertEqual(r.status_code, 201, label)
            csv1 = c1.get("/api/export.csv").content
            m1 = read_csv_checked(csv1, expected_labels)
            for label, text in cases:
                if label == "lead_apos_plain":
                    self.assertEqual(m1[label]["title"], text)
                    self.assertEqual(m1[label]["notes"], text)
                else:
                    self.assertEqual(m1[label]["title"], "'" + text, label)
                    self.assertEqual(m1[label]["notes"], "'" + text, label)

        cfg2 = self.make_config("trip2.sqlite3")
        with self.client(cfg2) as c2:
            self.assertEqual(c2.post("/api/import/csv?format=csv", content=csv1).status_code, 200)
            ws2 = checked_by_course(c2.get("/api/workspace").json()["records"], expected_labels)
            csv2 = c2.get("/api/export.csv").content
            for label, text in cases:
                self.assertEqual((ws2[label]["title"], ws2[label]["notes"]), (text, text), f"trip1 mismatch for {label}")

        cfg3 = self.make_config("trip3.sqlite3")
        with self.client(cfg3) as c3:
            self.assertEqual(c3.post("/api/import/csv?format=csv", content=csv2).status_code, 200)
            ws3 = checked_by_course(c3.get("/api/workspace").json()["records"], expected_labels)
            csv3 = c3.get("/api/export.csv").content
            for label, text in cases:
                self.assertEqual((ws3[label]["title"], ws3[label]["notes"]), (text, text), f"trip2 apostrophe drift for {label}")

        # Verify order-independent CSV stability: trip1 has source='manual'; trip2 and trip3 have source='csv'
        # (Store.read_snapshot orders by modified, id; batched imports can tie on coarse Windows clocks.)
        m2 = read_csv_checked(csv2, expected_labels)
        m3 = read_csv_checked(csv3, expected_labels)
        self.assertEqual({k: v["source"] for k, v in m1.items()}, {label: "manual" for label, _ in cases})
        self.assertEqual({k: v["source"] for k, v in m2.items()}, {label: "csv" for label, _ in cases})
        self.assertEqual({k: v["source"] for k, v in m3.items()}, {label: "csv" for label, _ in cases})
        self.assertEqual(
            {k: {col: val for col, val in v.items() if col != "source"} for k, v in m1.items()},
            {k: {col: val for col, val in v.items() if col != "source"} for k, v in m2.items()},
        )
        self.assertEqual(m2, m3)

        # Verify HTTP export escapes leading whitespace/control formula risks & source column stored directly in SQLite
        legacy_cfg = self.make_config("legacy-ws.sqlite3")
        with self.client(legacy_cfg) as lc:
            store = Store(legacy_cfg.db)
            legacy_values = [
                ("tab_eq", "\t=unsafe"),
                ("cr_at", "\r@unsafe"),
                ("lf_plus", "\n+unsafe"),
                ("spaces_eq", "  =unsafe"),
                ("spaces_fw_minus", "  \uff0dunsafe"),
            ]
            expected_legacy_labels = {label for label, _ in legacy_values}
            self.assertEqual(len(expected_legacy_labels), len(legacy_values))
            with store.tx() as conn:
                for idx, (label, val) in enumerate(legacy_values):
                    rec = Record(kind="task", title=label).model_dump()
                    rec["title"] = val
                    rec["course"] = label
                    rec["due"] = val
                    conn.execute("INSERT INTO records VALUES (?, '=evil', NULL, ?, ?)",
                                 (f"{idx:032x}", json.dumps(rec), 1700000000000000000 + idx))
            raw_csv_bytes = lc.get("/api/export.csv").content
            rows = read_csv_checked(raw_csv_bytes, expected_legacy_labels)
            for label, val in legacy_values:
                self.assertEqual(rows[label]["title"], "'" + val, label)
                self.assertEqual(rows[label]["due"], "'" + val, label)
                self.assertEqual(rows[label]["source"], "'=evil", label)

    def test_export_excludes_credentials_and_requires_auth_when_protected(self):
        cfg = self.make_config("secrets.sqlite3", bennett_url=BENNETT_URL)
        with self.client(cfg) as client:
            client.post("/api/records", json={"kind": "task", "title": "Visible Task"})
            store = Store(cfg.db)
            store.connect("google", "CSV_SECRET_GOOGLE_TOKEN")
            store.connect("microsoft", "CSV_SECRET_MS_TOKEN")
            store.connect("camu", "camu:CSV_SECRET_CAMU")
            store.issue_session("CSV_SECRET_RAW_SESSION")
            with store.tx() as conn:
                conn.execute("INSERT INTO oauth_states VALUES (?, ?, ?, ?, ?)",
                             ("CSV_SECRET_STATE", "google", "CSV_SECRET_SESS_DIGEST", "CSV_SECRET_VERIFIER", int(time.time()) + 300))
                conn.execute("INSERT OR REPLACE INTO sync_state(provider, state, error) VALUES ('google', 'error', 'CSV_SECRET_SYNC')")
            raw = client.get("/api/export.csv").text
            self.assertIn("Visible Task", raw)
            for secret in (
                "CSV_SECRET_GOOGLE_TOKEN",
                "CSV_SECRET_MS_TOKEN",
                "CSV_SECRET_CAMU",
                "CSV_SECRET_RAW_SESSION",
                "CSV_SECRET_STATE",
                "CSV_SECRET_SESS_DIGEST",
                "CSV_SECRET_VERIFIER",
                "CSV_SECRET_SYNC",
                "synth-csv-secret",
                "lms.bennett.edu.in",
            ):
                self.assertNotIn(secret, raw)

        # Sealed feed:... Bennett token also excluded
        cfg_feed = self.make_config("secrets-feed.sqlite3")
        with self.client(cfg_feed) as cfeed:
            Store(cfg_feed.db).connect("bennett", "feed:CSV_SEALED_FEED_SECRET")
            self.assertNotIn("CSV_SEALED_FEED_SECRET", cfeed.get("/api/export.csv").text)

        # Protected workspace requires auth (401 unauthenticated, 200 authenticated)
        cfg_auth = self.make_config("protected.sqlite3", password="strong-synthetic-pass")
        with self.client(cfg_auth) as cauth:
            self.assertEqual(cauth.get("/api/export.csv").status_code, 401)
            self.assertEqual(cauth.post("/api/login", json={"password": "strong-synthetic-pass"}).status_code, 200)
            ok = cauth.get("/api/export.csv")
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.headers["content-type"], "text/csv; charset=utf-8")
            self.assertEqual(ok.headers.get("content-disposition"), 'attachment; filename="daymark.csv"')
            self.assertEqual(ok.headers.get("cache-control"), "no-store")
            self.assertEqual(ok.headers.get("x-content-type-options"), "nosniff")
            self.assertTrue(ok.content.startswith(b"\xef\xbb\xbf"))
            self.assertFalse(ok.content[3:].startswith(b"\xef\xbb\xbf"))
            self.assertEqual(int(ok.headers["content-length"]), len(ok.content))

    def test_identity_provenance_changes_and_collision_limitation_on_csv_round_trip(self):
        # Non-manual row with external_id/modified loses provenance on export and takes target import source
        src_cfg = self.make_config("prov-src.sqlite3")
        with self.client(src_cfg) as src:
            store = Store(src_cfg.db)
            orig_id = "a" * 32
            orig_mod = 1700000000000000123
            rec = Record(kind="task", title="Provider Task", due="2027-01-18", notes="note one").model_dump()
            with store.tx() as conn:
                conn.execute("INSERT INTO records VALUES (?, 'google-calendar', 'gcal-orig-1', ?, ?)",
                             (orig_id, json.dumps(rec), orig_mod))
            csv_single = src.get("/api/export.csv").content

        dst_cfg = self.make_config("prov-dst.sqlite3")
        with self.client(dst_cfg) as dst:
            imp = dst.post("/api/import/camu?format=csv", content=csv_single)
            self.assertEqual(imp.status_code, 200)
            dst_store = Store(dst_cfg.db)
            with dst_store.tx() as conn:
                row = conn.execute("SELECT id, source, external_id, modified FROM records").fetchone()
            self.assertNotEqual(row["id"], orig_id)
            self.assertEqual(row["source"], "camu")
            self.assertNotEqual(row["external_id"], "gcal-orig-1")
            self.assertNotEqual(row["modified"], orig_mod)

        # Documented limitation: losing external_id on export causes a 422 identity collision on re-import
        # when two distinct rows share (kind, title.casefold(), start, end, due, course.casefold()).
        col_cfg = self.make_config("col-src.sqlite3")
        with self.client(col_cfg) as col:
            self.assertEqual(col.post("/api/records", json={"kind": "task", "title": "Same Key", "due": "2027-01-19", "notes": "A"}).status_code, 201)
            self.assertEqual(col.post("/api/records", json={"kind": "task", "title": "Same Key", "due": "2027-01-19", "notes": "B"}).status_code, 201)
            csv_col = col.get("/api/export.csv").content
        def stable_workspace(client):
            response = client.get("/api/workspace")
            self.assertEqual(response.status_code, 200)
            workspace = response.json()
            return {
                key: workspace[key]
                for key in (
                    "records",
                    "preferences",
                    "dismissed",
                    "revision",
                    "connections",
                    "can_restore",
                )
            }

        col_dst_cfg = self.make_config("col-dst.sqlite3")
        with self.client(col_dst_cfg) as cdst:
            sentinel = cdst.post("/api/records", json={
                "kind": "task", "title": "Sentinel Preserved", "due": "2027-01-25", "notes": "must survive",
            })
            self.assertEqual(sentinel.status_code, 201)
            prefs = cdst.put("/api/preferences", json={
                "name": "Collision Guard",
                "timezone": "Europe/London",
                "buffer": 20,
                "day_start": 7,
                "day_end": 22,
            })
            self.assertEqual(prefs.status_code, 200)
            before = stable_workspace(cdst)
            res = cdst.post("/api/import/csv?format=csv", content=csv_col)
            self.assertEqual(res.status_code, 422)
            self.assertIn("Conflicting rows share the same identity", res.json()["detail"])
            self.assertEqual(stable_workspace(cdst), before)

    def test_http_export_emits_single_utf8_bom_for_populated_and_empty_workspaces(self):
        from backend.transfer import write_csv

        # write_csv() itself stays plain str (BOM is added only at the HTTP response boundary).
        plain = write_csv([])
        self.assertFalse(plain.startswith("\ufeff"))

        # Empty workspace still emits exactly one UTF-8 BOM + valid header + 0 data rows.
        empty_cfg = self.make_config("bom-empty.sqlite3")
        with self.client(empty_cfg) as empty_client:
            resp = empty_client.get("/api/export.csv")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers["content-type"], "text/csv; charset=utf-8")
            self.assertEqual(resp.headers.get("content-disposition"), 'attachment; filename="daymark.csv"')
            self.assertEqual(resp.headers.get("cache-control"), "no-store")
            self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
            raw = resp.content
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertFalse(raw[3:].startswith(b"\xef\xbb\xbf"))
            self.assertEqual(int(resp.headers["content-length"]), len(raw))
            self.assertEqual(len(raw), len(plain.encode("utf-8")) + 3)
            decoded = raw.decode("utf-8-sig")
            self.assertFalse(decoded.startswith("\ufeff"))
            reader = csv.DictReader(io.StringIO(decoded, newline=""))
            self.assertEqual(tuple(reader.fieldnames), (*CSV_FIELDS, "source"))
            self.assertEqual(list(reader), [])

        # Populated workspace: Unicode, multiline notes, formula-like text -> export -> preview -> confirm.
        records = [
            {
                "kind": "task",
                "title": "Café résumé — कक्षा — 予定 — 📚",
                "notes": "Line 1, with comma\nLine 2 \"quoted\"\r\nLine 3: नमस्ते 世界",
                "course": "BOM_UNI",
            },
            {
                "kind": "event",
                "title": "=1+1",
                "notes": "=SUM(1,2)",
                "course": "BOM_EQ",
                "start": "2027-01-18T11:00:00+05:30",
                "end": "2027-01-18T12:00:00+05:30",
            },
        ]
        src_cfg = self.make_config("bom-src.sqlite3")
        with self.client(src_cfg) as src:
            created = {}
            for payload in records:
                res = src.post("/api/records", json=payload)
                self.assertEqual(res.status_code, 201, res.text)
                created[payload["course"]] = res.json()
            exp = src.get("/api/export.csv")
            self.assertEqual(exp.status_code, 200)
            raw = exp.content
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertFalse(raw[3:].startswith(b"\xef\xbb\xbf"))
            self.assertEqual(int(exp.headers["content-length"]), len(raw))
            decoded = raw.decode("utf-8-sig")
            self.assertFalse(decoded.startswith("\ufeff"))
            reader = csv.DictReader(io.StringIO(decoded, newline=""))
            self.assertEqual(tuple(reader.fieldnames), (*CSV_FIELDS, "source"))
            rows = list(reader)
            self.assertEqual(len(rows), 2)
            by_course = {row["course"]: row for row in rows}
            self.assertEqual(set(by_course), {"BOM_UNI", "BOM_EQ"})
            self.assertEqual(by_course["BOM_UNI"]["title"], records[0]["title"])
            self.assertEqual(by_course["BOM_UNI"]["notes"], records[0]["notes"])
            self.assertEqual(by_course["BOM_EQ"]["title"], "'=1+1")
            self.assertEqual(by_course["BOM_EQ"]["notes"], "'=SUM(1,2)")

        dst_cfg = self.make_config("bom-dst.sqlite3")
        with self.client(dst_cfg) as dst:
            prev = dst.post("/api/import/csv?format=csv&preview=true", content=raw)
            self.assertEqual(prev.status_code, 200)
            self.assertEqual((prev.json()["count"], prev.json()["imported"]), (2, 2))
            rev = prev.json()["revision"]
            conf = dst.post(f"/api/import/csv?format=csv&preview=false&mode=merge&revision={rev}", content=raw)
            self.assertEqual(conf.status_code, 200)
            persisted = dst.get("/api/workspace").json()["records"]
            self.assertEqual(len(persisted), 2)
            got = {r["course"]: r for r in persisted}
            self.assertEqual(set(got), {"BOM_UNI", "BOM_EQ"})
            self.assertEqual(_normalized(got["BOM_UNI"]), _normalized(created["BOM_UNI"]))
            self.assertEqual(got["BOM_EQ"]["title"], "=1+1")
            self.assertEqual(got["BOM_EQ"]["notes"], "=SUM(1,2)")
            self.assertEqual(got["BOM_EQ"]["start"], "2027-01-18T05:30:00.000+00:00")
            self.assertEqual(got["BOM_EQ"]["end"], "2027-01-18T06:30:00.000+00:00")


if __name__ == "__main__":
    unittest.main()
