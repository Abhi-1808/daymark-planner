# Legacy-to-current behavioral test crosswalk

## Scope and evidence

The reference snapshot contains 241 backend tests and 78 frontend tests. The
current application is a different implementation and data model, so this is a
behavior crosswalk rather than a one-to-one test-count comparison. The archived
legacy tests are references; they were not rerun for this workstream. Current
coverage below refers to tests already present at the isolated baseline, plus
the focused tests added in this branch.

Status meanings:

- **Covered**: a current test asserts the same user-visible invariant.
- **Under-tested**: the behavior exists, but important assertions or UI paths
  have no equivalent current test.
- **Modified**: the behavior is retained with a deliberate implementation or
  data-model change.
- **Missing/unverified**: no current equivalent was found, or behavior needs
  user/device/provider evidence.
- **Obsolete**: the assertion is specific to a removed implementation and is
  not a current product requirement.

## Behavioral map

| Area | Valuable legacy assertions | Current equivalent and evidence | Disposition / remaining gap |
|---|---|---|---|
| Study planning | `Backend/tests/test_day_planner.py`: selection scoping, protecting classes and buffers, partial prior work, preview-only behavior, confirmation exactly once, stale/expired preview rejection, short-day/overdue explanations, local-time handling and bounded context. | `tests/planner.test.mjs`: study allocation avoids occupied intervals, honors deadlines and breaks; `tests/test_api.py::test_plan_rejects_stale_or_repeated_confirmation`; new `study plan subtracts saved work...` test. | **Modified, mostly covered.** Current study blocks are ordinary calendar records, not legacy `WorkSession` rows. The new assertion covers saved work subtraction and confirms it does not overlap the saved block. React preview selection and error presentation remain untested. |
| Study sessions / reservations | `Backend/tests/test_api_regressions.py`: valid task-only session creation, date normalization, bounded history windows and preservation of records outside queried windows. `Frontend/tests/sessions.test.mjs` and `daySchedule.test.mjs`: visible-window filtering and scheduled-day rendering. | Current `/api/plan` confirmation persists study blocks as records; `tests/test_api.py::test_record_lifecycle_persistence_and_separate_sources` and `test_plan_rejects_stale_or_repeated_confirmation`; current calendar/planner tests. | **Modified.** There is no current `WorkSession` API or matching full-history query contract. Do not copy the old SQL session semantics as if they were still supported. Verify the current record-based reservation and calendar rendering paths separately. |
| Attendance | `Backend/tests/test_study.py`: attendance and subject fields survive partial updates; invalid attendance, links and references are rejected. | `tests/planner.test.mjs::attendance excludes excused outcomes`; new `attendance summaries match courses...`; model validation requires attendance date and course in `backend/models.py`. | **Present, under-tested.** Summary math and no-history behavior are now covered. Dedicated UI edits, input validation, persistence and target projections still lack focused current tests. |
| Exam preparation | `Backend/tests/test_study.py`: topic spreading, busy intervals, no overbooking, preview/confirmation, stale conflict invalidation, horizon changes, past-exam and invalid-hours rejection. | `tests/planner.test.mjs::exam plans spread long topics across available dates`; new `exam plans stop at the preparation deadline...`; current API plan confirmation test. | **Modified, under-tested.** Current UI derives revision tasks from topics and stores resulting blocks; the legacy `StudyExam` persistence/context model is gone. Added coverage proves cutoff and remaining-minute reporting, but topic form, exam selection and stale UI state still need tests. |
| Free-time allocation | `Backend/tests/test_study.py` and `test_planning_helpers.py`: duplicate busy intervals, buffers, saved-session reservations, timezone normalization and multi-day breaks. | `tests/planner.test.mjs::free slots include travel buffer...`, `study plan respects occupied time...`, recurrence/DST test. | **Covered for core allocation; under-tested at boundaries.** No new time-zone or overlap logic was needed in this batch. |
| Conflict detection | `Backend/tests/test_conflicts.py`: containment/equal starts, walking gaps, room fallback, all-day/invalid inputs, offsets, candidate replacement and input immutability. `test_api_regressions.py`: explicit override and no partial writes. | `tests/planner.test.mjs::conflict detection handles overlaps...`; `frontend/src/planner.js::conflicts`. | **Modified, under-tested.** Current conflict detection is client-side for calendar review; no equivalent current test was found for the full legacy server-side rejection/override transaction. |
| Duplicate resolution | `Backend/tests/test_duplicates.py`: no mutation on preview, explicit confirmation, reversibility, only selected pairs, stale preview atomic rejection, reschedule re-review, keeper deletion and sync stability. | `tests/planner.test.mjs::duplicate review hides only the reviewed copy...`; `frontend/src/app.jsx::DuplicatePanel` calls current duplicate endpoints. | **Present, under-tested.** Pure matching/hide/reopen behavior is covered, but current API persistence, explicit review actions, multi-pair atomicity and source refresh behavior need direct tests. |
| Day/month calendar | Legacy `Frontend/tests/daySchedule.test.mjs` and `monthSchedule.test.mjs`: deadline sorting, overlap columns, all-day exclusive boundaries, overnight clipping, invalid/point events, month spillover, DST and input immutability. | `tests/planner.test.mjs`: date expansion, recurrence across DST, all-day day indexing and visible-range indexing. `frontend/src/calendar.jsx` renders the views. | **Present, under-tested.** Algorithmic date coverage exists; layout/interaction, task placement and cross-view visual parity have no dedicated current tests. |
| Repeating work and quick add | Legacy `Frontend/tests/quickAdd.test.mjs` and planning tests: local wall-clock parsing, defaults, duration/priority, malformed dates and ambiguous times. | `tests/planner.test.mjs::quick add recognizes relative dates...`; recurrence completion and DST tests. | **Covered for parser essentials; under-tested.** More product-level editor/confirmation behavior is not covered by the pure planner suite. |
| Attendance and device reminders | Legacy `Frontend/tests/outlook.test.mjs`: reminder lead time, exclusive event ends, selected email reminders and stale/completed suppression. | Current `frontend/src/device.js`, `settings.jsx` and `editor.jsx` contain device-reminder behavior; no equivalent focused current test was found. | **Present, unverified/under-tested.** The feature exists, but its permission, timing and duplicate-notification behavior should be characterized before changing it. |
| Provider sync and reconciliation | Legacy `Backend/tests/test_item_sync.py` and `test_sync.py`: provider-scoped IDs, local field preservation, authoritative pruning, transaction ownership, one-provider failure isolation, retry classification, snapshot revisions and scheduler behavior. | `tests/test_api.py`: provider state, file refresh, stale attempts, overlapping weekly windows, repeat import and failed sync preservation. `tests/test_bennett_connector.py::test_saved_feed_refreshes_after_restart_and_retains_data_on_failure`. | **Core reliability covered, provider semantics modified.** Current source uses validated week ranges and atomic store publishing. Do not reintroduce legacy pruning behavior. Provider cancellation/reschedule identity remains contract-dependent and deferred. |
| ICS/CSV import and export | Legacy `Backend/tests/test_csv_io.py` and API regressions: round trips, row errors, byte/row bounds, forged source rejection, overlap checks and create-only imports. | `tests/test_api.py::test_import_is_atomic_repeatable_read_only_and_export_safe`; `tests/test_export_safety.py` CSV/ICS validation and formula-injection tests. | **Covered for current supported formats.** Current import/export rules are the product contract; legacy route names and SQL source IDs are obsolete. |
| Google/Microsoft/Bennett integrations | Legacy `test_google_auth.py`, `test_lms.py`, `test_outlook.py`, `test_outlook_desktop.py`: OAuth state, refresh, scoped access, feed isolation, browser flow and provider error handling. | Current `tests/test_api.py`, `test_bennett_connector.py`, `test_desktop_connections.py` and `test_outlook_desktop.py`. | **Modified, broadly covered synthetically.** Real-account behavior remains outside this synthetic crosswalk. |
| MyCamu authentication/browser session | Legacy `test_camu.py` and `test_camu_browser.py`: direct login/OTP, isolated browser cookie capture, cancellation, origin checks, session persistence/expiry and cleanup. | `tests/test_api.py` asserts browser/direct/OTP/refresh routes are disabled and already characterizes IST wall-time parsing and null/empty groups. New `tests/test_camu_characterization.py` adds offset-only normalization, cancellation/all-day filtering, missing-end failure, malformed row/group rejection and same-day provider-ID stability. | **Intentionally disabled; authentication tests are obsolete as production acceptance tests.** No login, browser capture, endpoint activation or live account test was performed. |
| API, schema, errors and security | Legacy API/schema/header/OAuth redirect/observability suites assert validation, safe errors, request bounds and redaction. | Current API, export-safety and release-safety tests cover local auth/origin checks, input validation, encrypted provider state, import safety and stale publication. | **Broadly retained with a changed API/storage model; under-tested at feature boundaries.** Legacy SQLAlchemy models and route-level assertions do not directly apply. |
| Frontend polling, settings, PWA and QA helpers | Legacy `syncPolling`, `appearance`, `pwaBuild`, `server`, `waitForQA`, `api` suites assert their named lifecycle and error invariants. | Current browser smoke and release/build tests exist; current JS unit suite focuses on `frontend/src/planner.js`. Settings, polling and view interactions are implemented in React modules. | **Present but under-tested.** The old focused frontend assertions do not have one-to-one current equivalents. Add tests only when fixing a concrete regression or behavior boundary. |

## Work completed in this batch

- Added two planner assertions for subtracting saved study blocks and stopping
  exam revision at its preparation deadline.
- Added attendance summary coverage for case-insensitive course matching,
  excused attendance and the no-history state.
- Added five synthetic Camu parser tests for UTC normalization, current
  all-day/cancellation filtering, incomplete input rejection, group handling,
  deduplication and same-day provider-ID stability.
- No production logic or legacy repository files were changed.

## Priority gaps

1. Add direct current tests for duplicate API persistence/review atomicity and
   conflict-edit behavior before modifying either feature.
2. Add focused React tests for attendance edits, exam topic input, preview
   confirmation and device-reminder permission/timing.
3. Keep the existing provider sync model; only specify cancellation and
   rescheduling tests after an authorized provider contract defines those
   semantics.
4. Treat full visual calendar and physical Android behavior as smoke/device
   verification, not as evidence supplied by pure unit tests.
