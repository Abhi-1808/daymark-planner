# Phase 2 — Authorized Import/Export Qualification Closeout (`CON-09`, [#23](https://github.com/Abhi-1808/daymark-planner/issues/23))

- **Date:** 2027-01-01 (IST / UTC)
- **Baseline `origin/main`:** `7d96985d024e891b7249e46152cc49664292dcc7` (PR #42 merge; post-merge CI run [`53071065284`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53071065284) — **success**)
- **Tracking issue:** [#23](https://github.com/Abhi-1808/daymark-planner/issues/23) (`CON-09`) — **reopened** during closeout because it was closed on `2027-01-01T01:00:40Z` (one second after PR #40 merged) with no real institutional-file qualification evidence.
- **Related documents:** [Phase 01 connector qualification matrix](live-provider-verification.md) · [2027-01-01 engineering handover](research/2027-01-01-live-verification-and-handover.md) · [Setup guide — CSV format](setup.md#csv-format)

---

## 1. Completed Phase 2 Pull Requests (Synthetic Qualification)

| Workstream | Completed scope | Evidence boundary | Merge SHA / Head SHA | CI links | Test file(s) | Remaining acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- |
| **PR A — [#40](https://github.com/Abhi-1808/daymark-planner/pull/40)** | Restore eligibility single source of truth (`Store._restore_ready` → read-only `can_restore` in `/api/workspace`, fail-closed `settings.jsx`, `app.jsx` refresh tracking), strict `StrictInt` validation on `BackupRecord.modified`, frontend restore contract | **Synthetic backend and browser checks** (`TestClient` + Playwright `restore_contract()`) | Merge: `bb1165d495e4646dacc9a6af406937edf2efedc5` · Head: `e2cb7af2c75245f0bd3c1410ca765623061ffa3f` | PR: [`53065212959`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53065212959) (push), [`53065231070`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53065231070) (PR) · Main: [`53066072397`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53066072397) | `tests/test_backup_restore.py`, `tests/browser_smoke.py` (`restore_contract`) | Real-user backup/restore walkthrough in a disposable workspace (non-empty/orphan/session recovery UX); follow-up architectural items documented on PR #40 (`GET /api/workspace` single-snapshot read, `BackupRecord.external_id` bounds, validation outside `BEGIN IMMEDIATE`). |
| **PR B — [#41](https://github.com/Abhi-1808/daymark-planner/pull/41)** | Direct CSV/ICS HTTP endpoint qualification (`POST /api/import/{source}?format=csv\|ics`), preview→confirm workflow, CSV compact/non-`T` date rejection (`or "T" not in data[key]`), duplicate IDs, merge/replace, stale-revision `409`, exact `10,000`/`10,001` row and `2,000,000`/`2,000,001` byte boundaries, atomic failure retention | **Synthetic fixtures** (`TestClient` + synthetic CSV/ICS uploads; no real institution exports) | Merge: `ff673e728df319194c6e3e0494723831848bc4fa` · Head: `155afd1f6ed7a7057a824a4c83d355bf02444b9f` | PR: [`53067777927`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53067777927) (push), [`53067784957`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53067784957) (PR) · Main: [`53068708501`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53068708501) | `tests/test_direct_imports.py` | Authorized, anonymized institutional CSV/ICS imports; real `VTIMEZONE` / `RRULE` quirks; multi-week overlapping UI workflow; memory/latency profiling at scale. |
| **PR C — [#42](https://github.com/Abhi-1808/daymark-planner/pull/42)** | HTTP CSV round-trip behavior (five fixtures covering all four record kinds: `event` date-only & timed, `task`, `course`, `attendance`), Unicode/quotes/CRLF/multiline, formula-prefix/fullwidth/leading-apostrophe escaping without accumulation across 3 workspaces, response headers, auth (`401`/`200`), credential/feed exclusion, provenance replacement, atomic identity-collision `422` retention | **Synthetic fixtures; spreadsheet applications untested** (`TestClient` only) | Merge: `7d96985d024e891b7249e46152cc49664292dcc7` · Head: `a6837f783af49abc03c09c812fc5248530ee8767` | PR: [`53070220565`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53070220565) (push), [`53070224561`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53070224561) (PR) · Main: [`53071065284`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53071065284) | `tests/test_csv_roundtrip.py` | Opening and re-saving exported CSV (including harmless formula-like text) in a named spreadsheet application (Excel / LibreOffice Calc); real institutional CSV round-trip. |

### Test Baseline Progression (Historical vs Current)

| Baseline | Commit | Backend (`unittest`) | Frontend (`node --test`) | Mobile (`flutter test`) | Notes |
| --- | --- | --- | --- | --- | --- |
| Historical (`release-status.md`, 2026-12-29) | `recover-connectors` | 71 passed | 11 passed | Not listed | Historical pre-Workstream I count |
| Workstream I closeout (2027-01-01) | `b0b784e` | 117 passed | 14 passed | 3 passed | Before PR #35 and Phase 2 |
| After PR #35 (2027-01-01) | `122123a` | 117 passed | 14 passed | 8 passed | +5 `WorkspaceScreen` / `DaymarkApp` widget tests |
| **Current Phase 2 closeout baseline** | **`7d96985`** | **137 passed** | **14 passed** | **8 passed** | +11 (`test_backup_restore.py`), +5 (`test_direct_imports.py`), +4 (`test_csv_roundtrip.py`) |

---

## 2. Supported Contract & Known Limitations

- **CSV round-trip identity & provenance:** CSV preserves supported exported fields (`CSV_FIELDS` in `backend/transfer.py`); it omits and regenerates `id`, `external_id`, and `modified`, and assigns the destination import `source` (for example, `manual` or `google-calendar` becomes `csv` or `camu` depending on the target endpoint).
- **CSV fallback-identity collisions:** Distinct records sharing the CSV fallback identity `(kind, title.casefold(), start, end, due, course.casefold())` can collide on re-import once `external_id` is omitted, returning HTTP `422` (`"Conflicting rows share the same identity"`) without partially importing any row.
- **CSV formula-escaping evidence boundary:** Export escaping tests establish the generated CSV content (leading `'` on formula-risk prefixes, leading whitespace/control characters, fullwidth variants, and genuine leading apostrophes before formula text). Actual Excel, LibreOffice Calc, or Google Sheets parsing/saving behavior requires separate verification.
- **Upstream ICS behaviors (characterized, not changed):** Duplicate ICS `UID`/anchor handling (keeping the first component when `SEQUENCE` is absent/equal; higher `SEQUENCE` wins) and reversed `DTEND < DTSTART` normalization (`ComponentAdapter.span` swapping `start`/`end`) are characterized upstream behaviors of `recurring_ical_events` `3.10.3`.
- **Boundary tests vs performance:** Passing `10,000`-row and `2,000,000`-byte boundary acceptance tests does **not** establish memory or latency performance. Large-file benchmarking remains separate work (Phase 6).

*Additional synthetic-verified contract notes from PR B:* CSV rejects compact date-only (`YYYYMMDD`), space-separated timestamps, and lowercase `t` with HTTP `422` (matching `backend/models.py:11-22`), while compact datetimes containing uppercase `T` (e.g. `20270110T090000`) remain accepted by Python 3.12 `fromisoformat`; ICS continues to accept RFC 5545 `VALUE=DATE:YYYYMMDD`; `STATUS:CANCELLED` ICS items still count toward `MAX_ROWS`; and non-CSV error messages are masked behind `"Check the file format and required fields."` (`backend/main.py:347`).

---

## 3. Remaining Verification Matrix (`#23` Acceptance Criteria)

| Verification Item | Status | Evidence Link or Blocking Dependency |
| --- | --- | --- |
| Authorized, anonymized institutional CSV and ICS import | **Blocked** | Requires an authorized, anonymized real institutional export fixture from a consenting user (no synthetic substitute accepted). |
| Multi-week overlapping imports through the actual UI: preview, merge, replace, repeat import, stale-revision rejection, and preservation of unrelated records | **Passed (synthetic fixtures)** | `tests/browser_smoke.py` (`multi_week_import_lifecycle` for both CSV `camu` and ICS `bennett-lms`, plus `exercise()` single-task CSV check). Non-empty `dismissed` preservation was not seeded (`[] == []`). Real institutional exports remain **Blocked**. |
| Restart persistence and invalid-upload retention (UI session in disposable workspace) | **Passed (synthetic fixtures)** | `tests/browser_smoke.py` (`serve_restartable()` stop/exit/restart on fresh port + fresh Chromium context verifying exact API state, Settings `Display name`, Calendar `.timeline-all-day` event, Search hits/misses + updated notes, and malformed valid-first/invalid-later `422` UI retention), complementing `tests/test_direct_imports.py`. |
| Real exported recurrence/timezone formats | **Blocked** | Requires authorized real institutional ICS/CSV exports containing actual `VTIMEZONE`, `RRULE`, `EXDATE`, and `RECURRENCE-ID` patterns. |
| CSV opening and re-saving in a named spreadsheet application, including harmless formula-like text | **Tested — compatibility failures observed** | Synthetic Excel `16.0.20729.20116` COM evidence in [2027-01-02-excel-csv-qualification.md](research/2027-01-02-excel-csv-qualification.md) (archived fixtures, outputs, scripts, and SHA-256 manifest): silent mojibake persistence confirmed on Unicode-only no-BOM direct open → `xlCSVUTF8` save; date-only ISO coercion to `m/d/yyyy` (`422` on re-import); multiline splitting observed with recorded `QueryTables` configuration; no formulas detected in `816` cell observations. **Untested:** Power Query UI (`Data → From Text/CSV`), interactive formula-bar editing, LibreOffice Calc, Google Sheets, and authorized real institutional exports. |

---

## 4. Next Focused Test Task

1. Add a focused browser regression test (extending `tests/browser_smoke.py` without changing production code unless a defect is reproduced) covering **multi-week overlapping imports through the actual UI**: preview, merge, replace, repeat import, stale-revision rejection, unrelated-source preservation, invalid-upload retention, and restart persistence in a disposable workspace.
2. Keep any reproduced defect fix in a separately justified change (with failing regression test first and independent review).
3. Keep [#23](https://github.com/Abhi-1808/daymark-planner/issues/23) **OPEN** until the **Blocked** real-file and spreadsheet-application rows above are completed and linked.
