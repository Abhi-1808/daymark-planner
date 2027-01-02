# Daymark Core-Planner Pilot — Participant Guide

> **Draft for maintainer go/no-go review.** Do not distribute or invite participants until maintainer approval is recorded.

- **Tested baseline commit:** `3588c48e3e5a2581e95b465ca202834b31da7a97` (`main`, post-merge CI [`53231719850`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53231719850): **success**)
- **Supported pilot environment:** Windows 11 (`10.0.26300`, `26H2` verified; Windows 10/11 expected), Python `3.12.10` (`3.11+` required), Node.js `v22.24.0` (`22.12+` required) with npm `10.9.9`, Chromium-based desktop browser (Edge/Chrome/Brave).
- **Support contact:** `<MAINTAINER_SUPPORT_CONTACT>` *(replace with designated contact before inviting participants)*

---

## 1. What Is Supported vs Excluded in This Pilot

### Supported (in scope for this cohort)
- **Manual calendar planning:** Create, edit, and delete local events (timed and all-day), month/week/day views, and search (`Search anything`).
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

All commands run in **Windows PowerShell** from a fresh folder dedicated to the pilot. You do **not** need `requirements-desktop.lock`, Playwright, developer API keys, or OAuth secrets for this core-planner pilot.

```powershell
# 1. Clone the exact pilot commit
git clone https://github.com/Abhi-1808/daymark-planner.git
cd daymark-planner
git checkout 3588c48e3e5a2581e95b465ca202834b31da7a97

# 2. Install web runtime and build the frontend (~55 s with warm cache; longer on cold download)
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
npm --prefix frontend ci --include=dev
npm --prefix frontend run build

# 3. Choose an isolated database file and launch locally
$env:DAYMARK_DB = "$PWD\pilot-data\daymark.sqlite3"
$env:DAYMARK_ORIGIN = "http://localhost:8000"
$env:DAYMARK_SYNC_SECONDS = "0"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

- **Open Daymark:** Visit `http://localhost:8000` and select **Open calendar**.
- **Shutdown:** Press `Ctrl+C` in the PowerShell terminal running Uvicorn.
- **Restart:** Re-run step 3 with the **same** `DAYMARK_DB` path and refresh your browser tab.
- **Default database note:** If you omit `DAYMARK_DB`, an unconfigured source checkout writes to `data\daymark.sqlite3` inside the repository (not `%LOCALAPPDATA%\Daymark`). Always keep `DAYMARK_DB` set explicitly if you run more than one workspace.

---

## 3. Backup, Restore, Withdrawal & Clearing Data

- **Download a backup:** **Settings → Workspace data → Download backup** saves a JSON file containing `version`, `records`, `preferences`, and `dismissed`. It **excludes** account credentials, OAuth tokens, and connections. Keep backup files private.
- **Restore a backup:** **Restore workspace** is enabled **only** in an empty workspace with no connected accounts and no running imports (`can_restore: true`). To restore into a new workspace, start Daymark with a fresh `DAYMARK_DB` path, select the JSON file under **Daymark backup file**, and select **Restore workspace**.
- **Withdraw from the pilot / clear your data:**
  1. Stop using Daymark and export a backup only if you want to keep your manual notes.
  2. In **Settings → Workspace data → Clear workspace**, type `CLEAR` and select **Permanently clear workspace**.
  3. Stop the server (`Ctrl+C`), delete your pilot database folder (including `daymark.sqlite3`, any `*-wal`/`*-shm` files, and any `.token-key` if created), and clear browser site data for `http://localhost:8000`.
- **Important limitation (no secure erasure):** **Clear workspace** performs **logical deletion** only — it removes rows from SQLite without overwriting freed disk pages. On a shared or returning device, also delete the data folder and rely on full-disk encryption if secure physical erasure is required.

---

## 4. Known Limitations & Recovery Steps

- **No Undo / Trash for deleted items:** Deleting a manual event or task uses a two-step inline confirmation (**Delete** → **Delete this item?** → **Delete item**), then removes the record permanently. Use **Download backup** before bulk edits.
- **Accessibility limitations:** Dialog names, search input label, modal focus containment/restoration, and mobile Settings reflow have automated regression coverage, **not** a claim of complete accessibility compliance or full screen-reader qualification.
- **Recurrence limitations:** Basic DST-safe weekly/daily recurrence has automated unit coverage, **not** a claim of universal recurrence correctness (e.g., complex RFC 5545 `EXDATE`/`RDATE`/institutional exceptions).
- **Spreadsheet export caveat:** **Export CSV** writes a UTF-8 BOM for better Unicode opening, but Excel `16.0.20729.20116` still coerces ISO dates and splits quoted multiline notes under `QueryTables`. Do not edit and re-import dated or multiline CSVs without verifying values.
- **Recovery if the browser shows stale data or fails to connect:** Confirm the Uvicorn terminal is still running on `127.0.0.1:8000` with the same `DAYMARK_DB`, press `Ctrl+Shift+R` to reload, or restart the server (`Ctrl+C`, then step 3). Never expose the loopback server directly to the public internet.

---

## 5. First-Session Scenario Checklist (~10 minutes)

Complete these checks during your first session using **non-sensitive test records** (or your own manual schedule):

- [ ] Launch Daymark from PowerShell and select **Open calendar**.
- [ ] Create a manual timed event via **Create → New event**; confirm it appears on Calendar.
- [ ] Find it with **Search anything**, open **Event details → Edit event**, rename it, and save.
- [ ] Create a manual task via **Create → New task**; edit its title (**Edit task**) and click **Complete `<title>`**; confirm it moves to **Completed**.
- [ ] Create one throwaway task and confirm two-step deletion (**Delete → Delete this item? → Delete item**).
- [ ] Reload the browser tab and confirm the edited event and completed task remain.
- [ ] Stop (`Ctrl+C`) and restart the server with the same `DAYMARK_DB`; confirm both items persist.
- [ ] Select **Settings → Download backup** and confirm the JSON file downloads cleanly.
- [ ] Optional: start a second empty workspace (`DAYMARK_DB` pointing to a new path) and restore the backup via **Restore workspace**.

---

## 6. Sanitized Bug-Report Template

**Never include** passwords, OAuth tokens, private ICS links, personal email subjects, raw schedules, or backup JSON files in bug reports.

```text
Pilot Cohort / Build Commit: 3588c48e3e5a2581e95b465ca202834b31da7a97
OS & Browser Version: (e.g., Windows 11 26H2 / Edge 1xx)
Python / Node Version:
Step / View: (Today / Calendar / Tasks / Search / Settings)
What I did: (sanitized steps only)
Expected result:
Actual result / Exact badge or message:
Record counts before -> after: (counts only, no titles)
Persisted after reload / restart? (yes / no / not checked)
Workaround or support help needed:
```
