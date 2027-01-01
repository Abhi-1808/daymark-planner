# Microsoft Excel `16.0.20729.20116` CSV Qualification Evidence (`CON-09`, [#23](https://github.com/Abhi-1808/daymark-planner/issues/23))

- **Date:** 2027-01-02 (IST / UTC)
- **Evidence class:** `Synthetic verified — Excel COM automation` (not real institutional exports; interactive Power Query UI and interactive formula-bar editing were not tested)
- **Excel observation Daymark commit (`main`):** `2eec9f58ba03c78167e18fbd9fe8bab8a1d02e6b` (PR #44 merge)
- **Replay Daymark commit (`docs/phase2-excel-csv-evidence`):** `407f0a824e50fa4615f55f9c74f6ddc2214c25fa` (docs/evidence-only commit above `2eec9f5`; identical backend/frontend code)
- **Status:** **Tested — compatibility failures observed** (synthetic Excel COM automation; interactive Power Query UI, interactive formula-bar editing, LibreOffice Calc, Google Sheets, and authorized real institutional exports remain untested/blocked)
- **Environment:** Microsoft Excel `16.0` build `20729` (`16.0.20729.20116`), `Microsoft Windows 11 Home Single Language 26300`, locale `en-US` / UI culture `en-US`
- **Excel automation settings:** Invisible isolated Excel COM instance with `AutomationSecurity = 3` (`msoAutomationSecurityForceDisable`), `DisplayAlerts = false`, `EnableEvents = false`, `AskToUpdateLinks = false`
- **Scope:** Evidence only — zero production changes. Adding a UTF-8 BOM to `/api/export.csv` is kept out of this PR as a separate decision/implementation PR; a BOM may improve Unicode direct opening in Excel, but it does **not** resolve date-only coercion or establish Excel round-trip compatibility.
- **Related documents:** [Phase 2 qualification closeout](../phase2-import-export-qualification.md) · [Phase 01 connector matrix](../live-provider-verification.md)

---

## 1. Reproducible Artifacts

All scripts, synthetic fixtures, sanitized result JSON, and SHA-256 hashes live under [`excel-csv-qualification/`](excel-csv-qualification/):

| Path | Purpose |
| --- | --- |
| [`generate_fixtures.py`](excel-csv-qualification/generate_fixtures.py) | Generates synthetic CSVs into a **separate** timestamped temp directory (never overwriting committed evidence) |
| [`run_excel_probe.ps1`](excel-csv-qualification/run_excel_probe.ps1) | Runs the isolated Excel COM scenarios into a **separate** timestamped temp directory, logs full `QueryTables` properties, and writes cell-level `Value2`, `Text`, `Formula`, `HasFormula`, and `NumberFormat` |
| [`verify_reimport.py`](excel-csv-qualification/verify_reimport.py) | Default `--mode replay` verifies manifest hashes and replays committed `fixtures/` and `outputs/` through Daymark without Excel; `--mode probe` validates a new run in separate directories |
| [`fixtures/`](excel-csv-qualification/fixtures/) | 6 byte-preserved synthetic CSV inputs (no-BOM and BOM variants for Unicode-only and full 12-record exports, plus minimal LF/CRLF multiline CSVs) |
| [`outputs/`](excel-csv-qualification/outputs/) | 7 byte-preserved synthetic Excel `16.0.20729.20116` re-saved CSV outputs archived from the recorded probe run |
| [`results/export-baseline.json`](excel-csv-qualification/results/export-baseline.json) | Source record baselines and export headers (`Content-Type: text/csv; charset=utf-8`, `BOM=false`) |
| [`results/excel-probe-results.json`](excel-csv-qualification/results/excel-probe-results.json) | Full cell-level Excel COM probe output (`816` cell observations across scenarios, including repeated observations) |
| [`results/reimport-results.json`](excel-csv-qualification/results/reimport-results.json) | Replay preview, confirm, `workspace_read_success`, `structure_matches_expected`, `field_differences`, and `timestamp_normalizations` results |
| [`results/manifest-sha256.json`](excel-csv-qualification/results/manifest-sha256.json) | SHA-256 hashes and byte lengths for all 16 committed files (`fixtures/`, `outputs/`, `results/`) plus both observation and replay Daymark SHAs |

### Replay Archived Evidence (No Excel Required)

```powershell
python docs/research/excel-csv-qualification/verify_reimport.py
```

By default, replay verifies `results/manifest-sha256.json`, runs all 11 archived cases against isolated temporary Daymark workspaces, prints summary status, and leaves committed files untouched. Pass `--out-json <path>` to save a new replay report elsewhere.

### Run a New Excel Probe (Does Not Overwrite Historical Evidence)

```powershell
$run = Join-Path ([System.IO.Path]::GetTempPath()) "daymark-excel-qual-new-run"
python docs/research/excel-csv-qualification/generate_fixtures.py --out-dir $run
powershell -NoProfile -ExecutionPolicy Bypass -File docs/research/excel-csv-qualification/run_excel_probe.ps1 -FixturesDir "$run\fixtures" -RunDir $run
python docs/research/excel-csv-qualification/verify_reimport.py --mode probe --fixtures-dir "$run\fixtures" --outputs-dir "$run\outputs" --results-dir "$run\results" --out-json "$run\results\reimport-results.json"
```

### Field Comparison Contract (`verify_reimport.py`)

Before constructing any dictionary keyed by `course`, `checked_by_course()` validates:
1. Expected and actual record counts match.
2. `course` labels are non-empty and unique in both expected and actual datasets.
3. Actual `course` labels exactly equal the expected label set.

Persistence checks run only after `confirm_status == 200` and `workspace_read_success == true`:
- **Compared fields (`compared_fields`):** `kind`, `title`, `notes`, `course`, `location`, `start`, `end`, `due`, `done`, `busy`, `repeat`, `repeat_until`, `skip_days`, `completed_days`, `reminder`.
- **Classified separately (`timestamp_fields`):** `start` and `end` differences representing the exact same ISO 8601 instant (for example, `2027-01-20T09:00:00+05:30` vs `2027-01-20T03:30:00.000+00:00`) are recorded under `timestamp_normalizations`, not `field_differences`.
- **Intentionally excluded (`excluded_fields`):** server-regenerated `id`, `external_id`, `modified`, and destination-assigned `source`.

---

## 2. Countercheck 1 — Unicode-Only Task CSV (Silent Corruption Confirmed)

**Fixture:** `daymark-unicode-only.csv` (`367` bytes, `BOM=false`, `kind="task"`, `course="UNI_ONLY"`, `title="Café résumé — कक्षा — 予定 — 📚"`, `notes="Plain single-line note: नमस्ते 世界"`). Contains **no dates** and **no multiline fields**. A BOM-prefixed copy (`daymark-unicode-only-bom.csv`, `370` bytes) was tested alongside it.

### Excel View (`Workbooks.Open`)

| Input | Rows | `title` (`Value2`) | `notes` (`Value2`) | `HasFormula` (`title` / `notes`) |
| --- | --- | --- | --- | --- |
| `daymark-unicode-only.csv` (no BOM) | `2` | `CafÃ© rÃ©sumÃ© â€” à¤•à¤•à¥\x8dà¤·à¤¾ â€” äºˆå®š â€” ðŸ“š` | `Plain single-line note: à¤¨à¤®à¤¸à¥\x8dà¤¤à¥‡ ä¸–ç•Œ` | `false` / `false` |
| `daymark-unicode-only-bom.csv` (with BOM) | `2` | `Café résumé — कक्षा — 予定 — 📚` | `Plain single-line note: नमस्ते 世界` | `false` / `false` |

### Daymark Preview, Confirm & `/api/workspace` Persistence

| File | Bytes / BOM | Preview HTTP | Confirm HTTP | `workspace_read_success` | `structure_matches_expected` | Persisted Count | `field_differences` / `timestamp_normalizations` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [`fixtures/daymark-unicode-only.csv`](excel-csv-qualification/fixtures/daymark-unicode-only.csv) | `367` / `false` | `200` | `200` | `true` | `true` | `1` | `0` / `0` |
| [`fixtures/daymark-unicode-only-bom.csv`](excel-csv-qualification/fixtures/daymark-unicode-only-bom.csv) | `370` / `true` | `200` | `200` | `true` | `true` | `1` | `0` / `0` |
| [`outputs/resaved_uni_only_direct_utf8.csv`](excel-csv-qualification/outputs/resaved_uni_only_direct_utf8.csv) | `446` / `true` | `200` | `200` | `true` | `true` | `1` | **`1` — SILENT MOJIBAKE CORRUPTION** (`title` & `notes` double-encoded) / `0` |
| [`outputs/resaved_uni_only_direct_ansi.csv`](excel-csv-qualification/outputs/resaved_uni_only_direct_ansi.csv) | `367` / `false` | `200` | `200` | `true` | `true` | `1` | `0` / `0` — CP1252 save reverted mojibake bytes back to UTF-8 |
| [`outputs/resaved_uni_only_bom_utf8.csv`](excel-csv-qualification/outputs/resaved_uni_only_bom_utf8.csv) | `370` / `true` | `200` | `200` | `true` | `true` | `1` | `0` / `0` |

**UTF-8 byte evidence for silent corruption (`resaved_uni_only_direct_utf8.csv`):**
- Expected `title` hex: `436166c3a92072c3a973756dc3a920e2809420e0a495e0a495e0a58de0a4b7e0a4be20e2809420e4ba88e5ae9a20e2809420f09f939a`
- Persisted `title` hex: `436166c383c2a92072c383c2a973756dc383c2a920c3a2e282ace2809d20c3a0c2a4e280a2c3a0c2a4e280a2c3a0c2a5c28dc3a0c2a4c2b7c3a0c2a4c2be20c3a2e282ace2809d20c3a4c2bacb86c3a5c2aec5a120c3a2e282ace2809d20c3b0c5b8e2809cc5a1`
- Expected `notes` hex: `506c61696e2073696e676c652d6c696e65206e6f74653a20e0a4a8e0a4aee0a4b8e0a58de0a4a4e0a58720e4b896e7958c`
- Persisted `notes` hex: `506c61696e2073696e676c652d6c696e65206e6f74653a20c3a0c2a4c2a8c3a0c2a4c2aec3a0c2a4c2b8c3a0c2a5c28dc3a0c2a4c2a4c3a0c2a5e280a120c3a4c2b8e28093c3a7e280a2c592`

**Conclusion:** In the earlier 12-record run, date coercion (`'1/14/2027'`) caused HTTP `422` and masked the double-encoded UTF-8 mojibake. When a CSV contains no dates and no multiline fields, **direct open (no BOM) → Save as CSV UTF-8 → Daymark preview (`200`) → confirm (`200`) silently persists mojibake into `/api/workspace`.**

---

## 3. Countercheck 2 — Minimal Quoted Multiline CSV & `QueryTables` Configuration

**Minimal fixtures** (2 CSV rows, 3 columns, zero dates, zero Unicode, zero embedded quotes, zero extra commas):
- `daymark-minimal-multiline-lf.csv` (`48` bytes): `kind,title,notes\r\ntask,ML Test,"Line 1\nLine 2"\r\n`
- `daymark-minimal-multiline-crlf.csv` (`49` bytes): `kind,title,notes\r\ntask,ML Test,"Line 1\r\nLine 2"\r\n`

### Exact `QueryTables` Configuration Recorded

| Property | Value |
| --- | --- |
| Connection type | `"TEXT;<temp copy>.txt"` |
| `TextFilePlatform` | Assigned `65001` (UTF-8); **COM readback returned `98`** (recorded verbatim; Unicode decoded cleanly in the 12-record `QueryTable` run, proving UTF-8 was active on import) |
| `TextFileStartRow` | `1` |
| `TextFileParseType` | `1` (`xlDelimited`) |
| `TextFileTextQualifier` | `1` (`xlTextQualifierDoubleQuote`) |
| Delimiters | `Comma=true`, `Tab=false`, `Semicolon=false`, `Space=false`, `Consecutive=false`, `Other=false` (`""`) |
| `TextFileTrailingMinusNumbers` | `true` |
| `TextFileColumnDataTypes` | All columns set to `2` (`xlTextFormat`) for minimal & all-Text runs; `1` (`xlGeneralFormat`) for General run |
| `BackgroundQuery` property | `true` |
| Refresh call | `Refresh(false)` (synchronous override) |
| `AdjustColumnWidth` | `false` |

### Minimal Multiline Results (`Workbooks.Open` vs `QueryTables`)

| Scenario | Rows (incl. header) | Row 2 (`kind`, `title`, `notes`) | Row 3 (`kind`, `title`, `notes`) |
| --- | --- | --- | --- |
| `lf_direct_open` (`Workbooks.Open`) | **`2`** | `task`, `ML Test`, `Line 1\nLine 2` | — |
| `crlf_direct_open` (`Workbooks.Open`) | **`2`** | `task`, `ML Test`, `Line 1\r\nLine 2` | — |
| `lf_querytable_utf8_text` (`QueryTables`) | **`3`** | `task`, `ML Test`, `Line 1` | **`Line 2"`**, `null`, `null` |
| `crlf_querytable_utf8_text` (`QueryTables`) | **`3`** | `task`, `ML Test`, `Line 1` | **`Line 2"`**, `null`, `null` |

**Conclusion:** Multiline splitting was observed in **Microsoft Excel `16.0.20729.20116` with the recorded `QueryTables` configuration** (`TEXT;`, `TextFileTextQualifier = 1`, `TextFileColumnDataTypes = xlTextFormat`), where both embedded `\n` and `\r\n` split the 2-row CSV into 3 rows and leaked the closing quote into row 3 column A (`kind='Line 2"'`). `Workbooks.Open` kept both minimal LF and CRLF fixtures intact in 2 rows. Modern Power Query (`Data → From Text/CSV` / `Csv.Document`) and other Excel versions were **not** tested here.

---

## 4. Full 12-Record Fixture — Preview vs Persistence & Formula Evidence

### Preview vs Persistence (Strictly Separated)

| File | Bytes / BOM | Preview HTTP | Confirm HTTP | `workspace_read_success` | `structure_matches_expected` | Persisted Count | `field_differences` / `timestamp_normalizations` / Rejection Detail |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [`fixtures/daymark-full-export.csv`](excel-csv-qualification/fixtures/daymark-full-export.csv) | `2,239` / `false` | `200` | `200` | `true` | `true` | `12` | `2` exact diffs (`LEGACY_SP`, `LEGACY_TAB` leading whitespace stripped by `value.strip()` in `backend/transfer.py:70`) / `2` equivalent `+05:30` → `+00:00` timestamp normalizations |
| [`fixtures/daymark-full-export-bom.csv`](excel-csv-qualification/fixtures/daymark-full-export-bom.csv) | `2,242` / `true` | `200` | `200` | `true` | `true` | `12` | Same `2` exact diffs / `2` equivalent timestamp normalizations (`utf-8-sig` accepts BOM) |
| [`outputs/resaved_full_direct_utf8.csv`](excel-csv-qualification/outputs/resaved_full_direct_utf8.csv) | `2,329` / `true` | `422` | `null` | `null` | `null` | `null` | `"CSV row 3: Value error, Invalid isoformat string: '1/14/2027'"` |
| [`outputs/resaved_full_direct_ansi.csv`](excel-csv-qualification/outputs/resaved_full_direct_ansi.csv) | `2,239` / `false` | `422` | `null` | `null` | `null` | `null` | `"CSV row 3: Value error, Invalid isoformat string: '1/14/2027'"` |
| [`outputs/resaved_full_qt_general.csv`](excel-csv-qualification/outputs/resaved_full_qt_general.csv) | `2,297` / `true` | `422` | `null` | `null` | `null` | `null` | `"CSV row 2: Value error, Events need matching start and end date types"` |
| [`outputs/resaved_full_qt_all_text.csv`](excel-csv-qualification/outputs/resaved_full_qt_all_text.csv) | `2,301` / `true` | `422` | `null` | `null` | `null` | `null` | `"CSV row 2: Value error, Events need matching start and end date types"` |

### Formula & Date-Coercion Cell Evidence

> **Narrowed claim:** **No formulas were detected in the inspected cells for these fixtures and opening paths.** Across all scenarios in `excel-probe-results.json`, there were **`816` cell observations across scenarios (including repeated observations of the same fixture cells across open, reopen, and import paths)**, and `HasFormula` was `false` for every observed cell.

Representative cell-level evidence from `direct_open_with_bom` (`direct_open_no_bom` and `reopen_resaved_direct_utf8` showed identical `HasFormula=false` and `NumberFormat` values, with mojibake on `F_FW`):

| `course` | `title` (`Value2`) | `title` `HasFormula` / `NumberFormat` | `notes` (`Value2`) | `notes` `HasFormula` | `start` (`Value2` / `NumberFormat`) | `due` (`Value2` / `NumberFormat`) |
| --- | --- | --- | --- | --- | --- | --- |
| `DATEONLY` | `'Date-only seminar'` | `false` / `General` | `'All-day record'` | `false` | `46401` / `m/d/yyyy` | `null` / `General` |
| `TASK` | `'Completed task sample'` | `false` / `General` | `'Done with list fields'` | `false` | `null` / `General` | `46403` / `m/d/yyyy` |
| `F_EQ` | `"'=1+1"` | `false` / `General` | `"'=SUM(1,2)"` | `false` | `'2027-01-18T05:30:00.000+00:00'` / `General` | `null` / `General` |
| `F_PLUS` | `"'+1+2"` | `false` / `General` | `"'+2+3"` | `false` | `'2027-01-18T06:30:00.000+00:00'` / `General` | `null` / `General` |
| `F_MINUS` | `"'-3-4"` | `false` / `General` | `"'-5-6"` | `false` | `'2027-01-18T07:30:00.000+00:00'` / `General` | `null` / `General` |
| `F_AT` | `"'@SUM(1,2)"` | `false` / `General` | `"'@note"` | `false` | `'2027-01-18T08:30:00.000+00:00'` / `General` | `null` / `General` |
| `F_FW` | `"'＝1+1"` | `false` / `General` | `"'＋２"` | `false` | `'2027-01-18T09:30:00.000+00:00'` / `General` | `null` / `General` |
| `APOS_FORMULA` | `"''=keep"` | `false` / `General` | `"'ordinary"` | `false` | `'2027-01-19T03:30:00.000+00:00'` / `General` | `null` / `General` |
| `APOS_PLAIN` | `"'O'Brien"` | `false` / `General` | `'plain apostrophe'` | `false` | `'2027-01-19T04:30:00.000+00:00'` / `General` | `null` / `General` |
| `LEGACY_SP` | `"'  =1+1"` | `false` / `General` | `"'  +2+3"` | `false` | `'2027-01-20T09:00:00+05:30'` / `General` | `null` / `General` |
| `LEGACY_TAB` | `"'\t=1+1"` | `false` / `General` | `"'\t+2+3"` | `false` | `'2027-01-20T09:00:00+05:30'` / `General` | `null` / `General` |

---

## 5. Key File SHA-256 Hashes

Full list (16 entries) is recorded in [`results/manifest-sha256.json`](excel-csv-qualification/results/manifest-sha256.json).

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `fixtures/daymark-unicode-only.csv` | `367` | `b3e0ae08697fe03eff192da00b8e68b2214e502ff2bfeac0efdd8e898515a51d` |
| `fixtures/daymark-unicode-only-bom.csv` | `370` | `b7fa08aae7d43da0a460a3f48f604831af12450db0a9cec4f580eda16e4ce134` |
| `fixtures/daymark-minimal-multiline-lf.csv` | `48` | `83e9769eb42d3a4022d4a4b0120c6a2d5a14b7615174ad8ebae8298d743e8db2` |
| `fixtures/daymark-minimal-multiline-crlf.csv` | `49` | `785b12b3b76cfdc68427bb65377afa67efaa19a75b4aee7b99f99c7ed71c2b9b` |
| `fixtures/daymark-full-export.csv` | `2,239` | `d06c4d9af3b3f4a4898201f814f31cdca88bd5b77dd12394c981e50f1748a920` |
| `fixtures/daymark-full-export-bom.csv` | `2,242` | `3ab45da37c82245f84606effdc9268450eef83af7868ffaff621328ce834d4ad` |
| `outputs/resaved_uni_only_direct_utf8.csv` | `446` | `1a6d239844eb74aaa1a7e063053abdc6f05d92769efbbe0d8431685ddd198644` |
| `outputs/resaved_full_direct_utf8.csv` | `2,329` | `ae1493796d1e50cc884b7ec01ef03addfea37170797e8ecfd77d1a6c35b1e952` |
| `outputs/resaved_full_qt_all_text.csv` | `2,301` | `d7f43e9fde702e168e06ba776153a864561de6f551f75736ef9aa067685f19f4` |

---

## 6. Out of Scope / Remaining Work

- **Not tested:** interactive Excel Power Query UI (`Data → From Text/CSV` / `Csv.Document`), interactive Excel formula-bar editing, LibreOffice Calc, Google Sheets, and **Blocked** authorized real institutional CSV/ICS exports (`VTIMEZONE`/`RRULE`/`EXDATE`/`RECURRENCE-ID`).
- **Separate implementation decision:** adding a UTF-8 BOM to `GET /api/export.csv` (`backend/main.py:370`) is intentionally **not** included here. It may prevent silent Unicode mojibake during Excel direct open → `xlCSVUTF8` save, but it does **not** prevent date-only coercion (`m/d/yyyy`) or establish general Excel round-trip compatibility.
- **Issue `#23` stays OPEN** pending authorized real institutional export qualification and remaining items.
