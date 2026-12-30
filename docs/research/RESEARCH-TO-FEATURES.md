# Research-to-features traceability matrix

Connects each research finding to the engineering decision, the source code,
and the validation. Status vocabulary is defined in
[RESEARCH-METHODOLOGY.md](RESEARCH-METHODOLOGY.md#status-vocabulary). A concept
appearing in a proposal is **not** implemented.

Columns: **Finding / source → Decision → Implementation → Validation → Status.**

| Area | Finding (source) | Decision | Implementation | Validation | Status |
| --- | --- | --- | --- | --- | --- |
| Local-first storage | On-device primary state (Kleppmann 2019, D1) | SQLite local-first, FastAPI on device | `backend/store.py`, `backend/main.py` | `tests/test_api.py`; offline smoke | **Implemented and verified** |
| Optimistic concurrency | A schedule can change after preview (Milestone 2 R04) | `revision` hash checked at save | `store.add_plan()`, `main.plan()` | `evidence-results.json` T5–T6; `test_api.py` | **Implemented and verified** |
| Study plan generation | Distributed practice (Dunlosky 2013, L1) | Optional multi-day spreading + exam prep | `frontend/src/planner.js`, `study.jsx` | `tests/planner.test.mjs`; `evidence-results.json` T1–T4 | **Implemented and verified** (technique; learning benefit unmeasured) |
| Study preview | Reviewable plan before save (R02/R04) | Preview + explicit confirm | `frontend/src/study.jsx`, `planner.js` | `test_api.py`, browser smoke | **Implemented and verified** |
| Time boxed context | Proportional timeline reduces time blindness (B4) | Today timeline + time-left | `frontend/src/today.jsx` | browser smoke | **Implemented and verified** (usability effect unmeasured) |
| iCalendar import | RFC 5545 (C1); RFC 10051 task fields (C3) | ICS parse + recurrence expansion | `backend/transfer.py` (`parse_ics`) | `test_api.py` | **Implemented and verified** (excl. RFC 10051 duration fields) |
| Recurrence / DST | DST drift is the common failure (Truto, C4) | Preserve provider time zone | `graph_time()`, `transfer.py` | `test_api.py` | **Implemented but incompletely verified** (no live DST run) |
| OAuth desktop (Google) | Native-app OAuth + PKCE (C6) | Desktop OAuth, account-swap subject | `backend/providers.py` | `test_api.py` | **Implemented but incompletely verified** (no live consent run) |
| OAuth public-client (Microsoft) | Public-client + PKCE (C6) | No-secret localhost mode | `config.py`, `providers.py` | `test_api.py` | **Implemented but incompletely verified** (no live consent run) |
| Outlook sync | Graph calendarView / todo (S2) | Graph + optional mail read | `providers.py` | `test_api.py` | **Implemented but incompletely verified** |
| Classic Outlook (Windows) | Desktop cache fallback (R02) | COM reader | `connectors/outlook_desktop.py` | `test_outlook_desktop.py` (synthetic) | **Implemented but incompletely verified** (no live run) |
| Bennett LMS | Moodle export → ICS feed | Browser sign-in + feed refresh | `backend/campus.py`, `providers.py` | `test_bennett_connector.py`; live sign-in confirmed | **Implemented and verified** (live login) |
| Provider response validation | Malformed response deletes data (Beta audit) | Validate before publish; preserve on error | `providers.py`, `store.finish_sync` | `test_release_safety.py` | **Implemented and verified** |
| Week-scoped reconciliation | Second week removed previous (Beta audit) | Merge/replace + preview bound to revision | `store.import_file`, `main.import_file` | `test_release_safety.py` | **Implemented and verified** |
| Sync-attempt ownership | Competing sync overwrote newer (Audit) | Durable `attempt_id` at completion | `store.begin_sync` / `finish_sync` | `test_release_safety.py` | **Implemented and verified** |
| CSV formula injection | Export allowed formulas (Beta audit) | Escape all string fields | `transfer.write_csv`, `models.needs_apostrophe_escape` | `test_export_safety.py` | **Implemented and verified** |
| Full purge | Purge left session/prefs (Beta audit) | Delete records/conn/state/sessions/prefs | `store.purge_workspace`, `main.logout` | `test_release_safety.py` | **Implemented and verified** |
| Backup/restore | Lossless backup absent (Audit P1) | Versioned backup, no credentials | `backend/backup.py`, `store.backup/restore` | `test_release_safety.py` | **Implemented and verified** |
| Large-workspace polling | 5.6 MB per response (Audit P1) | Revision-token poll | `store.revision`, `main.workspace_revision` | `test_api.py` | **Implemented and verified** |
| Protected-tab lock | Revoked session kept data (Audit) | 401/connection-fail locks | `frontend/src/app.jsx` (`poll`) | bubble smoke `protected_revocation` | **Implemented and verified** |
| Dependency audit | Audit P1 | Hash-locked lockfile + pip-audit in CI | `requirements.lock`, `checks.yml` | `pip_audit` clean | **Implemented and verified** |
| Push/delta sync | Push + syncToken (Nango C5) | Not adopted (single user) | — | — | **Deferred** |
| CalDAV | RFC 4791 (C2) | ICS only | — | — | **Deferred** |
| CRDT merge | CRDTs (Shapiro 2011, D2) | Not needed single-user | — | — | **Research-informed proposal** |
| Sweep-line layout | O(n log n) overlap (A1) | Current CSS layout | — | — | **Research-informed proposal** |
| Reward/XP loop | SDT, Lally, Sailer (B1, G1, G2) | Not built | — | — | **Research-informed proposal** |
| Forgiving streak | Lally 2010 (G1) | Not built | — | — | **Research-informed proposal** |
| MyCamu auto sign-in | Provider restriction (MyCamu review) | Disabled | `main.py` (410 routes) | — | **Blocked by external dependency** |
| Independent offline Android | Product decision (roadmap 06) | Pending | — | — | **Deferred** |
| Windows single-click installer | Beta audit P1 | Not built | — | — | **Deferred** |
| Android debug APK | NDK missing | Pending toolchain | — | — | **Blocked by external dependency** |

## Key commits (examples, not exhaustive)

| Change | Commit |
| --- | --- |
| CSV export safety | `841f3a0`; later hardening in `test_export_safety.py` |
| Audit P0 data-integrity fixes | `1524c13` |
| Microsoft public-client + Classic Outlook | `d2a2c12` |
| Lightweight revision polling | `761ea87` |
| Revocation lock on protected tabs | `a7374ed` |
| Dependency auditing in CI | `208777b` |
| MyCamu automatic sign-in disabled | (in `recover-connectors`, merged PR #5 `4fad390`) |

## Notes on what is *not* claimed

- CRDTs, an independent local-first Android backend and sweep-line
  optimization were **proposals in the research**; the matrix marks them as
  research-informed proposals, not implemented features.
- No academic-efficacy claim is attached to any feature.