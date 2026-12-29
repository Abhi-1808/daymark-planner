# Daymark — release status and issue backlog

Last updated: 2026-12-29 · branch `recover-connectors`

This is the working source of truth for what is done, what is not, and what
remains before a private beta with real student accounts. Each open item maps
to a GitHub issue to be filed from this document.

---

## Verification (current committed state)

| Check                                             | Result                |
| ------------------------------------------------- | --------------------- |
| Backend test suite (`unittest discover -s tests`) | **70 passed**         |
| Frontend tests (`npm --prefix frontend test`)     | **11 passed**         |
| Frontend production build                         | Passed                |
| Chromium browser smoke (`tests/browser_smoke.py`) | Passed                |
| `git diff --check`                                | Clean                 |
| Working tree                                      | Clean (all committed) |

---

## ✅ Done

### Repository governance and safety

- `main` branch protection active: direct pushes, force pushes, and branch
  deletion blocked; pull requests and owner review required.
- `.github/CODEOWNERS` assigns all reviews to the maintainer.
- `COPYRIGHT.md` reserves rights over original Daymark work (no OSS license).
- `CONTRIBUTING.md` documents the contribution and review process.
- `README.md` updated for the supported sources and contributor setup.

### Security and data integrity (beta audit P0 fixes)

- **CSV formula injection** — every exported string field is escaped
  (`needs_apostrophe_escape`), not just titles; import→export round-trips
  stay stable. Regression tests in `tests/test_export_safety.py`.
- **Malformed Google response** no longer deletes existing records — provider
  snapshots are validated before publish; invalid/incomplete pages preserve
  the previous data set and report an error.
- **Week imports no longer silently remove the previous week** — reconciliation
  is week/range scoped with explicit merge vs replace; preview shows additions,
  changes and removals.
- **Competing sync attempts** cannot overwrite newer data — durable attempt
  identity is required at every completion; interrupted runs are recovered on
  startup; single-process workspace lock guards the backend.
- **Purge/logout** fully clears private local state — records, connections,
  sync state, sessions, OAuth states and preferences.
- **Backup and restore** — versioned `WorkspaceBackup` preserves editable
  record IDs and relationships; provider credentials are excluded.
- **Offline cache gating** — protected workspaces clear the browser snapshot
  on sign-out and are not persisted to IndexedDB.
- **Session revocation locks protected tabs** — a poll or focus refresh that
  receives 401 locks the workspace immediately; a lost connection while
  holding a protected workspace also locks rather than serving cached private
  data.
- **Purge is documented as logical deletion** with a device-handoff procedure
  (delete the data folder and token key, clear browser site data, revoke
  provider access).
- **Reproducible dependency auditing** — `pip-audit` on the hash-locked
  requirements in CI, `npm audit` for the frontend; commands in docs/testing.md.

### Connections

- **Bennett LMS** — browser sign-in live-verified working (Moodle dropdown
  selector fix); feed link or ICS fallback also works.
- **Google Calendar and Tasks** — Desktop OAuth with refresh; account-swap
  protection compares the OpenID subject.
- **Microsoft Outlook calendar and To Do** — public-client OAuth (authorization
  code + PKCE, no client secret on localhost); confidential HTTPS server mode
  preserved.
- **Classic Outlook (Windows)** — COM reader for local calendar and Tasks,
  tested with synthetic responses.
- **MyCamu** — direct automatic sign-in remains disabled (provider restriction
  and private/undocumented endpoints); authorized ICS/CSV import and the
  school Outlook calendar path remain available.

### Tests and tooling

- 71 backend tests, 11 frontend tests, browser smoke (including protected-tab
  revocation), production build.
- Vite upgraded to 7.3.8 (fixes the critical dev-server advisory).
- CI updated to run the full backend + browser suite on Windows as well as
  Linux, plus a Python dependency audit.

---

## ❌ Not done / blocked

### MyCamu automatic timetable import (release gate)

- No supported, provider-approved way to sign in and auto-import a MyCamu
  timetable. The browser flow is blocked by the portal ("Developer tools not
  allowed"); the password/OTP flow uses undocumented endpoints that do not
  match Microsoft SSO.
- **Needed:** a Bennett/Camu-approved student timetable API, an ICS
  subscription, or confirmation that the timetable is published to the
  student's Microsoft 365 calendar.

### Single-click Windows installer

- No packaged installer, launcher, updater, or Windows CI packaging job.
- **Needed:** bundle the built frontend, runtime, dependencies, and
  publisher-owned OAuth metadata so students install and consent without
  entering API keys or client secrets.

### Real-account live verification (pending)

- Microsoft Graph public-client sign-in — needs an Entra app registration
  (localhost callback) and admin consent if the Bennett tenant requires it.
- Classic Outlook reader — needs a live run against the selected profile.
- Bennett — a live account with a current deadline (the earlier live check
  imported 0 items).
- MyCamu — blocked on the supported integration above.

### Android

- Debug APK build fails: Android SDK NDK 28.2.13676358 missing.
- No real-device smoke test yet.

### Dependency and release hygiene

- Python dependencies lack a hash-locked release environment; periodic
  dependency updates and audits still recommended.

### Documentation

- The stale architecture reports (`docs/camu-architecture-report.*`) were removed;
  `docs/camu-architecture.md` and the ADR are the current source of truth.

---

## 📋 Issue backlog (ready to file on GitHub)

Copy each block into a GitHub issue. Labels suggested in brackets.

### P0 — real-account beta blockers

**1. [data-integrity] Validate provider responses before publishing snapshots**
Google/Microsoft sync must validate the response contract (pagination, item
shapes) and preserve previous records on malformed or incomplete pages.
Status: implemented and tested; keep open until a live provider run confirms
behavior against real responses.

**2. [data-integrity] Week-scoped import reconciliation with preview**
Importing consecutive timetable weeks must not silently remove earlier weeks.
Merge vs replace must be explicit; preview must show additions, changes and
removals and bind to the workspace revision.
Status: implemented and tested; keep open until UI preview is exercised in a
live browser session.

**3. [privacy] Purge and logout must clear all private local state**
Logout/purge must delete records, connections, sync state, sessions, OAuth
states and preferences, and invalidate other authenticated tabs.
Status: implemented and tested.

**4. [sync] Durable sync-attempt ownership**
Competing sync attempts (including across process restart) must not overwrite
newer data. Requires attempt identity at every completion and single-process
workspace ownership.
Status: implemented and tested.

**5. [MyCamu] Supported automatic timetable integration (release gate)**
Direct automatic MyCamu sign-in is disabled. Establish a provider-approved
student timetable API, ICS subscription, or M365-published timetable.
Until then, authorized ICS/CSV import is the supported path.
Status: blocked — needs provider/institution engagement.

### P1 — beta quality and engineering

**6. [packaging] Single-click Windows installer**
Create a clean Windows installation package with the built frontend, runtime,
dependencies, launcher, and publisher-owned OAuth metadata; add Windows CI
packaging and clean-profile verification.
Status: not started.

**7. [testing] Real-account verification matrix**
Verify Google, Microsoft Graph, Classic Outlook, and Bennett with consenting
accounts across restart, including cancellations, changes and revocation.
Status: pending credentials/consent.

**8. [android] Fix Android debug APK build and device smoke**
Install the required Android NDK, fix the debug build, and run a real-device
smoke test (including browser handoff and protected offline behavior).
Status: blocked on NDK.

**9. [deps] Hash-locked release environment and dependency audits**
Produce a hash-locked Python release environment, upgrade pip, and run
periodic dependency audits.
Status: not started.

**10. [docs] Revise architecture reports to match final MyCamu decision**
The stale `docs/camu-architecture-report.html/.pdf` (which recommended
session-paste and direct-credential options) were removed; the current
`docs/camu-architecture.md` and ADR carry the final decision.
Status: done.

**11. [ux] Large-workspace polling and status clarity**
Add lightweight revision/status polling instead of full-workspace refresh;
make setup-needed, empty result, missing scope, connection failure and
sign-in expiry distinct in the UI.
Status: partially done (status distinctions); polling pending.

**12. [docs] Issue templates, tester guide, release notes**
Add issue templates, a tester guide with the sample-data workflow, and release
notes for the private beta.
Status: not started.
