# Daymark

Daymark is a personal student planner. It brings your timetable, assignments, exams, and study time into one workspace so you can decide what to do next.

## Why build Daymark?

A class can be in MyCamu, a deadline in Bennett LMS, and a study session in Google Calendar. The hard part is working out what still fits after all three are accounted for. Daymark puts the schedule and tasks side by side, shows the time left in your day, and lets you preview a study plan before adding it.

## How do I run it?

Install Git, Python 3.11 or newer, and Node.js 22.12 or newer with npm. Then run:

```bash
git clone https://github.com/Abhi-1808/daymark-planner.git
cd daymark-planner
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements-desktop.lock
python -m playwright install chromium
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In Windows PowerShell, use `py -3 -m venv .venv` to create the environment. Skip the `source` line and use `./.venv/Scripts/python.exe` in place of `python` in the install and launch commands.

Open [http://localhost:8000](http://localhost:8000) and select **Open calendar**. An empty workspace starts at **Bring in your schedule**, where you can connect accounts, import a timetable, or skip to Calendar. To demonstrate sign-in, set a `DAYMARK_PASSWORD` of at least 12 characters in `.env` and restart Daymark. **Settings → Sign out** returns to the cover.

The desktop requirements include the Bennett LMS sign-in browser and Windows Classic Outlook support. For a lightweight server without these integrations, use `requirements.txt` instead. You can review the planner with sample data and synthetic tests without registering any provider applications.

### Demo on a laptop and phone

1. Start with an empty workspace and select **Load sample data** in Calendar. The classes, tasks and exam are dated around the day you present. You can remove the examples in Settings.
2. Switch between **Month**, **Week** and **Day**, open a class, then use **Tasks** to add and complete a task. **Study** can preview study blocks before adding them to the calendar.
3. To show the same data on an Android phone or tablet over USB, enable USB debugging and authorize your laptop. With Android platform tools installed, run `adb reverse tcp:8000 tcp:8000` on the laptop, then open `http://localhost:8000` in Chrome on the device. Keep the backend running. [Android port forwarding](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server)
4. For wireless access or the Flutter APK, use the [private HTTPS setup](docs/setup.md#private-phone-access). A successful **Daymark checks** Android job attaches **Daymark-Android-debug** to the [Actions run](https://github.com/Abhi-1808/daymark-planner/actions/workflows/checks.yml). Extract the archive, install the ARM64 debug APK, and enter the same private HTTPS address. Calendar and Tasks then use the laptop's workspace.

## How do I plan my day?

| I want to… | Where to go |
| --- | --- |
| See what is next | **Today** shows your schedule, tasks, and remaining free time. Select a date in the week strip to open its agenda. |
| Manage classes and exams | **Calendar** has month, week, and day views. Add recurring events and filter by source or type. |
| Capture an assignment quickly | **New → Quick Add** understands phrases such as `Review SQL tomorrow at 4 pm for 45m p1`. Review the draft before saving it. |
| Find time to study | **Study** shows available slots and timetable conflicts. Set your planning hours and travel buffer in Settings, then preview blocks before adding them. |
| Prepare for an exam | **Study → Exam prep** creates a revision timetable from an exam date, topics, and time estimates. |
| Track subjects and attendance | Open the appropriate tab in **Study** to save notes, record check-ins, and estimate attendance against your target. |
| Find an existing record | Open Search or press **Ctrl+K** or **⌘K** to search events, tasks, and subjects. |

## How do I bring in my timetable?

| Source | How it connects |
| --- | --- |
| Google Calendar and Tasks | With publisher-supplied Desktop OAuth configuration, sign in once to read your calendars and task lists. Self-hosted web installations use their own server registration. |
| Microsoft Outlook | Sign in with the publisher's public desktop app registration to import Outlook calendars and Microsoft To Do tasks. Classic Outlook for Windows can import the selected account's local calendar and Tasks folder while Outlook is running. Optional inbox headers let you turn selected messages into local tasks. |
| Bennett LMS | Sign in on Bennett's calendar export page from Daymark on the local desktop to import and refresh automatically. A calendar subscription link or ICS file also works. |
| MyCamu | Connect school Outlook to automatically import calendars shared with your school account if Bennett publishes the timetable there. Direct automatic MyCamu login remains unavailable. Authorized ICS/CSV import and local timetable file refresh are available. |
| Other sources | Review and confirm authorized ICS or CSV files in Settings. Choose whether to merge records or replace the selected imported source. Export a spreadsheet-friendly CSV. |

Provider registration, campus exports, CSV examples, and private phone access are covered in the [setup guide](docs/setup.md). The release maintainer supplies any required OAuth desktop application registration. Students use their own login and consent and do not enter API keys or client secrets. A source checkout cannot connect to Google or Microsoft Graph until the appropriate app registration is configured. Account consent and live feed availability depend on the provider and your institution.

## Why keep the data local?

Daymark is a single-user workspace. FastAPI serves both the interface and the API from one origin, and SQLite stores your records in one place. The default server listens only on your device. For phone access, set up a private HTTPS route and a workspace password. Keep `.env`, the SQLite database, and timetable exports private. The server encrypts OAuth tokens using `DAYMARK_TOKEN_KEY`.

Imports are read-only. If MyCamu and Google appear to describe the same class, **Review duplicates** lets you hide the Google copy inside Daymark and restore it later. The source calendars keep their original records.

## Why use frosted panels and a Flutter client?

The cobalt and graphite palettes give the schedule some character without changing what needs your attention. Blur is limited to the navigation bars, and the scrolling calendar and task rows use lightweight surfaces. The calendar indexes entries by day and reuses date formatters so switching views does less work. Choose **System**, **Light**, or **Dark** in Settings, or use the moon or sun button.

The Android Flutter client opens the same React and Tailwind interface in a WebView, so the planner has one set of screens and one data model. It connects to your existing Daymark server over HTTPS. For setup, device builds, and browser handoffs for provider consent, see the [Android guide](mobile/README.md).

Daymark uses Calibri where available and bundles [Carlito](https://github.com/googlefonts/carlito) as the fallback. See its [font licence](docs/Carlito-LICENSE.txt).

## What works offline?

A supported browser can reopen an unprotected local workspace in read-only mode after it has been loaded online. The service worker caches the app files, and the browser stores a separate planner snapshot only for unprotected workspaces. Password-protected data is excluded from the persistent browser snapshot and reopening it requires an authenticated connection to the server. Edits and sync always need a connection to the server. Reminders use browser notifications while Daymark is open.

## How do I develop and test it?

The FastAPI backend is in `backend/`, the React and Tailwind interface is in `frontend/`, and the Flutter Android client is in `mobile/`.

```bash
python -m pip install --require-hashes -r requirements-dev.lock
python -m playwright install chromium
python -m unittest discover -s tests -p 'test_*.py' -v
npm --prefix frontend ci --include=dev
npm --prefix frontend test
npm --prefix frontend run build
python tests/browser_smoke.py
```

The browser smoke suite uses a temporary database to exercise desktop and mobile workflows, theme switching, import review, and offline reloads. Set `DAYMARK_CHROMIUM` to use an existing Chromium executable. Provider tests use fixtures, so they can check sync without campus or personal accounts. CI runs the backend and browser checks on Linux and Windows and builds the Android client on Linux. See [Contributing](CONTRIBUTING.md) for the review process.

For hot reload, start the backend with `DAYMARK_ORIGIN=http://localhost:5173`, then run `npm --prefix frontend run dev` in a second terminal and open [http://localhost:5173](http://localhost:5173). Use the production build to test install and offline behavior.

From `mobile/`, run `flutter pub get`, `flutter analyze`, and `flutter test`. Use `flutter build apk --debug --target-platform android-arm64` to build a test APK with the Android SDK installed.
