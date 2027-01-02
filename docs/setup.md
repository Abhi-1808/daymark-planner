# Daymark setup

## Private configuration

For server settings such as a workspace password or a self-hosted integration, copy `.env.example` to `.env` in the repository root. Restart the server after changing it. Use the same browser origin everywhere, including the scheme, host, and port. The local instructions use `http://localhost:8000`.

For self-hosted OAuth, generate a token encryption key and save it in `DAYMARK_TOKEN_KEY`.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep `.env` private. Keep the encryption key with any private database backup if you want to restore existing connections. If the key is lost, reconnect the providers with a new key. Desktop installations generate a local key for OAuth and calendar subscriptions. Students sign in through the relevant provider and grant consent. They do not need API keys or OAuth client secrets. A developer reviewing an unconfigured checkout can use the sample workspace and synthetic provider tests.

For a reproducible, hash-locked web runtime (sufficient for core manual calendar/task planning and backup/restore, without Classic Outlook or Bennett browser sign-in), install from `requirements.lock` (`python -m pip install --require-hashes -r requirements.lock`). Desktop installs that need Classic Outlook COM or local Bennett browser capture should use `requirements-desktop.lock`; developer/test installs should use `requirements-dev.lock`. These lock files pin exact versions with SHA-256 hashes. Regeneration commands are in the [testing guide](testing.md#dependency-auditing).

For an unconfigured source checkout (no `google-desktop-client.json` or `microsoft-desktop-client.json`), Daymark stores its SQLite database at `data/daymark.sqlite3` inside the repository. On Windows, `%LOCALAPPDATA%\Daymark\daymark.sqlite3` becomes the default only when desktop Google or Microsoft client metadata is present and `data/daymark.sqlite3` does not already exist (`backend/config.py`). Set `DAYMARK_DB` to isolate any pilot or test workspace explicitly.

## Google Calendar and Tasks

### Windows desktop releases

From **Settings → Connected accounts → Google → Connect Google**, choose your account in the browser and grant read-only Calendar and Tasks access. The first import starts when you return to Daymark.

Release maintainers register one **Desktop app** OAuth client in Google Cloud. Enable the Google Calendar API and Google Tasks API, configure the consent screen, and include the downloaded Desktop client JSON as `google-desktop-client.json` beside the application source in the release. For a development build, `DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE` can point to that file. Use a Desktop app client for this file and keep any Web app client secret on the server. Google may require verification for a public release requesting sensitive scopes. [Google desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app) · [Google app verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification)

The desktop OAuth callback uses the app's loopback address. Run the desktop build on `http://localhost:8000` with Uvicorn bound to `127.0.0.1`. Daymark generates a token encryption key on first launch and reuses it across restarts. On Windows the default location for a new desktop workspace is `%LOCALAPPDATA%\Daymark`. Existing `data/daymark.sqlite3` workspaces keep their location, and `DAYMARK_DB` can override either default. Keep the `.token-key` file with a private database backup to restore existing connections.

### Self-hosted web server

1. In Google Cloud, create or select a project, then enable **Google Calendar API** and **Google Tasks API**.
2. Configure the OAuth consent screen. If the app is in testing, add your Google account as a test user.
3. Create an OAuth client of type **Web application**. Register `http://localhost:8000/api/connections/google/callback` as an authorized redirect URI. For another origin, replace the localhost prefix with `DAYMARK_ORIGIN`.
4. Set `DAYMARK_GOOGLE_CLIENT_ID` and `DAYMARK_GOOGLE_CLIENT_SECRET` in `.env`.
5. Restart, open **Settings → Connected accounts → Google → Connect Google**, and approve read-only access. Use **Sync now** to retry a failed import.

The app requests the OpenID `openid` scope to distinguish Google accounts and clear cached records when the connected account changes. It also requests `calendar.calendarlist.readonly`, `calendar.events.readonly`, and `tasks.readonly`. Some testing configurations expire refresh tokens and require reconnecting.

[Google OAuth web-server setup](https://developers.google.com/identity/protocols/oauth2/web-server) · [Google API scopes](https://developers.google.com/identity/protocols/oauth2/scopes)

## Microsoft Outlook

### Local Windows app

The local app uses the system browser, authorization code with PKCE, and a Microsoft Entra **public client**. The release maintainer registers the application once:

1. Select the account types the app supports.
2. Under **Authentication → Add a platform**, choose **Mobile and desktop applications** and register `http://localhost:8000/api/connections/microsoft/callback`. Enable **Allow public client flows**.
3. Add Microsoft Graph delegated `Calendars.ReadBasic` and `Tasks.Read` permissions. A university tenant may require administrator consent.
4. Copy `microsoft-desktop-client.example.json` to `microsoft-desktop-client.json` and fill in the registered Application (client) ID and tenant. Include this public configuration beside the installed app. Alternatively, configure `DAYMARK_MICROSOFT_CLIENT_ID` and `DAYMARK_MICROSOFT_TENANT` during packaging. Leave `DAYMARK_MICROSOFT_CLIENT_SECRET` empty. Students do not provide OAuth credentials.
5. Run the app at `http://localhost:8000`, then choose **Settings → Connected accounts → Microsoft Outlook → Connect**.

The local app creates and reuses an encryption key for stored refresh tokens. New Windows desktop workspaces use `%LOCALAPPDATA%\Daymark`; existing database locations are preserved. Microsoft Entra ignores the port when matching localhost redirect URIs, but the path must match. Do not register multiple localhost redirect URIs that differ only by port. See [desktop app registration](https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-app-configuration) and [localhost redirect URI rules](https://learn.microsoft.com/en-us/entra/identity-platform/reply-url).

An existing Daymark registration from the original planner may already use `http://localhost:8000/api/outlook/callback`. To reuse that registration, set `"callback_path": "/api/outlook/callback"` in the local Microsoft desktop metadata. Sign in again to authorize the current planner and its requested permissions.

If Bennett publishes its timetable to students' Outlook calendars, Daymark can import it along with other Outlook events. For calendars shared with the signed-in user, register delegated `Calendars.Read.Shared` and set `shared_calendars` to true in the release metadata (or `DAYMARK_MICROSOFT_SHARED_CALENDARS=1`). Reconnect Microsoft to grant that access. This requires the calendar to have been shared with the student by its owner. Bennett timetable publication has not been verified. [Reading shared calendars](https://learn.microsoft.com/en-us/graph/outlook-get-shared-events-calendars)

### Self-hosted HTTPS web server

1. Register a Microsoft Entra **Web** application and add `https://your-host/api/connections/microsoft/callback` as its redirect URI. Use the exact configured `DAYMARK_ORIGIN`.
2. Add Microsoft Graph delegated `Calendars.ReadBasic` and `Tasks.Read`, and allow `offline_access`. A university tenant may require administrator consent.
3. Set `DAYMARK_MICROSOFT_CLIENT_ID` and `DAYMARK_MICROSOFT_CLIENT_SECRET` in the server's private `.env`. Keep `DAYMARK_MICROSOFT_TENANT=common` for supported multi-account registration or set the tenant ID for a single-tenant app.
4. Restart and choose **Settings → Connected accounts → Microsoft Outlook → Connect**.

Daymark imports events from your Outlook calendars and tasks from your Microsoft To Do lists. For an existing Outlook connection, choose **Reconnect Microsoft** in Settings and approve the new tasks permission. Existing calendar access continues to sync until you reconnect.

The granted permissions determine which sources refresh. If Calendar or To Do access is missing, Daymark shows a reconnect message and refreshes the permitted source. Previously imported items from a no-longer-permitted source are removed on a successful refresh.

To use email reminders, add the delegated `Mail.ReadBasic` permission, set `DAYMARK_MICROSOFT_MAIL=1`, restart, and reconnect. Use **Outlook inbox reminders** to read up to 25 recent headers and select a message to create a local task. Daymark does not fetch message bodies or send email.

### Classic Outlook on Windows

If the university requires administrator approval for Graph, Daymark also supports the documented Classic Outlook desktop object model. Install the desktop dependencies from the hash-locked `requirements-desktop.lock`, open **Classic Outlook for Windows**, and sign in to your Bennett account using Outlook itself. In Daymark's connected accounts choose **Connect Classic Outlook**. If multiple Bennett accounts are open, select the email address to import. Keep Outlook open for automatic refresh. Any Outlook access prompt must be handled in Outlook.

This imports the selected profile's default calendar and local Outlook Tasks folder when available. It does not guarantee access to every Microsoft To Do cloud list or to shared calendar folders. Email headers are optional and read on demand. New Outlook for Windows does not support the Outlook Object Model. [Microsoft's Outlook feature comparison](https://support.microsoft.com/en-us/outlook/getstarted/feature-comparison-between-new-outlook-and-classic-outlook)

[Microsoft authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) · [CalendarView permissions](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0) · [To Do permissions](https://learn.microsoft.com/en-us/graph/api/todotasklist-list-tasks?view=graph-rest-1.0) · [List messages](https://learn.microsoft.com/en-us/graph/api/mailfolder-list-messages?view=graph-rest-1.0)

## Bennett LMS and MyCamu

### Bennett LMS automatic subscription

For local desktop sign-in, install the optional desktop requirements and Chromium in the Daymark virtual environment:

```bash
python -m pip install --require-hashes -r requirements-desktop.lock
python -m playwright install chromium
```

In **Bring in your schedule → My college timetable**, choose **Sign in to Bennett LMS**. Complete the usual Bennett sign-in and any account prompts in the browser window. Daymark uses Bennett's calendar export form to generate an all-events subscription covering recent and upcoming events. Once the calendar is verified, Daymark encrypts the link, imports its records, and continues refreshing it while Daymark runs. No calendar link needs to be copied during this workflow.

Alternatively, choose **Open Bennett LMS** and generate your own subscription link through **Export calendar**. Paste the link into Daymark, or download an authorized ICS export and choose **Bennett LMS** as the upload source. Server operators can also use `DAYMARK_BENNETT_ICS`. The subscription link must use `https://lms.bennett.edu.in/calendar/export_execute.php` with its query string. Treat this link as private account access. [Bennett LMS calendar export](https://lms.bennett.edu.in/calendar/export.php)

If the subscription is rejected, sign in again to create a new one. A failed reconnect preserves the previous connection and records. A successful scheduled refresh reconciles the imported calendar, including cancelled or removed events.

[Calendar export guide](https://docs.moodle.org/en/Using_Calendar#Calendar_export)

### MyCamu timetable

In **Bring in your schedule → My college timetable**, select **Connect school Outlook** to sign in to your Bennett Microsoft account and refresh its calendars automatically. If Bennett has published the complete class timetable to your account, those events will appear in Daymark. Shared calendar access may require the publisher configuration above and consent. To visit the portal directly, choose **Open MyCamu**. Direct automatic MyCamu sign-in and session refresh are disabled until a supported integration is confirmed. Authorized ICS or CSV timetable uploads remain available. For scheduled refresh from a local file, configure `DAYMARK_CAMU_FILE`; Daymark preserves previously imported data if a file refresh fails.

Bennett's timetable availability through Outlook remains unverified. Compare the imported dates, class times, cancellations, and locations with the portal before relying on an Outlook calendar as a complete replacement. The earlier experimental MyCamu connection is disabled. Existing timetable records are retained. See the [MyCamu integration decision](adr/0001-mycamu-timetable-sync.md).

### Scheduled refresh

Automatic sync defaults to five minutes. `DAYMARK_SYNC_SECONDS=0` disables scheduled refresh and leaves **Sync now** available. Outlook, Google Calendar, and recurring ICS imports use a rolling window from 60 days back through the next 365 days. A new successful sync replaces each provider's previous snapshot. A failed sync preserves the last data and displays the error in Settings. When an account or subscription requires a new sign-in, Daymark pauses scheduled attempts until you reconnect.

## File import review

Choose the campus or general calendar source and the authorized ICS or CSV file in **Bring in your schedule** or **Settings → Import campus data**. Select the import mode:

- **Merge with existing data** adds new records and updates matching identities. Other imported records remain.
- **Replace imported source** removes previously imported records from the selected source that are absent from the new file. Use this only for a complete replacement file.

Review the counts before selecting **Confirm import**. The review does not write data. If the workspace changes while the preview is open, review the file again before importing. Local records and other sources are unaffected.

## CSV format

Use UTF-8. The only shared required columns are `kind` and `title`. Events need start and end, and attendance entries need a date and subject code. Date-only event ends are exclusive, so a one-day holiday on the 27th ends on the 28th. A timed value with no explicit offset uses your planning time zone. A stable `external_id` lets a new import update the matching row from the same source.

```csv
kind,title,course,start,end,due,category,attendance,external_id
course,Database Systems,CSE245,,,,personal,,subject-cse245
event,Database Systems lecture,CSE245,2026-11-27T09:00,2026-11-27T10:00,,class,,lect-1127
task,Submit SQL assignment,CSE245,,,2026-11-30,assignment,,sql-assignment
attendance,Database Systems lecture,CSE245,,,2026-11-27,personal,present,att-1127
```

Other supported columns include `minutes`, `priority`, `notes`, `location`, `repeat` (`none`, `daily`, or `weekly`), `repeat_until`, `color`, `target`, `done`, and `busy`. Use numbers for estimates and attendance targets. CSV and ICS uploads are limited to 2 MB. Imported records are read-only and you can make local editable copies from their details.

For a full backup, stop Daymark and securely copy the database and relevant private configuration. CSV is for interchange and does not preserve OAuth sessions, source settings, or the editable status of the originals.

## Clearing data and device handoff

**Clear workspace** (Settings) and `POST /api/logout?purge=true` are **logical
deletion**: Daymark deletes the rows from its SQLite database and removes
provider connections, sync state, sessions, OAuth states and preferences, and
it signs out other sessions. It does not overwrite the freed SQLite pages, so
deleted records may remain recoverable on disk until the file is reused.

Before handing a device to someone else, or on a shared computer:

1. Sign out and use **Clear workspace** to remove workspace data and
   connections. This also revokes provider refresh tokens only if you also
   disconnect the account at the provider; disconnecting in Daymark deletes the
   local copy.
2. Stop Daymark, then delete the Daymark data folder (default
   `%LOCALAPPDATA%\Daymark` on Windows desktop, otherwise `data/` in the
   checkout) including `daymark.sqlite3`, any `*.sqlite3-wal`/`-shm` files and
   the `.token-key` file.
3. Delete browser site data for the Daymark origin, which clears any service
   worker cache, IndexedDB snapshot and the protected-workspace flag.
4. Revoke the app's access at each provider (Google account permissions,
   Microsoft account app permissions) if you no longer want Daymark to hold
   that authorization.

These steps together remove the local copies; for guaranteed physical erasure
on a sensitive device, use full-disk encryption and a secure wipe of the
drive.

## Offline access and privacy

Unprotected local workspaces can keep a read-only planner snapshot in the browser for offline viewing. Password-protected workspaces do not persist their planner snapshot for offline reopening. Opening the protected planner again requires an authenticated connection to the server. The service worker can still cache app files. Signing out clears any retained planner snapshot. Keep the local database, token key, personal timetable exports, and private subscription links outside commits and issue attachments.

## Private phone access

Keep the backend listening on `127.0.0.1:8000`. On a host with Tailscale, use [Tailscale Serve](https://tailscale.com/kb/1242/tailscale-serve) in your private tailnet to proxy the local backend over HTTPS.

```bash
tailscale serve --bg http://127.0.0.1:8000
```

Set `DAYMARK_ORIGIN` to the exact HTTPS address reported by Tailscale, set a unique `DAYMARK_PASSWORD` of at least 12 characters, and restart the backend. Register the HTTPS callbacks for any connected providers. Open the HTTPS address on your phone with Tailscale active and use your browser's install or home-screen action, or use the [Android companion client](../mobile/README.md). Keep the host running to sync or make changes.

> **Connector limitations when `DAYMARK_ORIGIN` uses HTTPS (`cfg.secure = True`):** localhost-only desktop integrations are disabled on non-loopback HTTPS origins (`backend/config.py`, `backend/main.py`):
> - Local desktop public-client OAuth (Google/Microsoft local keys) requires `http://localhost:...`.
> - Classic Outlook COM reading and local Bennett LMS Playwright sign-in capture are available only on loopback HTTP origins.
> - Password-protected workspaces (`DAYMARK_PASSWORD` set) disable IndexedDB offline planner snapshots, so reopening requires reaching the server.
