"""Verify Daymark preview, confirm, and /api/workspace persistence on Excel CSV outputs.

Records SHA-256 hashes of every fixture and re-saved file, separates preview
responses from confirm/persistence checks, and emits sanitized JSON with no
absolute local paths or credentials.
"""

import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
FIXTURES = HERE / "fixtures"
RESULTS = HERE / "results"
WORK_DIR = Path(tempfile.gettempdir()) / "daymark-excel-qual-work"
ORIGIN = "http://localhost:8000"
CHECK_FIELDS = (
    "kind", "title", "notes", "course", "location", "start", "end",
    "due", "done", "busy", "repeat", "repeat_until", "skip_days",
    "completed_days", "reminder",
)

sys.path.insert(0, str(REPO_ROOT))

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def test_import(label: str, path: Path, baseline_by_course: dict):
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        decoded = raw.decode("utf-8-sig")
        utf8_ok = True
        utf8_err = None
    except UnicodeDecodeError as exc:
        decoded = None
        utf8_ok = False
        utf8_err = str(exc)

    row_count = None
    if decoded is not None:
        reader = csv.DictReader(io.StringIO(decoded, newline=""))
        row_count = sum(1 for _ in reader)

    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "dest.sqlite3"
        with TestClient(make_app(db), base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
            assert client.get("/api/workspace").status_code == 200
            prev = client.post(
                "/api/import/csv?format=csv&preview=true",
                content=raw,
                headers={"Origin": ORIGIN, "Content-Type": "text/csv"},
            )
            entry = {
                "label": label,
                "file": path.name,
                "byte_len": len(raw),
                "sha256": sha256_bytes(raw),
                "has_utf8_bom": has_bom,
                "utf8_decodable": utf8_ok,
                "utf8_error": utf8_err,
                "csv_data_rows": row_count,
                "preview_status": prev.status_code,
                "preview_body": prev.json() if "json" in prev.headers.get("content-type", "") else prev.text,
                "confirmed": False,
                "confirm_status": None,
                "confirm_body": None,
                "workspace_verified": False,
                "persisted_count": None,
                "persisted_records_checked": None,
                "exact_field_diffs": None,
            }
            if prev.status_code == 200:
                rev = prev.json()["revision"]
                conf = client.post(
                    f"/api/import/csv?format=csv&preview=false&mode=merge&revision={rev}",
                    content=raw,
                    headers={"Origin": ORIGIN, "Content-Type": "text/csv"},
                )
                entry["confirmed"] = True
                entry["confirm_status"] = conf.status_code
                entry["confirm_body"] = conf.json()
                ws = client.get("/api/workspace")
                assert ws.status_code == 200
                dest_recs = ws.json()["records"]
                entry["workspace_verified"] = True
                entry["persisted_count"] = len(dest_recs)

                dest_by_course = {}
                for r in dest_recs:
                    dest_by_course[r["course"]] = r
                diffs = {}
                for course, orig in baseline_by_course.items():
                    got = dest_by_course.get(course)
                    if got is None:
                        diffs[course] = {"missing": True}
                        continue
                    cd = {}
                    for k in CHECK_FIELDS:
                        if orig.get(k) != got.get(k):
                            cd[k] = {"expected": orig.get(k), "actual": got.get(k)}
                    if cd:
                        diffs[course] = cd
                entry["exact_field_diffs"] = diffs
                entry["persisted_records_checked"] = [
                    {
                        "course": r["course"],
                        "title": r["title"],
                        "notes": r["notes"],
                        "title_utf8_hex": r["title"].encode("utf-8").hex(),
                        "notes_utf8_hex": r["notes"].encode("utf-8").hex(),
                    }
                    for r in dest_recs
                ] if label.startswith("uni_") else None
            return entry


def main():
    baseline = json.loads((RESULTS / "export-baseline.json").read_text(encoding="utf-8"))
    uni_base = {r["course"]: r for r in baseline["unicode_only"]["source_records"]}
    full_base = {r["course"]: r for r in baseline["full"]["source_records"]}

    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()

    uni_cases = [
        ("uni_original_no_bom", FIXTURES / "daymark-unicode-only.csv"),
        ("uni_original_with_bom", FIXTURES / "daymark-unicode-only-bom.csv"),
        ("uni_excel_direct_resaved_utf8", WORK_DIR / "resaved_uni_only_direct_utf8.csv"),
        ("uni_excel_direct_resaved_ansi", WORK_DIR / "resaved_uni_only_direct_ansi.csv"),
        ("uni_excel_bom_resaved_utf8", WORK_DIR / "resaved_uni_only_bom_utf8.csv"),
    ]
    full_cases = [
        ("full_original_no_bom", FIXTURES / "daymark-full-export.csv"),
        ("full_original_with_bom", FIXTURES / "daymark-full-export-bom.csv"),
        ("full_excel_direct_resaved_utf8", WORK_DIR / "resaved_full_direct_utf8.csv"),
        ("full_excel_direct_resaved_ansi", WORK_DIR / "resaved_full_direct_ansi.csv"),
        ("full_excel_qt_general_resaved_utf8", WORK_DIR / "resaved_full_qt_general.csv"),
        ("full_excel_qt_all_text_resaved_utf8", WORK_DIR / "resaved_full_qt_all_text.csv"),
    ]

    report = {
        "tested_daymark_sha": git_sha,
        "unicode_only_countercheck": {},
        "full_12_record_reimport": {},
    }
    for label, p in uni_cases:
        res = test_import(label, p, uni_base)
        report["unicode_only_countercheck"][label] = res
        print(f"{label}: preview={res['preview_status']} confirm={res['confirm_status']} persisted={res['persisted_count']} diffs={len(res['exact_field_diffs']) if res['exact_field_diffs'] is not None else 'N/A'}")
    for label, p in full_cases:
        res = test_import(label, p, full_base)
        report["full_12_record_reimport"][label] = res
        print(f"{label}: preview={res['preview_status']} confirm={res['confirm_status']} persisted={res['persisted_count']} diffs={len(res['exact_field_diffs']) if res['exact_field_diffs'] is not None else 'N/A'}")

    (RESULTS / "reimport-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Manifest of reproducible fixture and result SHA-256 hashes
    hashes = {}
    for folder in (FIXTURES,):
        for p in sorted(folder.iterdir()):
            if p.is_file():
                hashes[f"fixtures/{p.name}"] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}
    for name in ("export-baseline.json", "excel-probe-results.json", "reimport-results.json"):
        p = RESULTS / name
        if p.exists():
            hashes[f"results/{p.name}"] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}
    for p in sorted(WORK_DIR.glob("resaved_*.csv")):
        hashes[f"excel_temp_output/{p.name}"] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}

    manifest = {"tested_daymark_sha": git_sha, "files": hashes}
    (RESULTS / "manifest-sha256.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote reimport-results.json and manifest-sha256.json ({len(hashes)} hashed files)")


if __name__ == "__main__":
    main()
