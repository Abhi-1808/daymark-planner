# Daymark architecture

Daymark is a **self-hosted, single-user** student planner: one FastAPI server and
one SQLite database on the user's own machine. FastAPI serves both the API and
the built React interface from one origin. Provider integrations are read-only
imports. (It is *not* a multi-device "local-first" system in the Kleppmann
sense — there is no cross-device sync, merge or offline mutation queue; the
browser offline snapshot is read-only.)

## Components

| Area    | Implementation                                                                                                                   |
| ------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Backend | FastAPI (`backend/main.py`), SQLite (`backend/store.py`), Pydantic models (`backend/models.py`)                                  |
| Web     | React + Vite + Tailwind (`frontend/src/`): Today, Calendar, Tasks, Study, exam planning, search, attendance, offline view        |
| Windows | localhost browser app; optional Playwright for Bennett sign-in and Classic Outlook COM (`backend/connectors/outlook_desktop.py`) |
| Android | Flutter WebView companion (`mobile/`) connecting to an HTTPS backend                                                             |
| CI      | Linux + Windows backend/browser tests, Android debug build, dependency audit (`.github/workflows/checks.yml`)                    |

## Data model

SQLite tables (see `backend/store.py`): `records` (the workspace items, keyed
by `source` + `external_id` for imported rows), `preferences`, `dismissed`
(duplicate review), `connections` (encrypted provider tokens/feeds), `sessions`
(hashed login sessions), `oauth_states` (PKCE/state), and `sync_state` (per
provider run status, counts, attempt ownership).

Every workspace change produces a `revision` hash (preferences, record ids +
modification stamps, dismissals) used for optimistic concurrency and for the
lightweight poll.

## Connections

Provider credentials and tokens are encrypted with Fernet. The encryption key is
`DAYMARK_TOKEN_KEY` (server) or a generated local `*.token-key` file (desktop).

| Provider                  | Mode                                                                                                                                  |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Google Calendar + Tasks   | Desktop OAuth, authorization code + PKCE, refresh tokens; account-swap protection compares the OpenID subject                         |
| Microsoft Outlook + To Do | Public-client OAuth (PKCE, no client secret on localhost) or confidential HTTPS server mode; optional mail headers                    |
| Classic Outlook (Windows) | COM reader of the selected account's local calendar and Tasks                                                                         |
| Bennett LMS               | Browser sign-in on the Moodle export page (Playwright), then encrypted feed refresh                                                   |
| MyCamu                    | File import (ICS/CSV) and school Outlook calendar; **automatic sign-in disabled** — see [ADR 0001](adr/0001-mycamu-timetable-sync.md) |

The MyCamu-specific integration map is in [camu-architecture.md](camu-architecture.md).

## Sync

- `backend/providers.py` drives provider fetches and publishes results.
- `backend/store.py` publishes a provider's records and status atomically and
  requires the sync-attempt identity at completion, so competing or stale runs
  cannot overwrite newer data. `recover_interrupted_syncs()` marks a run left
  `running` by a previous process.
- `GET /api/workspace/revision` returns a cheap change token; the UI polls it
  every 30 seconds and only fetches the full workspace when it changed.
- Import reconciliation is week/range scoped with explicit merge vs replace;
  preview is bound to the workspace revision.

## Security model

- Self-hosted by default: the server binds `127.0.0.1` and is loopback-only for
  browser/school sign-in. Remote access requires HTTPS and `DAYMARK_PASSWORD`.
- CSRF: origin check on mutating requests, `SameSite=Lax` session cookie.
- Headers: `Content-Security-Policy`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`.
- Login rate-limited (8 attempts/min, constant-time compare).
- CSV export escapes formula prefixes in every string field.
- Protected workspaces are never persisted to browser IndexedDB, and a revoked
  session or lost connection locks them.
- Purge is logical deletion; the device-handoff procedure is in [setup.md](setup.md#clearing-data-and-device-handoff).

## API surface

All routes are defined in `backend/main.py` and require a session unless noted:

- **Auth:** `POST /api/login`, `POST /api/logout` (`?purge=true` clears the workspace).
- **Workspace:** `GET /api/workspace`, `GET /api/workspace/revision`, `POST /api/records`, `PUT`/`DELETE /api/records/{id}`, `PUT /api/preferences`, `POST /api/plan`, `PUT`/`DELETE /api/duplicates/{id}`.
- **Import/export:** `POST /api/import/{source}` (with `?preview=true`, `?mode=merge|replace`, `?format=csv|ics`), `POST /api/import/camu-weeks`, `DELETE /api/import/{source}`, `GET /api/export.csv`, `POST /api/demo`.
- **Backup:** `GET /api/backup.json`, `POST /api/backup`.
- **Connections:** `POST /api/connections/{provider}/start`, `/sync`, `/browser`; `GET /api/connections/{provider}/callback`; `DELETE /api/connections/{provider}`; `GET /api/outlook/callback`, `POST /api/connections/microsoft/desktop`; `GET /api/outlook/mail`.
- **Sync status:** `GET /api/sync/status`.
- **Disabled (410):** `POST /api/connections/camu/login`, `/camu/otp/request`, `/camu/otp/verify`, `/camu/browser` — pending a supported MyCamu integration.

## Further reading

- [Research and audit history](research/README.md)
- [Release status and issue backlog](release-status.md)
- [Setup guide](setup.md)
- [Testing guide](testing.md)
