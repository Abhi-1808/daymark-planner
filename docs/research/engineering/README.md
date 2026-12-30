# Engineering research: legacy → current Daymark

Consolidates the engineering investigations from the December 2026 audits.
Each finding names the commit or audit it came from; previously reported test
results and newly executed runs are kept separate.

## 1. Original vs current architecture

| Aspect    | Daymark 1.0 / Milestone 2                         | Current (`recover-connectors` → `main`)                   |
| --------- | ------------------------------------------------- | --------------------------------------------------------- |
| Storage   | SQLite + SQLAlchemy (legacy)                      | SQLite, plain `sqlite3` (`backend/store.py`)              |
| API       | FastAPI                                           | FastAPI (`backend/main.py`)                               |
| Sync      | `Backend/sync.py`, `item_sync.py`, `scheduler.py` | `backend/providers.py` + `store` sync-state machine       |
| Providers | Per-provider modules                              | `providers.py` + `connectors/` (Bennett, MyCamu, Outlook) |
| Tests     | ~10 backend tests (Milestone 2)                   | 71 backend tests (current)                                |
| Security  | Plaintext `camu-session.json`                     | Fernet-encrypted tokens, PKCE, loopback-gated sign-in     |

The schemas differ; direct database replacement is not safe (see the roadmap's
deferred migration phase).

## 2. Legacy functional recovery

The missing connector modules (MyCamu, Bennett LMS) survived in an older
project copy (`project_phython`) with zero `Backend.*` runtime imports and were
recovered and adapted to Daymark's SQLite/Pydantic flow — not the old
SQLAlchemy stack. See [recovery audit](../2026-12-25-recovery-audit.md).

## 3. Regression-test crosswalk

| Legacy test area                   | Current test file                   |
| ---------------------------------- | ----------------------------------- |
| API / workflow                     | `tests/test_api.py`                 |
| Bennett connector                  | `tests/test_bennett_connector.py`   |
| Desktop connections                | `tests/test_desktop_connections.py` |
| Classic Outlook                    | `tests/test_outlook_desktop.py`     |
| Release safety (integrity/privacy) | `tests/test_release_safety.py`      |
| CSV export safety                  | `tests/test_export_safety.py`       |
| Browser workflows                  | `tests/browser_smoke.py`            |
| Planner logic                      | `tests/planner.test.mjs`            |

Test counts are **per snapshot**: Milestone 2 evidence reported 6 API cases
(T1–T6) and 12 decision cases; the current suite reports 71 backend tests at
the commit named in [release-status](../../release-status.md). They are not
summed.

## 4. Camu authentication and parser characterization

- **Authentication** (layers 1–2) is **disabled** pending a supported
  integration. The legacy browser flow was blocked by the portal
  ("Developer tools not allowed"); the password/OTP flow used undocumented
  endpoints and did not match Microsoft SSO. See
  [MyCamu review](../2026-12-26-mycamu-review.md).
- **Parsing** (layer 4) is characterized and reusable: timetable wall times,
  IST conversion, stable lesson identity, cancellation handling —
  `backend/connectors/camo.py`, `tests/test_api.py`. This is the layer to
  reuse regardless of how authentication is solved.

## 5. Timetable cancellation and rescheduling semantics

- Provider responses are treated as authoritative only after validation;
  malformed/incomplete pages preserve the previous record set
  ([beta audit](../2026-12-29-beta-audit.md)).
- Import reconciliation is week/range scoped; an incomplete file cannot
  silently remove earlier weeks.

## 6. Synchronization consistency and incomplete snapshots

- Durable sync-attempt ownership (`attempt_id`) prevents competing runs
  overwriting newer data (`store.begin_sync` / `finish_sync`).
- `recover_interrupted_syncs()` marks a `running` attempt left by a previous
  process.
- Startup and disconnect races fixed (sync review, 2026-12-25).

## 7. Credential isolation and Windows ACL

- Provider tokens are Fernet-encrypted (`DAYMARK_TOKEN_KEY` or a generated
  local `*.token-key`).
- On Windows the token-key file's protection comes from the user-profile ACL,
  not POSIX `chmod` — documented as a known limitation.
- Loopback-only gating for browser/school sign-in; remote access requires HTTPS
  - password.

## 8. Dependency auditing

- Hash-locked `requirements.lock` (pip-tools, SHA-256); `pip-audit` in CI;
  `npm audit` for the frontend; Vite upgraded to 7.3.8 (critical dev-server
  advisory); pip upgraded to 26.3.1.

## 9. Android CI verification and outstanding device testing

- The Android job in `.github/workflows/checks.yml` installs the pinned NDK
  (28.2.13676358) and runs `flutter build apk --debug`.
- **Confirmed in CI:** the "Daymark checks" run on commit `13e31cd` passed,
  including the android job, and its log shows
  `✓ Built build/app/outputs/flutter-apk/app-debug.apk`.
- So the NDK/APK CI blocker is resolved. **Physical-device testing is still
  outstanding** — CI cannot establish real-device reliability.

## 10. Historical evidence (Milestone 2 submission)

The Milestone 2 evidence package (`evidence-results.json`, T1–T6) records six
API decision tests (plan validation, overlap, invalid time, expired preview,
stale revision), all passing against Daymark 1.0. It is preserved as the
historical baseline; it is **not** evidence for the current code.

## Related

- [Research hub](../README.md)
- [Research-to-features matrix](../RESEARCH-TO-FEATURES.md)
- [Evaluation framework](../experiments/evaluation-framework.md)
