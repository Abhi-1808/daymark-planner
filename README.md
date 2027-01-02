<h1 align="center"><img src="docs/media/hero.svg" alt="Daymark — Make room for what matters today." width="100%"></h1>

<p align="center"><strong>A personal academic planner for classes, assignments, exams and study time.</strong><br>
Run Daymark on your own computer. Bring in the schedules you are authorized to use and plan around them.</p>

<p align="center">
  <a href="https://github.com/Abhi-1808/daymark-planner/actions/workflows/checks.yml"><img src="https://github.com/Abhi-1808/daymark-planner/actions/workflows/checks.yml/badge.svg?branch=main" alt="Main branch CI checks"></a>
  <a href="docs/release-status.md"><img src="https://img.shields.io/badge/status-in%20development-234fce?style=flat" alt="Status: in development"></a>
  <a href="COPYRIGHT.md"><img src="https://img.shields.io/badge/copyright-reserved-475569?style=flat" alt="Copyright reserved"></a>
</p>

<p align="center">
  <a href="#try-daymark"><strong>Try Daymark</strong></a> ·
  <a href="#explore-the-workspace">Explore</a> ·
  <a href="#research-and-engineering-foundations">Research</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/today-dark.webp">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/today-light.webp">
  <img src="docs/media/today-light.webp" alt="Daymark Today dashboard displaying fictional classes, a free-time estimate, tasks and upcoming events." width="100%">
</picture>

<p align="center"><sub>Today workspace · <a href="docs/media/today-light.webp">Light</a> / <a href="docs/media/today-dark.webp">Dark</a> · All application media uses fictional demonstration records.</sub></p>

## Why Daymark?

A student's timetable, assignment deadlines, exam dates and personal commitments often live in different places. Knowing what is due is only part of the problem. Students also need to see when they can realistically work on it.

Daymark brings authorized calendar information and personal tasks into a single workspace, then helps students identify free time, review conflicts and schedule study blocks. Students retain control over the plans they confirm.

**Research-informed engineering.** Explore the project’s [research foundations](#research-and-engineering-foundations) and the code and tests behind its planning and synchronization decisions.

> **Project status:** Daymark is in active development. Source installation is available. There is no public hosted demo, one-click Windows installer or Play Store release. Integration and platform verification gates are tracked in the [release status](docs/release-status.md).

## Contents

- [Explore the workspace](#explore-the-workspace)
- [Research and engineering foundations](#research-and-engineering-foundations)
- [Try Daymark](#try-daymark)
- [Bring in your timetable](#bring-in-your-timetable)
- [Architecture](#architecture)
- [Privacy and security](#privacy-and-security)
- [Roadmap](#roadmap)
- [Contribute and explore documentation](#contribute-and-explore-documentation)

## Explore the workspace

### See your week at a glance

Month, week and day views show classes, personal commitments and deadlines together. Filter by type or source and inspect events from the calendar.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/calendar-dark.webp">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/calendar-light.webp">
  <img src="docs/media/calendar-light.webp" alt="Daymark weekly calendar with fictional classes and color-coded deadlines." width="100%">
</picture>

<p align="center"><sub>Week view · <a href="docs/media/calendar-light.webp">Light</a> / <a href="docs/media/calendar-dark.webp">Dark</a></sub></p>

### From deadlines to focused work

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Assignments &amp; tasks</strong><br>
      <a href="docs/media/assignments-light.webp"><img src="docs/media/assignments-light.webp" alt="Tasks view with sample database and graph assignments, priority and completion filters."></a>
      Track deadlines, priorities and completion. Filter by subject and status.
    </td>
    <td width="50%" valign="top">
      <strong>Study planner</strong><br>
      <a href="docs/media/study-light.webp"><img src="docs/media/study-light.webp" alt="Study view with available time, seven-day workload, selected tasks and timetable checks."></a>
      Identify free slots around busy events and preview study blocks before adding them.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <strong>Exam preparation</strong><br>
      <a href="docs/media/exam-light.webp"><img src="docs/media/exam-light.webp" alt="Exam preparation form for fictional database midterm with revision topics and estimated minutes."></a>
      Select an exam or date, estimate topic durations and review revision sessions.
    </td>
    <td valign="top">
      <strong>Attendance</strong><br>
      <a href="docs/media/attendance-dark.webp"><img src="docs/media/attendance-dark.webp" alt="Dark attendance tracker with fictional Data Structures check-ins and a target."></a>
      Log attendance and compare recorded check-ins with a personal target.
    </td>
  </tr>
</table>

**Quick Add** turns an entry such as `Review SQL tomorrow at 4 pm for 45m p1` into a draft to review. Search events, tasks and subjects with Ctrl+K / Command+K.

<details>
<summary><strong>Watch a study planning workflow (8 seconds)</strong></summary>

Select a planning date and a task, preview generated time blocks, then confirm. Daymark adds the accepted blocks to the local calendar.

<img src="docs/media/study-workflow.gif" alt="Recorded workflow showing task selection, study plan preview, confirmation and the calendar." width="100%">

</details>

<details>
<summary><strong>Watch an exam preparation workflow (6 seconds)</strong></summary>

Choose an examination and enter topics with time estimates. Preview the suggested revision sessions before confirming.

<img src="docs/media/exam-workflow.gif" alt="Recorded workflow showing exam selection, topic entry, revision preview and confirmation." width="100%">

</details>

### Plan from a smaller screen

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/media/mobile-light.webp" alt="Responsive web Today dashboard in light mode at a mobile viewport." width="220"><br><sub>Mobile web · Light</sub></td>
    <td align="center" width="33%"><img src="docs/media/mobile-dark.webp" alt="Responsive web Today dashboard in dark mode at a mobile viewport." width="220"><br><sub>Mobile web · Dark</sub></td>
    <td align="center" width="33%"><img src="docs/media/android-connection.webp" alt="Android emulator showing the Daymark companion connection screen with an empty server address." width="220"><br><sub>Android emulator · Connection</sub></td>
  </tr>
</table>

Daymark's responsive web interface is available on phones via a privately accessible HTTPS host. The development-stage Android companion uses Flutter and an embedded WebView to open that same workspace. The connection screen above was captured from the main-branch CI debug APK on an Android emulator. A live WebView connection and physical-device test remain pending; there is no Play Store release. See the [Android guide](mobile/README.md) and [private phone access](docs/setup.md#private-phone-access).

## Research and engineering foundations

The [Daymark research hub](docs/research/README.md) brings together foundational literature, product research, the Daymark 2.0 blueprint, the Milestone 2 engineering report and the 2026 engineering audits. It traces findings to engineering decisions, implementation and validation, with explicit evidence classes and implementation statuses.

| Explore the research | Evidence and reproducibility |
| --- | --- |
| [Research methodology](docs/research/RESEARCH-METHODOLOGY.md) · [Literature reviews by domain](docs/research/README.md#literature-reviews-by-domain) | [Research-to-features matrix](docs/research/RESEARCH-TO-FEATURES.md) |
| [Annotated bibliography](docs/research/BIBLIOGRAPHY.md) · [BibTeX references](docs/research/references.bib) | [Historical inventory](docs/research/historical-research/README.md) · [Source register](docs/research/historical-research/source-register.json) |
| [Engineering research](docs/research/engineering/README.md) · [Product research](docs/research/README.md#product-research) | [Evaluation framework](docs/research/experiments/evaluation-framework.md) · [Quality control report](docs/research/QC-REPORT.md) |

### Research in the implementation

| Research question | Current engineering evidence |
| --- | --- |
| How can a planner find usable study time? | [Planning functions](frontend/src/planner.js) calculate free intervals, account for travel buffers, prioritize tasks and spread exam topics. [Planner tests](tests/planner.test.mjs) verify representative cases. |
| How can imports preserve a trustworthy schedule? | [Provider orchestration](backend/providers.py) and [atomic snapshots](backend/store.py) preserve prior records on failed refreshes. [Release-safety tests](tests/test_release_safety.py) exercise stale attempts and import review. |
| How can sensitive academic information stay under user control? | [Local storage and authentication](docs/architecture.md#security-model), encrypted connection tokens and [protected-workspace cache behavior](frontend/src/api.js). |
| How can findings become better product decisions? | [Release status and verification gates](docs/release-status.md) distinguish implemented work from live-account and device checks. |

The traceability matrix distinguishes verified behavior, incomplete verification and proposed work. CRDTs, an independent offline Android app and reward loops remain proposals or deferred work. Learning, grade and accessibility outcomes require appropriate evaluation.

**Citing Daymark** — Use the repository's [citation metadata](CITATION.cff) for academic references and the [bibliography](docs/research/BIBLIOGRAPHY.md) to trace underlying sources.

## Try Daymark

Daymark runs locally from source with Git, **Python 3.11+** and **Node.js 22.12+** with npm. Choose **Load sample data** after opening Calendar to explore fictional classes, tasks and exams without connecting an account. Sample records can be removed in Settings.

<details>
<summary><strong>Show the local install steps</strong></summary>

Clone the repository and enter its folder:

```bash
git clone https://github.com/Abhi-1808/daymark-planner.git
cd daymark-planner
```

**Windows PowerShell:**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-desktop.lock
.\.venv\Scripts\python.exe -m playwright install chromium
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

**macOS or Linux:**

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-desktop.lock
python -m playwright install chromium
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Then open [http://localhost:8000](http://localhost:8000) in your browser and
choose **Open calendar**. Stop the server with `Ctrl+C` in the terminal.

For manual planning and backup/restore only (without Classic Outlook or Bennett
browser capture), you can install `requirements.lock` instead of
`requirements-desktop.lock` and skip `playwright install chromium`. Set
`DAYMARK_DB` to a dedicated file path to keep an isolated workspace (otherwise
an unconfigured source checkout writes to `data/daymark.sqlite3`).

These steps run Daymark on your computer only. To open it from a phone, use
the [private phone access guide](docs/setup.md#private-phone-access); do not
expose the server to the public internet.

</details>

For development and test commands, see the [testing guide](docs/testing.md).

## Bring in your timetable

Use a source you have permission to access. Daymark imports information without changing the original provider events.

| Source | Availability and limitations |
| --- | --- |
| **ICS / CSV** | Implemented. Import an authorized calendar or spreadsheet file and review merge/replace changes before confirmation. |
| **Bennett LMS** | Implemented. Local desktop sign-in can generate and refresh a calendar subscription; an authorized ICS file or link also works. Current-account verification remains a release gate. |
| **Google Calendar and Tasks** | Implemented. Requires publisher-owned app registration and account consent. Live verification remains a release gate. |
| **Microsoft Outlook and To Do** | Implemented. Requires publisher-owned app registration; some school accounts may require administrator consent. Live verification remains a release gate. |
| **Classic Outlook for Windows** | Implemented. Reads a selected local calendar and Tasks folder with Classic Outlook open. New Outlook is unsupported for this path; live verification remains a release gate. |
| **MyCamu** | Automatic sign-in and refresh **disabled**. Use authorized ICS/CSV exports or a school calendar if provided through Outlook. Completeness of an Outlook timetable remains unverified. |

Google and Microsoft one-time setup belongs to the person publishing Daymark. Source installations need that setup before sign-in is available; students should not have to supply developer keys or secrets. See the [account-connection guide](docs/setup.md) for details.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/architecture.svg">
  <img src="docs/media/architecture.svg" alt="System architecture: browser and Flutter WebView connect to a FastAPI host which stores the SQLite workspace and reads authorized source data." width="100%">
</picture>

<p align="center">
  <img src="https://img.shields.io/badge/React-202b48?style=flat&amp;logo=react&amp;logoColor=61DAFB" alt="React">
  <img src="https://img.shields.io/badge/FastAPI-202b48?style=flat&amp;logo=fastapi&amp;logoColor=4fc6b7" alt="FastAPI">
  <img src="https://img.shields.io/badge/SQLite-202b48?style=flat&amp;logo=sqlite&amp;logoColor=ffffff" alt="SQLite">
  <img src="https://img.shields.io/badge/Flutter-202b48?style=flat&amp;logo=flutter&amp;logoColor=54c5f8" alt="Flutter">
</p>

The browser and Android companion use a single-user FastAPI server. It serves the React interface and API from one origin and stores the workspace in SQLite. Source connectors read authorized records into the host. Remote access requires HTTPS and a workspace password.

<details>
<summary><strong>How calendar refresh preserves the previous schedule</strong></summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/sync-flow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/sync-flow.svg">
  <img src="docs/media/sync-flow.svg" alt="A provider snapshot is fetched and validated; a current sync attempt publishes atomically, advances the revision and triggers a UI fetch. A failed or stale attempt retains the previous snapshot." width="100%">
</picture>

The connector validates response completeness before publication. Current attempt ownership prevents stale attempts from overwriting newer snapshots. Records, token updates and status publish together; the UI polls a revision token before requesting the updated workspace. A failed refresh preserves the prior schedule.

- [Architecture overview](docs/architecture.md) — components, data model, sync and route map
- [Implementation](backend/store.py) — atomic snapshot and revision handling
- [Provider tests](tests/test_release_safety.py) — representative failure and concurrency cases
- [MyCamu integration decision](docs/adr/0001-mycamu-timetable-sync.md)
- [Calendar design research](docs/calendar-sync-architecture.md) · [Backend architecture survey](docs/backend-architecture-research.md)

</details>

## Privacy and security

- **Single local workspace.** There is no Daymark cloud account or hosted service. A self-hosted server is yours to operate.
- **Host-side connection protection.** Saved tokens and subscription links are encrypted. The database, key, private configuration, exports and calendar links must be kept private.
- **Limited offline viewing.** An unprotected workspace may be viewed offline after loading. Password-protected workspaces require an authenticated connection. Editing and syncing require the server.
- **Data controls.** Clear workspace performs logical deletion. Revoke permissions at providers separately, and clear cached data and retained backups when handing off a device.

Read the [privacy notice](PRIVACY.md), [security policy](SECURITY.md) and [data clearing guide](docs/setup.md#clearing-data-and-device-handoff). Keep a source installation bound to loopback; for phone access, follow the [private HTTPS guide](docs/setup.md#private-phone-access).

**Security concerns:** [Report a suspected vulnerability privately](https://github.com/Abhi-1808/daymark-planner/security/advisories/new) through GitHub. Keep vulnerability details and student data out of public issues.

## Roadmap

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/roadmap-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/roadmap.svg">
  <img src="docs/media/roadmap.svg" alt="Roadmap with implemented planner foundations, current verification gates for integrations and platforms, and conditional future work." width="100%">
</picture>

| Implemented | Current verification and release decisions | Future / conditional |
| --- | --- | --- |
| Planning, assignments, exams and attendance; file import review; local workspace; sync safety and themes. | [Provider verification](https://github.com/Abhi-1808/daymark-planner/issues/1), [Android device check](https://github.com/Abhi-1808/daymark-planner/issues/2), [Windows packaging](https://github.com/Abhi-1808/daymark-planner/issues/4), accessibility assessment and backup/restore test coverage. | [Supported MyCamu pathway](https://github.com/Abhi-1808/daymark-planner/issues/3), if approved, and distribution or evaluation work after verification. |

The roadmap is a direction of work with no delivery dates. The [beta release tracker](docs/release-status.md) is the source of truth for readiness and open blockers. The approved [recovery investigation roadmap](docs/roadmap.md) describes phased investigations and their exit criteria.

## Contribute and explore documentation

Daymark welcomes feedback from students, engineers and researchers. Use the [issue templates](https://github.com/Abhi-1808/daymark-planner/issues/new/choose) or a reviewed pull request. Keep contributions focused, evidence-based and free of real student records.

| Start here | Project standards |
| --- | --- |
| [Setup and account connections](docs/setup.md) | [Contributing](CONTRIBUTING.md) |
| [Testing](docs/testing.md) | [Code of conduct](CODE_OF_CONDUCT.md) |
| [Architecture](docs/architecture.md) | [Governance](GOVERNANCE.md) |
| [Research hub](docs/research/README.md) · [Citation](CITATION.cff) | [Privacy](PRIVACY.md) · [Security](SECURITY.md) |
| [Android development](mobile/README.md) | [Accessibility](ACCESSIBILITY.md) |
| [Release status](docs/release-status.md) · [Changelog](CHANGELOG.md) | [Media provenance](docs/media/README.md) |

Original Daymark material is published for review and collaboration with all rights reserved. See [Copyright and permissions](COPYRIGHT.md).

<p align="center"><img src="frontend/public/daymark.svg" alt="" width="42"></p>
