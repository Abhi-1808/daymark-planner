# Daymark setup

## Private configuration

For server settings such as a workspace password or a self-hosted integration, copy `.env.example` to `.env` in the repository root. Restart the server after changing it. Use the same browser origin everywhere, including the scheme, host, and port. The local instructions use `http://localhost:8000`.

For self-hosted OAuth, generate a token encryption key and save it in `DAYMARK_TOKEN_KEY`.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep `.env` private. Keep the encryption key with any private database backup if you want to restore existing connections. If the key is lost, reconnect the providers with a new key.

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

1. Register a Microsoft Entra application. Select the supported account type that matches the account you plan to use.
2. Add a **Web** redirect URI of `http://localhost:8000/api/connections/microsoft/callback`, using the configured origin if it differs.
3. Add Microsoft Graph delegated `Calendars.ReadBasic` and `Tasks.Read`, and allow `offline_access`. A university tenant may require administrator consent.
4. Add a client secret and set `DAYMARK_MICROSOFT_CLIENT_ID` and `DAYMARK_MICROSOFT_CLIENT_SECRET`. Keep `DAYMARK_MICROSOFT_TENANT=common` for an app that supports the relevant multiple account types, or use the tenant ID for a single-tenant registration.
5. Restart and choose **Settings → Connected accounts → Microsoft Outlook → Connect**.

Daymark imports events from your Outlook calendars and tasks from your Microsoft To Do lists. For an existing Outlook connection, choose **Reconnect Microsoft** in Settings and approve the new tasks permission. Existing calendar access continues to sync until you reconnect.

To use email reminders, add the delegated `Mail.ReadBasic` permission, set `DAYMARK_MICROSOFT_MAIL=1`, restart, and reconnect. Use **Outlook inbox reminders** to read up to 25 recent headers and select a message to create a local task. Daymark does not fetch message bodies or send email.

[Microsoft authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) · [CalendarView permissions](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0) · [To Do permissions](https://learn.microsoft.com/en-us/graph/api/todotasklist-list-tasks?view=graph-rest-1.0) · [List messages](https://learn.microsoft.com/en-us/graph/api/mailfolder-list-messages?view=graph-rest-1.0)

## Bennett LMS and MyCamu

In Daymark, go to **Bring in your schedule → My college timetable → Open Bennett LMS**. Sign in to Bennett in the new tab and choose your course events and date range under **Export calendar**. Copy the subscription link back to Daymark or download the ICS file and select **Bennett LMS** as the upload source. Daymark encrypts the saved link and starts the first import. Server operators can also use `DAYMARK_BENNETT_ICS`. The link must use `https://lms.bennett.edu.in/calendar/export_execute.php` with its query string. [Bennett LMS calendar export](https://lms.bennett.edu.in/calendar/export.php)

[Calendar export guide](https://docs.moodle.org/en/Using_Calendar#Calendar_export)

Open MyCamu from **Bring in your schedule → My college timetable** and sign in normally. Automatic MyCamu sign-in and session refresh are disabled until a supported integration is confirmed. To import classes, download an authorized ICS or CSV timetable and upload it in Daymark. For scheduled refresh from a local file, configure `DAYMARK_CAMU_FILE`; Daymark preserves previously imported data if a file refresh fails.

For Bennett LMS browser sign-in, install the optional desktop requirements and Chromium in the Daymark virtual environment:

```bash
python -m pip install -r requirements-desktop.txt
python -m playwright install chromium
```

The standard `requirements.txt` does not include Playwright.

The previous experimental MyCamu session-refresh path used undocumented endpoints and has been disabled. Existing timetable records are retained, but they will not refresh from a saved MyCamu session. Use an authorized ICS or CSV upload, or set `DAYMARK_CAMU_FILE` for scheduled refresh from a local file. [MyCamu](https://www.mycamu.co.in/)

Automatic sync defaults to five minutes. `DAYMARK_SYNC_SECONDS=0` disables scheduled refresh and leaves **Sync now** available. Outlook, Google Calendar, and recurring ICS imports use a rolling window from 60 days back through the next 365 days. A new successful sync replaces each provider's previous snapshot. A failed sync preserves the last data and displays the error in Settings.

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

## Private phone access

Keep the backend listening on `127.0.0.1:8000`. On a host with Tailscale, use [Tailscale Serve](https://tailscale.com/kb/1242/tailscale-serve) in your private tailnet to proxy the local backend over HTTPS.

```bash
tailscale serve --bg http://127.0.0.1:8000
```

Set `DAYMARK_ORIGIN` to the exact HTTPS address reported by Tailscale, set a unique `DAYMARK_PASSWORD` of at least 12 characters, and restart the backend. Register the HTTPS callbacks for any connected providers. Open the HTTPS address on your phone with Tailscale active and use your browser's install or home-screen action. Keep the host running to sync or make changes.
