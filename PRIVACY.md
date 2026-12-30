# Privacy

Daymark is a single-user planner that you run on your computer or a server you operate. There is no Daymark-hosted public service or Daymark cloud account. This notice describes the behavior of the current source version. A server operator controls their own hosting, access, logs and retention.

## Data handled

| Data | Purpose and location |
| --- | --- |
| Classes, tasks, subjects, exams, attendance, notes and preferences | Stored in the workspace SQLite database on the Daymark host. |
| Provider authorization and subscription links | Stored encrypted using Fernet and a host-side key; used to fetch the calendars/tasks you authorize. |
| Login sessions, OAuth state and sync metadata | Stored on the host to authenticate and coordinate refresh. Session identifiers are hashed in storage. |
| Browser data | App files may be cached by the service worker. Unprotected workspaces may retain a read-only IndexedDB snapshot; protected workspaces do not persist that snapshot. Theme and onboarding preferences may be saved locally. |
| Android connection address | Stored in the companion's device preferences. The WebView loads the user's HTTPS workspace. |
| Exports and backups | Downloaded to a location you choose. CSV includes workspace data; JSON backup contains records, preferences and duplicate dismissals and excludes provider credentials. |

Workspace records in SQLite are not encrypted by Daymark. Use host and disk protection appropriate for the sensitivity of your schedule. Keep token keys separate from public files. A database copy plus its key may expose saved provider authorization.

## Connections and network access

Google Calendar and Tasks, Microsoft Outlook and To Do, Classic Outlook, and Bennett LMS use the authorized access methods described in [setup](docs/setup.md). Optional Microsoft mail headers are read on demand when configured. Direct MyCamu sign-in is disabled; authorized calendar exports remain available. Provider integrations import data without modifying original provider events. Provider services handle sign-in, consent and their own data according to their policies. Daymark requires a running host to edit or sync; remote access requires HTTPS and a workspace password.

## Your controls and retention

Records remain on your host until deleted, cleared or reconciled by a successful import/refresh. Disconnecting removes the local provider authorization. Revoke authorization with the provider separately. Clear workspace removes local records, connections, sync state, preferences and sessions through logical deletion. Freed SQLite pages, browser data, exports and backups may remain recoverable. Follow the [clearing and device handoff procedure](docs/setup.md#clearing-data-and-device-handoff) and clear separately retained copies as appropriate.

Use Settings to export or back up your workspace. Backups and exports may contain detailed academic records. Keep them private and delete copies you no longer need.

## Public collaboration

Use built-in fictional sample data for issues, screenshots, tests and documentation. Never publish passwords, login codes, tokens, account identifiers, timetable exports, private links, local databases or real student records. For suspected exposure, follow [security reporting](SECURITY.md). For questions on how Daymark handles data, consult the [architecture](docs/architecture.md) and contact [the maintainer](https://github.com/Abhi-1808).
