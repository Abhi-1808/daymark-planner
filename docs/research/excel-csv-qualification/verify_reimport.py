"""Replay or verify Daymark CSV preview, confirm, and /api/workspace persistence.

Modes:
  replay (default):
    Replays committed fixtures/ and outputs/ through isolated temporary Daymark
    workspaces without requiring Microsoft Excel. Does NOT modify committed
    files unless --out-json / --write-manifest is explicitly requested.
  probe:
    Verifies a new probe run in separate --fixtures-dir, --outputs-dir, and
    --results-dir directories without overwriting historical archived evidence.

Structure validation runs BEFORE constructing any dictionary keyed by course:
  1. Expected and actual record counts match.
  2. Course labels are unique in both datasets.
  3. Actual course labels exactly equal expected course labels.

Field comparison classifies exact differences (`field_differences`) separately
from equivalent instant timestamp normalization (`timestamp_normalizations`).
"""

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
ARCHIVED_FIXTURES = HERE / "fixtures"
ARCHIVED_OUTPUTS = HERE / "outputs"
ARCHIVED_RESULTS = HERE / "results"
ORIGIN = "http://localhost:8000"

EXCEL_OBSERVATION_DAYMARK_SHA = "2eec9f58ba03c78167e18fbd9fe8bab8a1d02e6b"

COMPARED_FIELDS = (
    "kind", "title", "notes", "course", "location", "start", "end",
    "due", "done", "busy", "repeat", "repeat_until", "skip_days",
    "completed_days", "reminder",
)
TIMESTAMP_FIELDS = ("start", "end")
EXCLUDED_FIELDS = ("id", "external_id", "modified", "source")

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


def checked_by_course(records: list[dict], expected_labels: set[str] | None = None) -> tuple[dict[str, dict], list[str]]:
    """Validate count, uniqueness, and exact label set before dict keying."""
    errors: list[str] = []
    labels = [r.get("course") for r in records]
    if any(not isinstance(label, str) or not label for label in labels):
        errors.append("missing_or_empty_course_label")
    if len(set(labels)) != len(labels):
        errors.append("duplicate_course_labels")
    if expected_labels is not None:
        if len(records) != len(expected_labels):
            errors.append(f"record_count_mismatch: expected={len(expected_labels)} actual={len(records)}")
        if set(labels) != expected_labels:
            missing = sorted(expected_labels - set(labels))
            extra = sorted(set(labels) - expected_labels)
            errors.append(f"course_label_set_mismatch: missing={missing} extra={extra}")
    if errors:
        return {}, errors
    return {r["course"]: r for r in records}, []


def is_equivalent_instant(expected: object, actual: object) -> bool:
    """Return True if two ISO 8601 datetime strings represent the exact same instant."""
    if not (isinstance(expected, str) and isinstance(actual, str)):
        return False
    if "T" not in expected or "T" not in actual:
        return False
    try:
        dt_exp = datetime.fromisoformat(expected)
        dt_act = datetime.fromisoformat(actual)
    except ValueError:
        return False
    if dt_exp.tzinfo is None or dt_act.tzinfo is None:
        return False
    return dt_exp == dt_act


def verify_manifest(manifest_path: Path, base_dir: Path) -> tuple[bool, list[str]]:
    """Verify byte length and SHA-256 of every entry in manifest-sha256.json."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for rel, info in sorted(manifest["files"].items()):
        target = base_dir / rel
        if not target.is_file():
            errors.append(f"missing: {rel}")
            continue
        data = target.read_bytes()
        actual_len = len(data)
        actual_sha = sha256_bytes(data)
        if actual_len != info["bytes"]:
            errors.append(f"byte_len_mismatch: {rel} expected={info['bytes']} actual={actual_len}")
        if actual_sha != info["sha256"]:
            errors.append(f"sha256_mismatch: {rel} expected={info['sha256']} actual={actual_sha}")
    return (len(errors) == 0), errors


def test_import(label: str, path: Path, expected_records: list[dict]):
    expected_by_course, exp_errors = checked_by_course(expected_records)
    if exp_errors:
        raise ValueError(f"Invalid baseline for {label}: {exp_errors}")
    expected_labels = set(expected_by_course)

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
                "workspace_read_success": None,
                "structure_matches_expected": None,
                "structure_errors": None,
                "persisted_count": None,
                "field_differences": None,
                "timestamp_normalizations": None,
                "persisted_records_checked": None,
            }
            if prev.status_code == 200:
                rev = prev.json()["revision"]
                conf = client.post(
                    f"/api/import/csv?format=csv&preview=false&mode=merge&revision={rev}",
                    content=raw,
                    headers={"Origin": ORIGIN, "Content-Type": "text/csv"},
                )
                entry["confirm_status"] = conf.status_code
                entry["confirm_body"] = conf.json() if "json" in conf.headers.get("content-type", "") else conf.text
                if conf.status_code != 200:
                    entry["confirmed"] = False
                    return entry

                entry["confirmed"] = True
                ws = client.get("/api/workspace")
                entry["workspace_read_success"] = (ws.status_code == 200)
                if ws.status_code != 200:
                    return entry

                dest_recs = ws.json()["records"]
                entry["persisted_count"] = len(dest_recs)

                dest_by_course, struct_errors = checked_by_course(dest_recs, expected_labels)
                entry["structure_matches_expected"] = (len(struct_errors) == 0)
                entry["structure_errors"] = struct_errors
                if struct_errors:
                    return entry

                field_diffs = {}
                ts_norms = {}
                for course in sorted(expected_labels):
                    orig = expected_by_course[course]
                    got = dest_by_course[course]
                    cd = {}
                    tn = {}
                    for k in COMPARED_FIELDS:
                        exp_val = orig.get(k)
                        got_val = got.get(k)
                        if exp_val != got_val:
                            if k in TIMESTAMP_FIELDS and is_equivalent_instant(exp_val, got_val):
                                tn[k] = {"expected": exp_val, "actual": got_val}
                            else:
                                cd[k] = {"expected": exp_val, "actual": got_val}
                    if cd:
                        field_diffs[course] = cd
                    if tn:
                        ts_norms[course] = tn

                entry["field_differences"] = field_diffs
                entry["timestamp_normalizations"] = ts_norms
                if label.startswith("uni_"):
                    entry["persisted_records_checked"] = [
                        {
                            "course": r["course"],
                            "title": r["title"],
                            "notes": r["notes"],
                            "title_utf8_hex": r["title"].encode("utf-8").hex(),
                            "notes_utf8_hex": r["notes"].encode("utf-8").hex(),
                        }
                        for r in sorted(dest_recs, key=lambda item: item["course"])
                    ]
            return entry


def build_manifest(fixtures_dir: Path, outputs_dir: Path, results_dir: Path, observation_sha: str, replay_sha: str) -> dict:
    hashes = {}
    for folder_name, folder in (("fixtures", fixtures_dir), ("outputs", outputs_dir)):
        for p in sorted(folder.iterdir()):
            if p.is_file():
                hashes[f"{folder_name}/{p.name}"] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}
    for name in ("export-baseline.json", "excel-probe-results.json", "reimport-results.json"):
        p = results_dir / name
        if p.exists():
            hashes[f"results/{name}"] = {"bytes": p.stat().st_size, "sha256": sha256_bytes(p.read_bytes())}
    return {
        "excel_observation_daymark_sha": observation_sha,
        "replay_daymark_sha": replay_sha,
        "files": hashes,
    }


def main():
    parser = argparse.ArgumentParser(description="Replay archived Daymark Excel CSV evidence or verify a new probe run.")
    parser.add_argument("--mode", choices=("replay", "probe"), default="replay")
    parser.add_argument("--fixtures-dir", type=Path, default=None)
    parser.add_argument("--outputs-dir", type=Path, default=None)
    parser.add_argument("--results-dir", type=Path, default=None)
    parser.add_argument("--out-json", type=Path, default=None, help="Optional path to write replay JSON output.")
    parser.add_argument("--write-manifest", action="store_true", help="Explicitly rewrite manifest-sha256.json in results-dir.")
    parser.add_argument("--skip-manifest-check", action="store_true", help="Skip pre-replay manifest verification (used only while intentionally regenerating).")
    args = parser.parse_args()

    fixtures_dir = args.fixtures_dir or ARCHIVED_FIXTURES
    outputs_dir = args.outputs_dir or ARCHIVED_OUTPUTS
    results_dir = args.results_dir or ARCHIVED_RESULTS

    if args.mode == "probe" and (args.outputs_dir is None or args.results_dir is None):
        parser.error("--mode probe requires explicit --outputs-dir and --results-dir (separate from archived evidence).")

    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()

    if args.mode == "replay" and not args.skip_manifest_check:
        manifest_path = results_dir / "manifest-sha256.json"
        if manifest_path.is_file():
            ok, errors = verify_manifest(manifest_path, HERE)
            if not ok:
                for err in errors:
                    print(f"MANIFEST ERROR: {err}", file=sys.stderr)
                sys.exit(1)
            print("Manifest verification: PASSED (all entries match committed byte length and SHA-256).")

    baseline = json.loads((results_dir / "export-baseline.json").read_text(encoding="utf-8"))
    uni_base = baseline["unicode_only"]["source_records"]
    full_base = baseline["full"]["source_records"]

    uni_cases = [
        ("uni_original_no_bom", fixtures_dir / "daymark-unicode-only.csv"),
        ("uni_original_with_bom", fixtures_dir / "daymark-unicode-only-bom.csv"),
        ("uni_excel_direct_resaved_utf8", outputs_dir / "resaved_uni_only_direct_utf8.csv"),
        ("uni_excel_direct_resaved_ansi", outputs_dir / "resaved_uni_only_direct_ansi.csv"),
        ("uni_excel_bom_resaved_utf8", outputs_dir / "resaved_uni_only_bom_utf8.csv"),
    ]
    full_cases = [
        ("full_original_no_bom", fixtures_dir / "daymark-full-export.csv"),
        ("full_original_with_bom", fixtures_dir / "daymark-full-export-bom.csv"),
        ("full_excel_direct_resaved_utf8", outputs_dir / "resaved_full_direct_utf8.csv"),
        ("full_excel_direct_resaved_ansi", outputs_dir / "resaved_full_direct_ansi.csv"),
        ("full_excel_qt_general_resaved_utf8", outputs_dir / "resaved_full_qt_general.csv"),
        ("full_excel_qt_all_text_resaved_utf8", outputs_dir / "resaved_full_qt_all_text.csv"),
    ]

    report = {
        "mode": args.mode,
        "excel_observation_daymark_sha": baseline.get("generated_daymark_sha", EXCEL_OBSERVATION_DAYMARK_SHA),
        "replay_daymark_sha": git_sha,
        "compared_fields": list(COMPARED_FIELDS),
        "timestamp_fields": list(TIMESTAMP_FIELDS),
        "excluded_fields": list(EXCLUDED_FIELDS),
        "unicode_only_countercheck": {},
        "full_12_record_reimport": {},
    }

    for section_key, cases, expected_records in (
        ("unicode_only_countercheck", uni_cases, uni_base),
        ("full_12_record_reimport", full_cases, full_base),
    ):
        for label, path in cases:
            res = test_import(label, path, expected_records)
            report[section_key][label] = res
            diffs_n = len(res["field_differences"]) if res["field_differences"] is not None else "N/A"
            ts_n = len(res["timestamp_normalizations"]) if res["timestamp_normalizations"] is not None else "N/A"
            print(
                f"{label}: preview={res['preview_status']} confirm={res['confirm_status']} "
                f"ws_ok={res['workspace_read_success']} struct_ok={res['structure_matches_expected']} "
                f"persisted={res['persisted_count']} field_diffs={diffs_n} ts_norms={ts_n}"
            )

    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote replay results to {args.out_json}")

    if args.write_manifest:
        manifest = build_manifest(
            fixtures_dir,
            outputs_dir,
            results_dir,
            report["excel_observation_daymark_sha"],
            git_sha,
        )
        manifest_out = results_dir / "manifest-sha256.json"
        manifest_out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Wrote {manifest_out} ({len(manifest['files'])} hashed files)")


if __name__ == "__main__":
    main()
