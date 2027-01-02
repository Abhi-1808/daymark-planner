# Daymark Core-Planner Pilot — Participant Guide

> **Draft proposal — NOT approved for pilot launch.** Documentation merge does not authorize inviting participants or announcing availability. Before distributing this guide, the maintainer must resolve `<MAINTAINER_SUPPORT_CONTACT>`, approve cohort size and observation period, and record a go/no-go decision. Never distribute this guide with `<MAINTAINER_SUPPORT_CONTACT>` still unresolved.

- **Tested baseline commit:** `3588c48e3e5a2581e95b465ca202834b31da7a97` (`main`, post-merge CI [`53231719850`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53231719850): **success**)
- **Verified environment (actually tested):** Windows 11 Home Single Language (`10.0.26300`, `26H2`), Git `2.56.1.windows.2`, Python `3.12.10` (`py -3.12`), Node.js `v22.24.0`, npm `10.9.9`, `Google Chrome 159.0.8154.113` (automated Playwright control over installed Chrome with isolated headless profiles — **not** a human interactive session), and headless Chromium `161.0.8219.4` (automated verification driver).
- **Not yet pilot-qualified:** Windows 10, other Python `3.11+` / Node `22.12+` releases, other desktop browsers (Edge, Brave), and a human interactive browser session.
- **Support contact:** `<MAINTAINER_SUPPORT_CONTACT>` *(must be replaced before any participant distribution)*

---

## 1. What Is Supported vs Excluded in This Pilot

### Supported (in scope for this cohort)
- **Manual calendar planning:** Create, edit, and delete local events (timed and all-day), month/week/day views, and search (**Search anything**).
- **Manual task planning:** Create, edit, complete/reopen, and delete local tasks with due dates and priority filters.
- **Backup & restore:** Export a private JSON backup (**Settings → Download backup**) and restore it into an eligible empty workspace (**Settings → Daymark backup file → Restore workspace**).
- **Local sample exploration:** Optional **Load sample data** (fictional records; removable via **Settings → Remove data**).

### Excluded (not supported in this cohort)
Even though buttons or sections for some features appear in the Daymark UI, they are **excluded** from this core-planner pilot until their separate qualification gates pass:

| Feature visible in app | Status in this pilot |
| --- | --- |
| **Google Calendar and Tasks** | **Excluded** — pending full live qualification (`#20`–`#21`). |
| **Classic Outlook / Microsoft Outlook & To Do** | **Excluded** — pending live connected-workspace Outlook sequence (`#19`, `#25`) and Graph tenant consent/qualification (`#16`–`#18`). |
| **Bennett LMS** | **Excluded** — pending live non-empty deadline feed qualification (`#22`). |
| **ICS / CSV file imports** | **Excluded** — pending authorized real institutional exports (`#23`). Excel round-trip editing has known compatibility failures (date coercion and `QueryTables` multiline splitting). |
| **MyCamu automatic sync** | **Disabled** (`410`/`503`) pending institutional approval (`#3`). |
| **Windows one-click installer** | **Not available** (`#4`); this pilot runs from source only. |
| **Android companion app** | **Not distributed** (emulator shell only; physical-device, connected-HTTPS, and live TalkBack qualification plus release signing `#39` remain open). |

---

## 2. Clean Source Install, Launch, Shutdown & Restart

All commands run in **Windows PowerShell**. You do **not** need `requirements-desktop.lock`, Playwright, developer API keys, or OAuth secrets for this core-planner pilot.

### Prerequisites check (run before creating `.venv`)

```powershell
git --version
py -3.12 --version
node --version
npm --version
```

Confirm Git is available, Python reports `3.12.x` (the tested pilot version is `3.12.10`), and Node reports `v22.x` (the tested pilot version is `v22.24.0` with npm `10.9.9`).

### Install (first time only)

Choose a dedicated pilot folder, clone the exact baseline commit, install the hash-locked web runtime (`requirements.lock`), and build the frontend:

```powershell
# 1. Clone the exact pilot commit into a dedicated folder
git clone https://github.com/Abhi-1808/daymark-planner.git
cd daymark-planner
git checkout 3588c48e3e5a2581e95b465ca202834b31da7a97

# 2. Record absolute paths for this repository and pilot database
$pilotRepo = (Get-Location).Path
$pilotDbDir = Join-Path $pilotRepo "pilot-data"
$pilotDb = Join-Path $pilotDbDir "daymark.sqlite3"
New-Item -ItemType Directory -Force -Path $pilotDbDir | Out-Null

# 3. Create venv with Python 3.12, install web runtime, and build frontend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
```

*(Reference note: on an already provisioned Windows 11 development laptop with warm local caches, step 3 took `55.1s`. Installation time on a new student laptop or clean Windows profile with cold downloads has **not** been measured.)*

### Launch

```powershell
Set-Location $pilotRepo
$env:DAYMARK_DB = $pilotDb
$env:DAYMARK_ORIGIN = "http://localhost:8000"
$env:DAYMARK_SYNC_SECONDS = "0"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open `http://localhost:8000` in your browser and select **Open calendar**.

### Shutdown

Press `Ctrl+C` in the PowerShell terminal running Uvicorn.

### Restart (same workspace)

Open PowerShell, change back to the **same repository directory**, use the **same `.venv`**, and pass the **exact same absolute `DAYMARK_DB` path** (replacing `<ABSOLUTE_PILOT_REPO_PATH>` with the value `$pilotRepo` printed during setup):

```powershell
cd <ABSOLUTE_PILOT_REPO_PATH>
$env:DAYMARK_DB = "<ABSOLUTE_PILOT_REPO_PATH>\pilot-data\daymark.sqlite3"
$env:DAYMARK_ORIGIN = "http://localhost:8000"
$env:DAYMARK_SYNC_SECONDS = "0"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Reload `http://localhost:8000` in your browser.

- **Default database note:** If you omit `DAYMARK_DB`, an unconfigured source checkout writes to `data\daymark.sqlite3` inside the repository (not `%LOCALAPPDATA%\Daymark`). Always set `DAYMARK_DB` to an absolute path explicitly.

---

## 3. Backup, Restore, Withdrawal & Clearing Data

- **Download a backup:** **Settings → Workspace data → Download backup** saves a JSON file containing `version`, `records`, `preferences`, and `dismissed`. It **excludes** account credentials, OAuth tokens, and connections. Keep backup files private.
- **Restore a backup (optional second-workspace exercise):** **Restore workspace** is enabled **only** in an empty workspace with no connected accounts and no running imports (`can_restore: true`).
  1. Either stop the first server (`Ctrl+C`) **or** run the second workspace on a **distinct port** (`8001`) with a matching `DAYMARK_ORIGIN` (`http://localhost:8001`) and a separate absolute `DAYMARK_DB`:
     ```powershell
     cd <ABSOLUTE_PILOT_REPO_PATH>
     $restoreDir = "<ABSOLUTE_PILOT_REPO_PATH>\pilot-restore-test"
     New-Item -ItemType Directory -Force -Path $restoreDir | Out-Null
     $env:DAYMARK_DB = "$restoreDir\daymark.sqlite3"
     $env:DAYMARK_ORIGIN = "http://localhost:8001"
     $env:DAYMARK_SYNC_SECONDS = "0"
     .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --no-access-log
     ```
  2. Open `http://localhost:8001`, select **Open calendar**, go to **Settings → Workspace data**, select your JSON file under **Daymark backup file**, and select **Restore workspace**. Confirm the restored count and records.
  3. **Return to your original workspace:** Press `Ctrl+C` in the port `8001` terminal, then launch using the **Restart (same workspace)** commands above (`DAYMARK_DB="<ABSOLUTE_PILOT_REPO_PATH>\pilot-data\daymark.sqlite3"`, `DAYMARK_ORIGIN="http://localhost:8000"`, port `8000`) and reopen `http://localhost:8000`.
- **Withdraw from the pilot / clear your data:**
  1. In **Settings → Workspace data → Clear workspace**, type `CLEAR` and select **Permanently clear workspace**.
  2. Stop the server (`Ctrl+C`) and wait for the process to exit and the PowerShell prompt to return (in the tested Windows environment, `daymark.sqlite3.lock` remained briefly held for roughly `100 ms` during exit; do not treat that duration as a guaranteed timeout), then delete **only** the dedicated pilot database folder you created during setup (`<ABSOLUTE_PILOT_REPO_PATH>\pilot-data`, and `<ABSOLUTE_PILOT_REPO_PATH>\pilot-restore-test` if created — containing `daymark.sqlite3`, any `*-wal`/`*-shm` files, and any `.token-key` if created).
  3. **Keep any downloaded backup JSON files** unless you explicitly choose to delete them yourself.
  4. Clear browser site data for `http://localhost:8000` (and `http://localhost:8001` if used).
- **Important limitation (no secure erasure):** Clearing the workspace performs logical deletion. Deleting local files and clearing browser data do not certify secure erasure. Device encryption can reduce exposure but does not replace an appropriate device-retirement or sanitization procedure.

---

## 4. Known Limitations & Recovery Steps

- **No Undo / Trash for deleted items:** Deleting a manual event or task uses a two-step inline confirmation (**Delete** → **Delete this item?** → **Delete item**), then removes the record permanently. There is no Undo button or Trash view. Use **Download backup** before bulk edits.
- **Accessibility limitations:** Dialog names, search input label, modal focus containment/restoration, and mobile Settings reflow have automated regression coverage, **not** a claim of complete accessibility compliance or full screen-reader qualification.
- **Recurrence limitations:** Basic DST-safe weekly/daily recurrence has automated unit coverage, **not** a claim of universal recurrence correctness (e.g., complex RFC 5545 `EXDATE`/`RDATE`/institutional exceptions).
- **Spreadsheet export caveat:** **Export CSV** writes a UTF-8 BOM for better Unicode opening, but Excel `16.0.20729.20116` still coerces ISO dates and splits quoted multiline notes under `QueryTables`. Do not edit and re-import dated or multiline CSVs without verifying values.
- **Recovery if the server is stopped:** Because Daymark's service worker caches the app shell, reloading `http://localhost:8000` after `Ctrl+C` may still render a cached page rather than a browser error. Edits require the Uvicorn server to be running — restart using the commands in Section 2 and reload.
- **Recovery if port `8000` is already in use (`[Errno 10048]`, exit code `3`):** In the rehearsal, the occupied-port launch failed and the existing database's size and SHA-256 remained unchanged. Either stop the other terminal running on port `8000`, or launch the **same** absolute `DAYMARK_DB` on a free port (for example, `DAYMARK_ORIGIN="http://localhost:8002"` and `--port 8002`).
- **Recovery if the browser shows stale data or fails to connect:** Confirm the Uvicorn terminal is still running on `127.0.0.1:8000` with the same absolute `DAYMARK_DB`, press `Ctrl+Shift+R` to reload, or restart the server (`Ctrl+C`, then the Restart commands in Section 2). Never expose the loopback server directly to the public internet.

---

## 5. First-Session Scenario Checklist (~10 minutes)

Complete these checks during your first session using **non-sensitive test records** (or your own manual schedule):

- [ ] Run the prerequisite checks (`git --version`, `py -3.12 --version`, `node --version`, `npm --version`), launch Daymark, and select **Open calendar**.
- [ ] Create a manual timed event via **Create → New event**; confirm it appears on Calendar.
- [ ] Find it with **Search anything**, open **Event details → Edit event**, rename it, and save.
- [ ] Create a manual task via **Create → New task**; edit its title (**Edit task**) and click **Complete `<title>`**; confirm it moves to **Completed**.
- [ ] Create one throwaway task and confirm permanent two-step deletion (**Delete → Delete this item? → Delete item**; no Undo/Trash).
- [ ] Reload the browser tab and confirm the edited event and completed task remain.
- [ ] Stop (`Ctrl+C`) and restart from the repository directory with the same `.venv` and absolute `DAYMARK_DB`; confirm both items persist.
- [ ] Select **Settings → Download backup** and confirm the JSON file downloads cleanly.
- [ ] Optional: follow Section 3 to restore into a separate port `8001` empty workspace, then return to port `8000`.

---

## 6. Sanitized Bug-Report Template

**Never include** passwords, OAuth tokens, private ICS links, personal email subjects, raw schedules, or backup JSON files in bug reports.

```text
Pilot Cohort / Build Commit: 3588c48e3e5a2581e95b465ca202834b31da7a97
OS & Exact Browser Version:
Git / Python / Node / npm Version:
Step / View: (Today / Calendar / Tasks / Search / Settings)
What I did: (sanitized steps only)
Expected result:
Actual result / Exact badge or message:
Record counts before -> after: (counts only, no titles)
Persisted after reload / restart? (yes / no / not checked)
Workaround or support help needed:
```
