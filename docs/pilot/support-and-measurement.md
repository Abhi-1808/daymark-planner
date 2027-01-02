# Core-Planner Pilot — Support Checklist, Gate Matrix & Measurement Plan

> **Draft proposal — NOT approved for pilot launch.** Merging this documentation records a reviewable proposal only; it does **not** launch a pilot. Inviting participants requires a named support contact (replacing `<MAINTAINER_SUPPORT_CONTACT>`), an approved cohort size, an approved observation period, and a recorded maintainer go/no-go decision.

- **Verified baseline commit:** `3588c48e3e5a2581e95b465ca202834b31da7a97` (`main`)
- **Latest `main` push CI:** [`53231719850`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53231719850) — **3/3 `success`** (`ubuntu-latest`: `148` backend / `20` frontend / Chromium smoke; `windows-latest`: `148` backend / `20` frontend / Chromium smoke; `android`: analyze clean / `10` Flutter tests / debug APK)
- **Companion participant guide:** [core-planner-pilot-guide.md](core-planner-pilot-guide.md)

---

## 1. Fresh-Worktree Installation Verification Record (`3588c48`)

Executed in a **fresh detached git worktree on an already provisioned development laptop with warm local caches** (no pre-existing `.venv` or `frontend/node_modules` inside the worktree), using a fresh disposable `DAYMARK_DB` and a second fresh empty DB for restore verification.

> **Scope of this timing:** This result establishes reproducibility in that provisioned environment. It does **not** measure installation time on a new student machine, cold network download, or clean Windows profile.

- **Prerequisites already installed on the host:**
  - OS: `Microsoft Windows 11 Home Single Language` (`10.0.26300`, `26H2`)
  - Git: `git version 2.56.1.windows.2`
  - Python: `Python 3.12.10` (`py -3.12` launcher present)
  - Node.js / npm: `v22.24.0` / `10.9.9`
  - Browser driver (verification only, **not** installed into `.venv`): headless Chromium `161.0.8219.4` via host Playwright
- **Untested configurations (not yet pilot-qualified):** Windows 10, Python versions other than `3.12.10`, Node versions other than `v22.24.0`, other desktop browsers (Edge, Brave), and a human interactive browser session (the rehearsal used automated Playwright control of installed `Google Chrome 159.0.8154.113` with isolated headless profiles, plus headless Chromium `161.0.8219.4` for verification).
- **Commands & timings (warm local caches):**
  - `py -3 -m venv .venv` *(participant guide updated to explicit `py -3.12` + version check)* → **`10.9s`**
  - `pip install --require-hashes -r requirements.lock` (`27` packages, SHA-256 verified) → **`26.6s`**
  - `npm --prefix frontend ci --include=dev` (`38` packages added, `45` audited, `0 vulnerabilities`) → **`13.4s`**
  - `npm --prefix frontend run build` (Vite `7.3.8`, `dist/index.html` built in `2.16s`) → **`4.1s`**
  - **Total fresh-worktree install (warm cache):** **`55.1s`** (zero undocumented dependencies, zero failures).
- **Acceptance walkthrough (real Uvicorn process + headless Chromium `161.0.8219.4`):**
  - Onboarding (**Open calendar**): **Pass**
  - Event create & edit (**Search anything → Event details → Edit event**): **Pass**
  - Task create, edit (**Task details → Edit task**), & complete (**Complete `<title>`**): **Pass**
  - Confirmed two-step delete (**Delete → Delete this item? → Delete item**): **Pass** *(no Undo/Trash on `main @ 3588c48`, `frontend/src/app.jsx:350-353`)*
  - Browser reload persistence: **Pass**
  - Server stop/restart on new port + fresh read: **Pass**
  - Backup export (**Download backup**, `1,127` bytes, keys `["dismissed", "preferences", "records", "version"]`, no `connections`/`sessions`/`token`): **Pass**
  - Restore into fresh empty eligible workspace (`can_restore: true` → **Restore workspace**, `Restored 2 records`, zero connected accounts): **Pass** (`db1_bytes: 61440`, `db2_bytes: 61440`)
- **Documentation gaps corrected in this PR:**
  - `README.md` / `docs/setup.md`: clarified that `requirements.lock` (without `requirements-desktop.lock` or `playwright install chromium`) suffices for core manual planning and backup/restore.
  - `docs/setup.md` / `README.md`: clarified that unconfigured source checkouts default to `data/daymark.sqlite3`, whereas `%LOCALAPPDATA%\Daymark\daymark.sqlite3` applies only when desktop Google/Microsoft client metadata is present and `data/daymark.sqlite3` does not exist (`backend/config.py:84-88`).

---

## 2. Support Checklist (Per Participant)

### Launch Prerequisites (Before Any Invitation)
- [ ] Replace `<MAINTAINER_SUPPORT_CONTACT>` with a named support contact in the participant guide.
- [ ] Record maintainer approval for cohort size, observation period, and go/no-go decision.

### Before Session 1
- [ ] Confirm participant consented in writing to supervised pilot participation and measurement logging (separate from any real-account connector consent).
- [ ] Confirm host matches the **verified configuration** (`Windows 11`, `Git`, `Python 3.12`, `Node 22`), or record explicitly if testing an unverified configuration.
- [ ] Confirm participant knows **not** to connect excluded integrations during the core-planner cohort.
- [ ] Confirm participant understands deletion is confirmed two-step with **no Undo/Trash**, **Clear workspace** is logical deletion only, and backups are preserved unless explicitly deleted.

### During Pilot
- [ ] Log setup completion, elapsed time, and any manual intervention needed (without recording private schedules or credentials).
- [ ] Triage any reproduced defect into a scoped GitHub issue using the sanitized bug-report template.
- [ ] Immediately **pause** new onboarding if any silent data loss, cross-source corruption, or credential/private-URL leak is reproduced.
- [ ] Do **not** ask participants for `.env`, `.token-key`, `daymark.sqlite3`, or backup JSON files unless explicitly sanitized and consented.

### Withdrawal / Cohort Close
- [ ] Record whether participant completed, withdrew, or had incomplete observation (never drop incomplete rows silently).
- [ ] Walk withdrawing participants through **Clear workspace** (`CLEAR`), stopping Uvicorn, deleting **only** their dedicated pilot database folder (`pilot-data`, and `pilot-restore-test` if created), preserving any backups they wish to keep, and clearing browser site data.
- [ ] State clearly: deleting local files and clearing browser data do not certify secure erasure; device encryption can reduce exposure but does not replace an appropriate device-retirement or sanitization procedure.

---

## 3. Capability-by-Capability Gate Matrix (Separate Integration Tracks)

Integrations remain **excluded** from participant scope until their individual entry gate passes.

| Track / Capability | Issue(s) | Current Evidence Class | Required Entry Evidence | Owner / Required Input | Core Pilot Status |
| --- | --- | --- | --- | --- | --- |
| **Core manual planner & backup/restore** | — | **Fresh-worktree verified** (`3588c48`, `55.1s` warm cache, CRUD/restart/backup/restore pass on Win 11 / Py `3.12.10` / Node `22.24.0` / headless Chromium `161.0.8219.4`) + CI [`53231719850`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53231719850) | Named support contact, approved cohort size & observation period, maintainer go/no-go decision | Maintainer | **Draft ready for go/no-go** |
| **Classic Outlook (Windows COM)** | `#19`, `#25` | **Partial live** (Calendar import/dedupe; unavailable initial connect on `1579191`); **synthetic** retention & header checks (`#50`–`#52`) | Supervised connect, repeat refresh, user-closed unavailable retention (`last_success` & records intact), user-reopened recovery (`error`/`error_kind` cleared), account mismatch, restart persistence; mail isolation if advertised | User opening/closing Classic Outlook | **Excluded (pending live)** |
| **Google Calendar & Tasks** | `#20`, `#21` | **Partial live** (Calendar/Tasks sync, `AUD-01` self-assigned Chat task); **synthetic** TZ/due validation | Initial/repeat sync, restart, failure retention, granted-scope behavior, account-switch isolation, and revocation → `needs_sign_in` | Consenting Google account | **Excluded (pending live)** |
| **Institutional CSV import** | `#23` | **Synthetic verified** (`test_direct_imports.py`, `test_csv_roundtrip.py`, `browser_smoke.py`); **Excel `16.0.20729.20116` failures observed** | Authorized representative CSV passing preview, merge, repeat, change, replace, stale-`409`, invalid-`422`, and restart checks (with Excel caveats documented) | Authorized anonymized CSV export | **Excluded (pending file)** |
| **Institutional ICS import** | `#23` | **Synthetic verified** (`browser_smoke.py` multi-week UI lifecycle + restart) | Same full workflow on authorized ICS; recurrence/timezone claims strictly limited to components actually present and tested | Authorized anonymized ICS export (`VTIMEZONE`/`RRULE`/`EXDATE`/`RECURRENCE-ID`) | **Excluded (pending file)** |
| **Bennett LMS ICS feed** | `#22` | **Partial live** (`0`-item feed sync); **synthetic** `error_kind` & A/B replacement safety (`#52`) | Authorized non-empty deadline feed, updates/cancellations, restart refresh, and expiry → `needs_sign_in` | Authorized non-empty Bennett LMS feed (legacy `lms-calendar.ics` requires explicit permission; lacks recurrence/TZ) | **Excluded (pending feed)** |
| **Microsoft Graph Calendar/To Do/Mail** | `#16`–`#18` | **Synthetic verified** only (`PR #11`, `#13`, `#14`) | Appropriate tenant/user consent **and** live qualification (`dueDateTime` TZ encoding, pagination, mail isolation) | Consenting M365 account / IT consent | **Excluded** |
| **MyCamu automatic sync** | `#3` | **Disabled** (`410`/`503`); ADR only | Written provider-approved API, personal ICS feed, or confirmed M365 timetable | Institutional approval | **Disabled / blocked** |
| **Windows one-click installer** | `#4` | **Plan only** (`docs/installer-and-acl-plan.md`) | Packaged build + clean-profile install/upgrade/uninstall + DACL safety | Maintainer + packaging work | **Excluded** |
| **Android companion app** | `#39` + proposed `AND-DEV-01` (`#2` closed w/ device scope open) | **CI/local debug APK + API 37 emulator shell** (`PR #48 @ 2ed2462`) | Physical ARM64 device, connected-HTTPS workflows, live TalkBack speech/swipe, and release signing/R8/ABI splits (`#39`) | Physical ARM64 device + maintainer signing & tracker authorization | **Excluded** |

---

## 4. Lightweight Pilot Measurement Plan

> **Set the observation period and thresholds below *before* inviting participants.** Automated test totals (`148` backend / `20` frontend / `10` Flutter) verify engineering regressions only — they are **not** evidence of adoption, retention, or product-market fit.

### Proposed Parameters (Confirm Before Launch)
- **Cohort size:** `3–5` consenting Windows participants (small supervised cohort; report exact `n` enrolled and `n` completing).
- **Observation period:** `14` calendar days from each participant's Session 1.

### Metrics Collected (Sanitized — Zero Private Schedule Contents)

| Metric | How Recorded | Pre-Set Pilot Success Threshold (Proposed) |
| --- | --- | --- |
| **Consent recorded** | Explicit yes/no + date before Session 1 | `100%` of active participants |
| **Setup completion & duration** | Completed install + reached **Open calendar**; elapsed minutes | `>= 80%` complete setup in `<= 20 min` without code edits |
| **First successful planning task** | Created/edited ≥ 1 event and ≥ 1 task, restarted, confirmed persistence | `>= 80%` of participants who completed setup |
| **Support interventions** | Count & category (prerequisite, command, browser, backup/restore) | Median `<= 1` intervention per participant during setup |
| **Observed defects** | Severity-tagged GitHub issues (data loss, crash, wrong date, UX confusion) | **`0`** silent data-loss or credential-leak defects |
| **Repeat usage** | Self-reported or session-count days opened during the 14-day window (`0–14`) | Exploratory signal; report full distribution (no PMF claim from `n <= 5`) |

### Reporting Rules
- Always report **sample size (`n`)**, **observation window**, **withdrawals**, and **incomplete observations** explicitly alongside counts (never omit drop-offs).
- Keep engineering test counts, pilot usability metrics, and commercial/partnership claims strictly separate.
