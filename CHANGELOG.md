# Changelog

All notable changes to Daymark are recorded here. Dates are ISO-8601.

## [Unreleased]

### Added

- **Bennett LMS browser sign-in** — sign in once on the calendar export page to
  import and refresh LMS events automatically (Windows/Edge or Chrome). A
  subscription link or ICS upload remains as a fallback.
- **Microsoft public-client OAuth** — authorization code + PKCE with no client
  secret on `http://localhost`; confidential HTTPS server mode is preserved.
- **Classic Outlook (Windows) connector** — reads the selected account's local
  calendar and Tasks folder through COM while Outlook is running.
- **Workspace backup and restore** — a versioned backup preserves editable
  record IDs and relationships while excluding provider credentials.
- **Import preview** — preview additions, changes and removals before an import
  is written; the preview is bound to the workspace revision.
- **Import reconciliation** — week/range-scoped reconciliation with explicit
  merge vs replace so an incomplete file cannot silently remove earlier data.
- **Purge on logout** — `POST /api/logout?purge=true` deletes records,
  connections, sync state, sessions, OAuth states and preferences.
- **Lightweight polling** — `GET /api/workspace/revision` returns a change token
  without record payloads; the UI polls it every 30 s and refetches the full
  workspace only when it changes.
- **Hash-locked Python runtime** — `requirements.lock` pins exact versions with
  SHA-256 hashes (install with `--require-hashes`).
- **Repository governance** — `CODEOWNERS`, `COPYRIGHT.md`, `CONTRIBUTING.md`,
  GitHub issue templates, testing guide (`docs/testing.md`) and this changelog.

### Security

- **CSV formula injection** — every exported string field is now escaped
  (`=`, `+`, `-`, `@`, tab, CR, LF) and round-trips on re-import.
- **Malformed provider responses no longer delete data** — snapshots are
  validated before publish; invalid pages preserve previous records.
- **Sync-attempt ownership** — competing sync attempts (including across a
  process restart) cannot overwrite newer data.
- **Offline cache gating** — protected workspaces clear the browser snapshot on
  sign-out and are not persisted to IndexedDB.
- **Dependency updates** — Vite upgraded to 7.3.8 (critical dev-server advisory);
  pip upgraded to 26.3.1.

### Changed

- Google and Microsoft sync validate pagination and item shapes before
  replacing a source snapshot.
- MyCamu automatic sign-in remains disabled; supported paths are the Bennett
  browser sign-in and authorized ICS/CSV import.
- Provider status distinguishes setup-needed, empty result, missing scope,
  connection failure and sign-in expiry.

### Fixed

- Bennett LMS export link generation handles Moodle's dropdown form
  (`<select name="events[exportevents]">`, `<select name="period[timeperiod]">`)
  instead of assuming radio inputs.
- Windows browser-smoke harness no longer fails on a transient sqlite lock
  during temporary-directory cleanup.
- Flutter DevTools local settings (`mobile/devtools_options.yaml`) is ignored.

### Known limitations

- MyCamu automatic timetable import requires a provider-approved integration.
- No single-click Windows installer yet.
- Android debug APK build requires the Android SDK NDK.
- Live account verification is pending for Microsoft Graph, Classic Outlook and
  a Bennett account with a current deadline.
