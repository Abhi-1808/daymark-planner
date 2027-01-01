"""Phase 2 PR B (#23): direct HTTP endpoint qualification for CSV and ICS imports."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import MAX_UPLOAD, create_app
from backend.transfer import MAX_ROWS

ORIGIN = "http://localhost:8000"


def _ics_wrap(*body_lines: str) -> bytes:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Daymark//Synthetic QA//EN",
        *body_lines,
        "END:VCALENDAR",
    ]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def _ics_event(uid: str, summary: str, dtstart: str, dtend: str, *extra: str) -> list[str]:
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"SUMMARY:{summary}",
        f"DTSTART{dtstart}",
        f"DTEND{dtend}",
        *extra,
        "END:VEVENT",
    ]


class DirectImportEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = {key: value for key, value in os.environ.items() if not key.startswith("DAYMARK_")}
        env.update(
            DAYMARK_ORIGIN=ORIGIN,
            DAYMARK_DB=str(Path(self.temp.name) / "daymark.sqlite3"),
            DAYMARK_SYNC_SECONDS="0",
            DAYMARK_PASSWORD="",
            DAYMARK_TOKEN_KEY=Fernet.generate_key().decode(),
            DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="",
            DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
        )
        with patch.dict(os.environ, env, clear=True):
            self.config = Settings()

    def client(self):
        return TestClient(create_app(self.config), base_url=ORIGIN, headers={"Origin": ORIGIN})

    @staticmethod
    def _upload(client, source, fmt, body, *, preview=False, mode="merge", revision=None):
        url = f"/api/import/{source}?format={fmt}&mode={mode}"
        if preview:
            url += "&preview=true"
        if revision is not None:
            url += f"&revision={revision}"
        return client.post(url, content=body)

    @staticmethod
    def _snapshot(client):
        ws = client.get("/api/workspace").json()
        return ws["revision"], ws["records"], ws["preferences"]

    def _seed_baseline(self, client):
        r_manual = client.post("/api/records", json={
            "kind": "task", "title": "Baseline Manual", "due": "2027-01-12",
        })
        self.assertEqual(r_manual.status_code, 201)
        csv_seed = b"kind,title,start,end,external_id\nevent,Baseline CSV,2027-01-10,2027-01-11,base-csv-1\n"
        self.assertEqual(self._upload(client, "csv", "csv", csv_seed).status_code, 200)
        d0 = (date.today() + timedelta(days=2)).strftime("%Y%m%d")
        d1 = (date.today() + timedelta(days=3)).strftime("%Y%m%d")
        ics_seed = _ics_wrap(*_ics_event("base-ics-1", "Baseline ICS", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"))
        self.assertEqual(self._upload(client, "ics", "ics", ics_seed).status_code, 200)
        return self._snapshot(client)

    def test_csv_valid_iso_dates_timestamps_tasks_events_and_rejects_compact_dates(self):
        with self.client() as client:
            # Preview -> confirm workflow with valid ISO date-only, naive local, offset, UTC Z, task, course, attendance
            csv_ok = (
                "kind,title,course,start,end,due,category,attendance,external_id\n"
                "event,All-day ISO,,2027-01-10,2027-01-11,,holiday,,ev-allday\n"
                "event,Naive IST,,2027-01-10T09:00,2027-01-10T10:30,,class,,ev-naive\n"
                "event,Offset Event,,2027-01-10T09:00+02:00,2027-01-10T10:00+02:00,,personal,,ev-off\n"
                "event,UTC Z Event,,2027-01-10T04:00Z,2027-01-10T05:00Z,,personal,,ev-utc\n"
                "task,ISO Task,CSE101,,,2027-01-15,assignment,,tk-1\n"
                "course,Databases,CSE101,,,,personal,,crs-1\n"
                "attendance,Lecture 1,CSE101,,,2027-01-10,personal,present,att-1\n"
            ).encode("utf-8-sig")

            prev = self._upload(client, "csv", "csv", csv_ok, preview=True)
            self.assertEqual(prev.status_code, 200)
            pdata = prev.json()
            self.assertTrue(pdata["preview"])
            self.assertEqual((pdata["count"], pdata["imported"], pdata["updated"], pdata["removed"]), (7, 7, 0, 0))
            self.assertEqual(client.get("/api/workspace").json()["records"], [])

            commit = self._upload(client, "csv", "csv", csv_ok, revision=pdata["revision"])
            self.assertEqual(commit.status_code, 200)
            recs = {r["title"]: r for r in client.get("/api/workspace").json()["records"]}
            self.assertEqual(len(recs), 7)
            self.assertEqual((recs["All-day ISO"]["start"], recs["All-day ISO"]["end"]), ("2027-01-10", "2027-01-11"))
            self.assertEqual(recs["Naive IST"]["start"], "2027-01-10T03:30:00.000+00:00")
            self.assertEqual(recs["Naive IST"]["end"], "2027-01-10T05:00:00.000+00:00")
            self.assertEqual(recs["Offset Event"]["start"], "2027-01-10T07:00:00.000+00:00")
            self.assertEqual(recs["Offset Event"]["end"], "2027-01-10T08:00:00.000+00:00")
            self.assertEqual(recs["UTC Z Event"]["start"], "2027-01-10T04:00:00.000+00:00")
            self.assertEqual(recs["UTC Z Event"]["end"], "2027-01-10T05:00:00.000+00:00")
            self.assertEqual(recs["ISO Task"]["due"], "2027-01-15")
            self.assertEqual(recs["All-day ISO"]["source"], "csv")

            # Compact date-only YYYYMMDD is NOT permitted in CSV (docs/setup.md + as_day require YYYY-MM-DD);
            # it must be rejected with 422 rather than silently converted into a UTC-shifted timestamp.
            before = self._snapshot(client)
            for label, bad_csv in (
                ("compact_start_end", b"kind,title,start,end\nevent,Compact,20270110,20270111\n"),
                ("compact_due", b"kind,title,due\ntask,Compact Due,20270110\n"),
                ("compact_space_time", b"kind,title,start,end\nevent,Space,2027-01-10 09:00,2027-01-10 10:00\n"),
            ):
                with self.subTest(label=label):
                    res = self._upload(client, "csv", "csv", bad_csv)
                    self.assertEqual(res.status_code, 422)
                    self.assertEqual(self._snapshot(client), before)

    def test_ics_direct_endpoint_all_day_compact_utc_tzid_floating_and_todo(self):
        today = date.today()
        d_all0 = (today + timedelta(days=3)).strftime("%Y%m%d")
        d_all1 = (today + timedelta(days=4)).strftime("%Y%m%d")
        d_all_iso = (today + timedelta(days=3)).isoformat()
        d_all1_iso = (today + timedelta(days=4)).isoformat()
        d_timed = (today + timedelta(days=5)).strftime("%Y%m%d")
        d_timed_iso = (today + timedelta(days=5)).isoformat()
        d_next_iso = (today + timedelta(days=6)).isoformat()

        ics = _ics_wrap(
            # RFC 5545 compact date-only all-day event (must stay date-only, not timestamp)
            *_ics_event("ics-allday", "ICS All Day", f";VALUE=DATE:{d_all0}", f";VALUE=DATE:{d_all1}"),
            # UTC Z timestamp
            *_ics_event("ics-utc", "ICS UTC", f":{d_timed}T040000Z", f":{d_timed}T053000Z"),
            # Explicit IANA TZID (cross-midnight in IST: 23:30 IST -> next day 00:30 IST)
            *_ics_event("ics-tz", "ICS Cross Midnight", f";TZID=Asia/Kolkata:{d_timed}T233000",
                        f";TZID=Asia/Kolkata:{(today + timedelta(days=6)).strftime('%Y%m%d')}T003000"),
            # Floating local datetime (no Z, no TZID -> planning zone Asia/Kolkata)
            *_ics_event("ics-float", "ICS Floating", f":{d_timed}T090000", f":{d_timed}T100000"),
            # Transparent (free) event
            *_ics_event("ics-free", "ICS Free", f":{d_timed}T110000Z", f":{d_timed}T120000Z", "TRANSP:TRANSPARENT"),
            # Cancelled event must be skipped
            *_ics_event("ics-cancel", "ICS Cancelled", f":{d_timed}T130000Z", f":{d_timed}T140000Z", "STATUS:CANCELLED"),
            # VTODO with compact date-only DUE
            "BEGIN:VTODO",
            "UID:ics-todo-1",
            "SUMMARY:ICS Task",
            f"DUE;VALUE=DATE:{d_all0}",
            "STATUS:COMPLETED",
            "END:VTODO",
        )
        with self.client() as client:
            prev = self._upload(client, "bennett-lms", "ics", ics, preview=True)
            self.assertEqual(prev.status_code, 200)
            pdata = prev.json()
            self.assertEqual((pdata["count"], pdata["imported"], pdata["removed"]), (6, 6, 0))
            self.assertEqual(pdata["totals"], {"event": 5, "task": 1})
            self.assertEqual(client.get("/api/workspace").json()["records"], [])

            commit = self._upload(client, "bennett-lms", "ics", ics, revision=pdata["revision"])
            self.assertEqual(commit.status_code, 200)
            recs = {r["title"]: r for r in client.get("/api/workspace").json()["records"]}
            self.assertNotIn("ICS Cancelled", recs)
            self.assertEqual((recs["ICS All Day"]["start"], recs["ICS All Day"]["end"]), (d_all_iso, d_all1_iso))
            self.assertEqual(len(recs["ICS All Day"]["start"]), 10)
            self.assertEqual(recs["ICS All Day"]["source"], "bennett-lms")
            self.assertEqual(recs["ICS All Day"]["category"], "assignment")
            self.assertEqual(recs["ICS UTC"]["start"], f"{d_timed_iso}T04:00:00.000+00:00")
            self.assertEqual(recs["ICS Cross Midnight"]["start"], f"{d_timed_iso}T18:00:00.000+00:00")
            self.assertEqual(recs["ICS Cross Midnight"]["end"], f"{d_timed_iso}T19:00:00.000+00:00")
            self.assertEqual(recs["ICS Floating"]["start"], f"{d_timed_iso}T03:30:00.000+00:00")
            self.assertEqual(recs["ICS Floating"]["end"], f"{d_timed_iso}T04:30:00.000+00:00")
            self.assertFalse(recs["ICS Free"]["busy"])
            self.assertEqual((recs["ICS Task"]["kind"], recs["ICS Task"]["due"], recs["ICS Task"]["done"]),
                             ("task", d_all_iso, True))

    def test_duplicate_identities_repeat_import_merge_replace_and_stale_revision(self):
        with self.client() as client:
            # CSV: identical duplicate deduplicates; conflicting duplicate fails atomically (422)
            dup_same = (
                "kind,title,due,external_id\n"
                "task,Same Task,2027-01-15,dup-k1\n"
                "task,Same Task,2027-01-15,dup-k1\n"
            ).encode()
            res = self._upload(client, "csv", "csv", dup_same)
            self.assertEqual(res.status_code, 200)
            self.assertEqual((res.json()["count"], res.json()["imported"]), (1, 1))

            # Repeat import is a no-op (unchanged=1, imported=0, updated=0)
            rep = self._upload(client, "csv", "csv", dup_same)
            self.assertEqual(rep.status_code, 200)
            self.assertEqual((rep.json()["imported"], rep.json()["updated"], rep.json()["unchanged"]), (0, 0, 1))

            before = self._snapshot(client)
            dup_conflict = (
                "kind,title,due,external_id\n"
                "task,Good Row,2027-01-16,new-ok\n"
                "task,Conflict A,2027-01-15,dup-k2\n"
                "task,Conflict B,2027-01-16,dup-k2\n"
            ).encode()
            conflict = self._upload(client, "csv", "csv", dup_conflict)
            self.assertEqual(conflict.status_code, 422)
            self.assertIn("Conflicting rows", conflict.json()["detail"])
            self.assertEqual(self._snapshot(client), before)

            # Content-hash identity (without external_id) repeats idempotently
            no_ext = b"kind,title,due\ntask,No Ext Id,2027-01-17\n"
            self.assertEqual(self._upload(client, "csv", "csv", no_ext).json()["imported"], 1)
            self.assertEqual(self._upload(client, "csv", "csv", no_ext).json()["unchanged"], 1)

            # ICS duplicate UID+anchor keeps the first component via recurring_ical_events when SEQUENCE is absent/equal
            d0 = (date.today() + timedelta(days=3)).strftime("%Y%m%d")
            d1 = (date.today() + timedelta(days=4)).strftime("%Y%m%d")
            ics_dup = _ics_wrap(
                *_ics_event("same-uid", "First Summary", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"),
                *_ics_event("same-uid", "Second Summary", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"),
            )
            ics_prev = self._upload(client, "ics", "ics", ics_dup, preview=True).json()
            self.assertEqual(ics_prev["count"], 1)
            self.assertEqual(self._upload(client, "ics", "ics", ics_dup, revision=ics_prev["revision"]).status_code, 200)
            ics_recs = [r for r in client.get("/api/workspace").json()["records"] if r["source"] == "ics"]
            self.assertEqual([r["title"] for r in ics_recs], ["First Summary"])

            # Repeat ICS import -> unchanged=1; replace without revision -> 409; stale revision after mutation -> 409
            ics_rep = self._upload(client, "ics", "ics", ics_dup).json()
            self.assertEqual((ics_rep["imported"], ics_rep["updated"], ics_rep["unchanged"]), (0, 0, 1))
            before_replace_409 = self._snapshot(client)
            self.assertEqual(self._upload(client, "ics", "ics", ics_dup, mode="replace").status_code, 409)
            self.assertEqual(self._snapshot(client), before_replace_409)

            # mode="merge" updating an existing record reports updated=1; stale explicit revision on merge -> 409
            ics_upd = _ics_wrap(*_ics_event("same-uid", "Updated Summary", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"))
            upd_prev = self._upload(client, "ics", "ics", ics_upd, preview=True, mode="merge").json()
            self.assertEqual((upd_prev["imported"], upd_prev["updated"], upd_prev["removed"]), (0, 1, 0))
            upd_res = self._upload(client, "ics", "ics", ics_upd, mode="merge", revision=upd_prev["revision"])
            self.assertEqual(upd_res.status_code, 200)
            self.assertEqual(upd_res.json()["updated"], 1)

            ics_new = _ics_wrap(*_ics_event("new-uid", "Replacement Event", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"))
            rev = self._upload(client, "ics", "ics", ics_new, preview=True, mode="replace").json()
            self.assertEqual((rev["imported"], rev["removed"]), (1, 1))
            # Mutate same source before confirming -> stale revision rejected (409) on both merge and replace
            ics_mid = _ics_wrap(*_ics_event("mid-uid", "Concurrent Event", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"))
            self.assertEqual(self._upload(client, "ics", "ics", ics_mid, mode="merge").status_code, 200)
            before_stale = self._snapshot(client)
            self.assertEqual(self._upload(client, "ics", "ics", ics_new, mode="replace", revision=rev["revision"]).status_code, 409)
            self.assertEqual(self._snapshot(client), before_stale)
            self.assertEqual(self._upload(client, "ics", "ics", ics_new, mode="merge", revision=upd_prev["revision"]).status_code, 409)
            self.assertEqual(self._snapshot(client), before_stale)
            # Re-preview & confirm replace removes only source='ics' and leaves source='csv' intact
            rev2 = self._upload(client, "ics", "ics", ics_new, preview=True, mode="replace").json()
            self.assertEqual(rev2["removed"], 2)
            self.assertEqual(self._upload(client, "ics", "ics", ics_new, mode="replace", revision=rev2["revision"]).status_code, 200)
            final_recs = client.get("/api/workspace").json()["records"]
            self.assertEqual([r["title"] for r in final_recs if r["source"] == "ics"], ["Replacement Event"])
            self.assertEqual(len([r for r in final_recs if r["source"] == "csv"]), 2)

            # Demo source is rejected on direct import endpoint without mutating state
            before_demo = self._snapshot(client)
            self.assertEqual(self._upload(client, "demo", "csv", b"kind,title\ntask,X\n").status_code, 400)
            self.assertEqual(self._snapshot(client), before_demo)

    def test_csv_and_ics_row_and_byte_boundaries(self):
        with self.client() as client:
            # CSV row boundary: header (row 1) + exactly MAX_ROWS (10,000) data rows passes; 10,001 fails (422)
            header = "kind,title,due,external_id\n"
            csv_10k = (header + "".join(
                f"task,T{i},2027-01-15,id-{i}\n" for i in range(MAX_ROWS)
            )).encode("utf-8")
            ok_10k = self._upload(client, "csv", "csv", csv_10k)
            self.assertEqual(ok_10k.status_code, 200)
            self.assertEqual(ok_10k.json()["count"], MAX_ROWS)

            before = self._snapshot(client)
            csv_10k1 = csv_10k + f"task,T{MAX_ROWS},2027-01-15,id-{MAX_ROWS}\n".encode("utf-8")
            fail_10k1 = self._upload(client, "csv", "csv", csv_10k1)
            self.assertEqual(fail_10k1.status_code, 422)
            self.assertEqual(fail_10k1.json()["detail"], "CSV exceeds the 10,000 record limit")
            self.assertEqual(self._snapshot(client)[0], before[0])

            # Clear CSV rows so ICS count is crisp
            self.assertEqual(client.delete("/api/import/csv").status_code, 200)

            # Byte boundary: exactly MAX_UPLOAD (2,000,000) passes; MAX_UPLOAD + 1 returns 413
            # Spread padding across 20 ignored columns so csv field_size_limit (131,072) is respected.
            col_count = 20
            header_cols = ",".join(f"p{i}" for i in range(col_count))
            base_hdr = f"kind,title,due,external_id,{header_cols}\n"
            base_row_prefix = "task,ExactSize,2027-01-15,sz-1,"
            total_pad = MAX_UPLOAD - len((base_hdr + base_row_prefix).encode("utf-8")) - (col_count - 1) - 1
            base_chunk, extra = divmod(total_pad, col_count)
            chunks = ["x" * (base_chunk + (1 if i < extra else 0)) for i in range(col_count)]
            exact_csv = (base_hdr + base_row_prefix + ",".join(chunks) + "\n").encode("utf-8")
            self.assertEqual(len(exact_csv), MAX_UPLOAD)
            self.assertEqual(self._upload(client, "csv", "csv", exact_csv).status_code, 200)

            before_413 = self._snapshot(client)
            over_csv = exact_csv + b" "
            self.assertEqual(len(over_csv), MAX_UPLOAD + 1)
            res_413 = self._upload(client, "csv", "csv", over_csv)
            self.assertEqual(res_413.status_code, 413)
            self.assertEqual(self._snapshot(client), before_413)

            # ICS byte boundary: exact MAX_UPLOAD passes; MAX_UPLOAD + 1 returns 413
            d0 = (date.today() + timedelta(days=2)).strftime("%Y%m%d")
            d1 = (date.today() + timedelta(days=3)).strftime("%Y%m%d")
            ics_base = _ics_wrap(*_ics_event("ics-sz-1", "Exact ICS", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}"))
            pad_lines = []
            rem = MAX_UPLOAD - len(ics_base)
            line_idx = 0
            while rem > 0:
                prefix = f"X-PAD-{line_idx}:"
                # Keep each property line concise and account for CRLF (2 bytes)
                if rem <= len(prefix) + 2:
                    # Absorb final small remainder into X-PAD-0 value
                    pad_lines[0] = pad_lines[0][:-2] + ("a" * rem) + "\r\n"
                    break
                val_len = min(rem - len(prefix) - 2, 1000)
                pad_lines.append(f"{prefix}{'a' * val_len}\r\n")
                rem -= len(prefix) + val_len + 2
                line_idx += 1
            ics_exact = ics_base.replace(b"END:VCALENDAR\r\n", "".join(pad_lines).encode("ascii") + b"END:VCALENDAR\r\n")
            self.assertEqual(len(ics_exact), MAX_UPLOAD)
            self.assertEqual(self._upload(client, "ics", "ics", ics_exact).status_code, 200)

            before_ics_413 = self._snapshot(client)
            res_ics_413 = self._upload(client, "ics", "ics", ics_exact + b" ")
            self.assertEqual(res_ics_413.status_code, 413)
            self.assertEqual(self._snapshot(client), before_ics_413)

            # ICS occurrence boundary: exactly MAX_ROWS (10,000) passes; 10,001 fails (422)
            # Clear prior ICS so replacement count is unambiguous.
            self.assertEqual(client.delete("/api/import/ics").status_code, 200)
            ev_10k = _ics_wrap(*[
                line
                for i in range(MAX_ROWS)
                for line in _ics_event(f"occ-{i}", f"E{i}", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}")
            ])
            ok_ics_10k = self._upload(client, "ics", "ics", ev_10k)
            self.assertEqual(ok_ics_10k.status_code, 200)
            self.assertEqual(ok_ics_10k.json()["count"], MAX_ROWS)

            before_ics_10k1 = self._snapshot(client)
            ev_10k1 = ev_10k.replace(
                b"END:VCALENDAR\r\n",
                ("\r\n".join(_ics_event(f"occ-{MAX_ROWS}", "E-over", f";VALUE=DATE:{d0}", f";VALUE=DATE:{d1}")) + "\r\nEND:VCALENDAR\r\n").encode(),
            )
            fail_ics_10k1 = self._upload(client, "ics", "ics", ev_10k1)
            self.assertEqual(fail_ics_10k1.status_code, 422)
            self.assertEqual(fail_ics_10k1.json()["detail"], "Check the file format and required fields.")
            self.assertEqual(self._snapshot(client)[0], before_ics_10k1[0])

    def test_failures_and_invalid_later_rows_preserve_existing_workspace(self):
        with self.client() as client:
            before = self._seed_baseline(client)
            bad_uploads = [
                ("csv_missing_headers", "csv", b"title,due\nNo Kind,2027-01-15\n"),
                ("csv_duplicate_headers", "csv", b"kind,title,title\ntask,A,B\n"),
                ("csv_too_many_cols", "csv", b"kind,title\ntask,ValidFirst\ntask,BadSecond,Extra\n"),
                ("csv_bad_utf8", "csv", b"\xff\xfe\x00kind,title\n"),
                ("csv_bad_later_row_date", "csv", b"kind,title,due\ntask,ValidFirst,2027-01-15\ntask,BadDate,2027-02-30\n"),
                ("csv_malformed_quote", "csv", b'kind,title\ntask,ValidFirst\ntask,"Unclosed\n'),
                ("csv_bad_json_skip_days", "csv", b'kind,title,due,skip_days\ntask,Bad,2027-01-15,"[not json"\n'),
                ("ics_empty_bytes", "ics", b""),
                ("ics_non_vcalendar", "ics", b"BEGIN:VJOURNAL\r\nSUMMARY:Nope\r\nEND:VJOURNAL\r\n"),
                ("ics_truncated", "ics", b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nSUMMARY:Cut"),
                ("ics_bad_dtstart", "ics", _ics_wrap("BEGIN:VEVENT", "UID:bad", "SUMMARY:Bad", "DTSTART:notadate", "END:VEVENT")),
                ("ics_valid_then_bad_dtstart", "ics", _ics_wrap(
                    *_ics_event("good-1", "Good First", ";VALUE=DATE:20270110", ";VALUE=DATE:20270111"),
                    "BEGIN:VEVENT", "UID:bad-2", "SUMMARY:Bad Second", "DTSTART:notadate", "END:VEVENT",
                )),
                ("ics_bad_utf8", "ics", b"\xff\xfe\x00"),
            ]
            for label, fmt, body in bad_uploads:
                with self.subTest(label=label):
                    res = self._upload(client, fmt, fmt, body)
                    self.assertEqual(res.status_code, 422, f"{label}: got {res.status_code} {res.text}")
                    self.assertEqual(self._snapshot(client), before, f"{label} mutated workspace")

            # Characterization: recurring_ical_events currently normalizes DTEND < DTSTART by swapping dates
            # rather than rejecting (documented upstream behavior limitation, not fixed in PR B).
            d_hi = (date.today() + timedelta(days=10))
            d_lo = (date.today() + timedelta(days=5))
            swapped = _ics_wrap(*_ics_event("rev", "Backwards", f";VALUE=DATE:{d_hi.strftime('%Y%m%d')}",
                                            f";VALUE=DATE:{d_lo.strftime('%Y%m%d')}"))
            res_swapped = self._upload(client, "ics", "ics", swapped)
            self.assertEqual(res_swapped.status_code, 200)
            rev_rec = next(r for r in client.get("/api/workspace").json()["records"] if r["title"] == "Backwards")
            self.assertEqual((rev_rec["start"], rev_rec["end"]), (d_lo.isoformat(), d_hi.isoformat()))


if __name__ == "__main__":
    unittest.main()
