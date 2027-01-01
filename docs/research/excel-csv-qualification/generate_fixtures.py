"""Generate synthetic Daymark CSV fixtures for Microsoft Excel qualification.

All inputs are synthetic and created in a temporary SQLite workspace via the
real FastAPI HTTP endpoints. No credentials, private records, or local paths
are written into fixtures or outputs.
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
ORIGIN = "http://localhost:8000"

sys.path.insert(0, str(REPO_ROOT))

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.transfer import CSV_FIELDS


def make_app(db_path: Path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
    env.update(
        DAYMARK_ORIGIN=ORIGIN,
        DAYMARK_DB=str(db_path),
        DAYMARK_SYNC_SECONDS="0",
        DAYMARK_PASSWORD="",
        DAYMARK_TOKEN_KEY=Fernet.generate_key().decode(),
        DAYMARK_BENNETT_ICS="",
        DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE="",
        DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE="",
    )
    with patch.dict(os.environ, env, clear=True):
        cfg = Settings()
    return create_app(cfg)


def export_workspace(records, *, legacy_rows=()):
    with tempfile.TemporaryDirectory() as td:
        db_path = Path(td) / "source.sqlite3"
        with TestClient(make_app(db_path), base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            assert client.get("/api/workspace").status_code == 200
            pref = client.put("/api/preferences", json={"timezone": "Asia/Kolkata"}, headers={"Origin": ORIGIN})
            assert pref.status_code == 200, pref.text
            for rec in records:
                resp = client.post("/api/records", json=rec, headers={"Origin": ORIGIN})
                assert resp.status_code == 201, f"{rec.get('course')}: {resp.status_code} {resp.text}"

            if legacy_rows:
                ws = client.get("/api/workspace").json()
                sample_id = next(x["id"] for x in ws["records"] if x["course"] == "APOS_PLAIN")
                con = sqlite3.connect(db_path)
                base_source, base_payload_json, base_modified = con.execute(
                    "SELECT source, payload, modified FROM records WHERE id=?", (sample_id,)
                ).fetchone()
                for rec_id, course, title, notes in legacy_rows:
                    payload = json.loads(base_payload_json)
                    payload["course"] = course
                    payload["title"] = title
                    payload["notes"] = notes
                    payload["start"] = "2027-01-20T09:00:00+05:30"
                    payload["end"] = "2027-01-20T10:00:00+05:30"
                    con.execute(
                        "INSERT INTO records (id, source, external_id, payload, modified) VALUES (?, ?, ?, ?, ?)",
                        (rec_id, base_source, rec_id, json.dumps(payload), base_modified),
                    )
                con.commit()
                con.close()

            exp = client.get("/api/export.csv")
            assert exp.status_code == 200, exp.text
            all_recs = client.get("/api/workspace").json()["records"]
            return {
                "bytes": exp.content,
                "content_type": exp.headers.get("content-type"),
                "content_disposition": exp.headers.get("content-disposition"),
                "headers": [*CSV_FIELDS, "source"],
                "source_records": all_recs,
            }


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic Daymark CSV fixtures into a separate output directory.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Target directory (defaults to a new timestamped directory under system temp so archived evidence is never overwritten).",
    )
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    out_dir = args.out_dir if args.out_dir is not None else Path(tempfile.gettempdir()) / "daymark-excel-qual-runs" / stamp
    fixtures_dir = out_dir / "fixtures"
    results_dir = out_dir / "results"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()

    # Countercheck 1 fixture: Unicode-only task, NO dates, NO multiline fields
    unicode_only_records = [
        {
            "kind": "task",
            "title": "Café résumé — कक्षा — 予定 — 📚",
            "notes": "Plain single-line note: नमस्ते 世界",
            "course": "UNI_ONLY",
        }
    ]
    uni = export_workspace(unicode_only_records)
    (fixtures_dir / "daymark-unicode-only.csv").write_bytes(uni["bytes"])
    (fixtures_dir / "daymark-unicode-only-bom.csv").write_bytes(b"\xef\xbb\xbf" + uni["bytes"])

    # Countercheck 2 fixtures: minimal quoted multiline CSVs (LF and CRLF), no dates/Unicode/quotes
    ml_lf = b'kind,title,notes\r\ntask,ML Test,"Line 1\nLine 2"\r\n'
    ml_crlf = b'kind,title,notes\r\ntask,ML Test,"Line 1\r\nLine 2"\r\n'
    (fixtures_dir / "daymark-minimal-multiline-lf.csv").write_bytes(ml_lf)
    (fixtures_dir / "daymark-minimal-multiline-crlf.csv").write_bytes(ml_crlf)

    # Full 12-record fixture (mirrors original qualification run)
    full_records = [
        {
            "kind": "event",
            "title": 'Café résumé — कक्षा — 予定 — 📚, "quoted"',
            "course": "UNICODE",
            "start": "2027-01-12T09:00:00+05:30",
            "end": "2027-01-12T10:30:00+05:30",
            "notes": 'Line 1, with comma\nLine 2 "quoted"\r\nLine 3: नमस्ते 世界',
            "location": "Room 101, Block A",
            "busy": True,
            "reminder": 15,
        },
        {
            "kind": "event",
            "title": "Date-only seminar",
            "course": "DATEONLY",
            "start": "2027-01-14",
            "end": "2027-01-15",
            "notes": "All-day record",
            "busy": False,
        },
        {
            "kind": "task",
            "title": "Completed task sample",
            "course": "TASK",
            "due": "2027-01-16",
            "done": True,
            "repeat": "daily",
            "repeat_until": "2027-01-20",
            "skip_days": ["2027-01-17"],
            "completed_days": ["2027-01-16"],
            "notes": "Done with list fields",
        },
        {"kind": "event", "title": "=1+1", "course": "F_EQ", "start": "2027-01-18T11:00:00+05:30", "end": "2027-01-18T12:00:00+05:30", "notes": "=SUM(1,2)"},
        {"kind": "event", "title": "+1+2", "course": "F_PLUS", "start": "2027-01-18T12:00:00+05:30", "end": "2027-01-18T13:00:00+05:30", "notes": "+2+3"},
        {"kind": "event", "title": "-3-4", "course": "F_MINUS", "start": "2027-01-18T13:00:00+05:30", "end": "2027-01-18T14:00:00+05:30", "notes": "-5-6"},
        {"kind": "event", "title": "@SUM(1,2)", "course": "F_AT", "start": "2027-01-18T14:00:00+05:30", "end": "2027-01-18T15:00:00+05:30", "notes": "@note"},
        {"kind": "event", "title": "＝1+1", "course": "F_FW", "start": "2027-01-18T15:00:00+05:30", "end": "2027-01-18T16:00:00+05:30", "notes": "＋２"},
        {"kind": "event", "title": "'=keep", "course": "APOS_FORMULA", "start": "2027-01-19T09:00:00+05:30", "end": "2027-01-19T10:00:00+05:30", "notes": "'ordinary"},
        {"kind": "event", "title": "'O'Brien", "course": "APOS_PLAIN", "start": "2027-01-19T10:00:00+05:30", "end": "2027-01-19T11:00:00+05:30", "notes": "plain apostrophe"},
    ]
    legacy_rows = [
        ("legacy-space-eq", "LEGACY_SP", "  =1+1", "  +2+3"),
        ("legacy-tab-eq", "LEGACY_TAB", "\t=1+1", "\t+2+3"),
    ]
    full = export_workspace(full_records, legacy_rows=legacy_rows)
    (fixtures_dir / "daymark-full-export.csv").write_bytes(full["bytes"])
    (fixtures_dir / "daymark-full-export-bom.csv").write_bytes(b"\xef\xbb\xbf" + full["bytes"])

    # Store non-secret expected baselines for verify_reimport.py
    meta = {
        "generated_daymark_sha": git_sha,
        "generated_timestamp_utc": stamp,
        "unicode_only": {
            "content_type": uni["content_type"],
            "content_disposition": uni["content_disposition"],
            "byte_len": len(uni["bytes"]),
            "has_utf8_bom": uni["bytes"].startswith(b"\xef\xbb\xbf"),
            "source_records": uni["source_records"],
        },
        "full": {
            "content_type": full["content_type"],
            "content_disposition": full["content_disposition"],
            "byte_len": len(full["bytes"]),
            "has_utf8_bom": full["bytes"].startswith(b"\xef\xbb\xbf"),
            "headers": full["headers"],
            "source_records": full["source_records"],
        },
    }
    (results_dir / "export-baseline.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote synthetic fixtures to {out_dir} (unicode_only={len(uni['bytes'])}B, full={len(full['bytes'])}B, ml_lf={len(ml_lf)}B, ml_crlf={len(ml_crlf)}B)")


if __name__ == "__main__":
    main()
