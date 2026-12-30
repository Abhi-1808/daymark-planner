<p align="center">
  <img src="frontend/public/daymark.svg" alt="Daymark calendar icon" width="88">
</p>

<h1 align="center">Daymark</h1>

<p align="center">
  <strong>Make room for what matters today.</strong><br>
  A student planner for classes, assignments, exams, and study time.
</p>

<p align="center">
  <a href="https://github.com/Abhi-1808/daymark-planner/actions/workflows/checks.yml">
    <img src="https://github.com/Abhi-1808/daymark-planner/actions/workflows/checks.yml/badge.svg?branch=main" alt="Daymark checks">
  </a>
  <a href="https://github.com/Abhi-1808/daymark-planner/issues">
    <img src="https://img.shields.io/github/issues/Abhi-1808/daymark-planner" alt="Open issues">
  </a>
</p>

Daymark brings the moving parts of student life into one place. See what's
coming up, keep track of what needs doing, and find study time that fits around
your classes.

> **In plain English:** Daymark is a planner you run for yourself. It is not a
> school, a calendar provider, or a hosted website. You bring in your schedule
> from a supported account or an authorized calendar file.

## What can I do with it?

| If you need to... | Daymark helps you... |
| --- | --- |
| Work out what is next | See today's classes, tasks, and free time together. |
| Keep your timetable understandable | Switch between month, week, and day views; filter by source or type. |
| Remember an assignment | Add a task, set its deadline and priority, and mark it done. |
| Find time to focus | Preview study blocks around your calendar before adding them. |
| Prepare for an exam | Make a revision plan from the exam date, topics, and time estimates. |
| Keep an eye on attendance | Record class check-ins and compare attendance with your target. |
| Find something quickly | Search events, tasks, and subjects from one place. |

Quick Add can understand a note like `Review SQL tomorrow at 4 pm for 45m p1`
(`45m` means 45 minutes; `p1` means priority 1). It creates a draft for you to
review before saving.

## How it fits together

Bring in the schedule and deadlines you are allowed to use. Daymark puts them
beside your own tasks, then helps you decide what to do next.

```mermaid
flowchart LR
    A[Classes and calendar] --> D[Daymark]
    B[Assignments and exams] --> D
    C[Your tasks] --> D
    D --> E[See the day ahead]
    E --> F[Choose a next step]
    F --> G[Preview time to study]
```

For example, if you have a lecture in the morning and an assignment due soon,
Today shows both. Study can suggest open time later in the day; you can review
the suggestion before it becomes part of your calendar.

## Bringing in your timetable

Choose a source you have permission to access. Daymark imports calendar
information; it does not change the original events in your school's or
personal calendar.

| Source | What to expect |
| --- | --- |
| **Calendar or spreadsheet file** | Import an authorized ICS calendar file or CSV spreadsheet. Review what will be added or removed before confirming. |
| **Bennett learning portal (LMS)** | Sign in to Bennett's calendar export page from the local desktop app to create and refresh a calendar subscription. An ICS calendar file or link can also be used. |
| **Google Calendar and Tasks** | Connect a Google account after the Daymark maintainer has set up Google's one-time app registration. |
| **Microsoft Outlook and To Do** | Connect a Microsoft account after the Daymark maintainer has set up Microsoft's one-time app registration. Some school accounts may need administrator approval. |
| **Classic Outlook for Windows** | Import the selected local Outlook calendar and Tasks folder while Classic Outlook is open. |
| **MyCamu** | Direct automatic MyCamu sign-in is disabled. Use an authorized ICS/CSV import, or a school calendar shared through Outlook if your institution provides one. A complete Outlook timetable has not been verified. |

The Google and Microsoft setup is done once by the person publishing Daymark.
If you download the project code to run it yourself, those sign-in options will
not work until that setup has been done. Students should not have to supply
developer keys or secrets. The [setup guide](docs/setup.md) explains the
available options and their limitations.

## Your data and privacy

- **No Daymark cloud account:** a local installation stores its workspace on
  your computer. If you choose to run Daymark on a server, that server is yours
  to operate.
- **Your workspace is separate:** Daymark stores your schedule, tasks, and
  preferences in a database on the machine running it.
- **Connections are protected:** saved sign-in tokens are encrypted on the
  machine running Daymark. Keep the database, encryption key, `.env` file,
  private calendar links, and timetable exports out of public posts.
- **Offline has limits:** an unprotected local workspace may be viewed offline
  after it has loaded. Protected workspaces need an authenticated connection,
  and editing or syncing always requires the Daymark server.

For a shared computer or device handoff, follow the [data clearing guide](docs/setup.md#clearing-data-and-device-handoff).

## Try Daymark

There is **no public hosted demo or one-click Windows installer yet**. For now,
you run Daymark on your own computer. After it opens, choose **Load sample
data** to explore the calendar and planner without connecting a real account.
The sample records are fictional and can be removed in Settings.

The source install needs Git, Python 3.11 or newer, and Node.js 22.12 or newer
with npm. On Windows, open PowerShell; on macOS or Linux, open a terminal.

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

These steps run Daymark on your computer only. To open it from a phone, use
the [private phone access guide](docs/setup.md#private-phone-access); do not
expose the server to the public internet.

</details>

## What about Android?

Daymark has an Android client that connects to a Daymark server you run. It is
still in development: there is no Play Store release, and a real-device test is
still needed. The [Android guide](mobile/README.md) explains how to build and
connect it. CI can produce a debug APK, but that is for testing rather than a
finished consumer release.

## Where the project stands

Daymark is in active development. The main planner, imports, and automated
checks are in place, but a few things are not ready to promise as finished
features:

- There is no one-click Windows installer yet.
- Direct automatic MyCamu sign-in is disabled until an approved integration
  exists.
- Live sign-in and refresh still need verification for some provider and
  school-account setups.
- Android needs a physical-device check before it is ready for general use.

See the [beta release tracker](docs/release-status.md) for what is complete and
what remains.

## Want to help?

Daymark is a public project. You can [report a bug or suggest an idea](https://github.com/Abhi-1808/daymark-planner/issues),
comment on an existing issue, or propose a change through a pull request.
Contributors do not get direct write access by default; changes are reviewed
before they are merged. Start with the [contributor guide](CONTRIBUTING.md).

Please do not include passwords, login codes, token files, private calendar
links, local databases, or personal schedules in issues or pull requests. Use
GitHub's private security reporting for suspected security problems.

## Research and engineering foundations

Daymark's design is informed by a wider body of research than this README can
cover. The [research hub](docs/research/README.md) connects the foundational
literature, product analysis, the Daymark 2.0 blueprint, the Milestone 2
engineering report and the 2026 engineering audits to the code, and separates
implemented features from proposals and open questions.

- [Research methodology](docs/research/RESEARCH-METHODOLOGY.md) — evidence
  classes, status vocabulary and reproducibility rules
- [Literature reviews](docs/research/README.md#literature-reviews-by-domain) —
  scheduling, calendar protocols, local-first, learning science, behavioural
  science, HCI/accessibility
- [Research-to-features matrix](docs/research/RESEARCH-TO-FEATURES.md) —
  finding → decision → code → validation
- [Annotated bibliography](docs/research/BIBLIOGRAPHY.md) and
  [references.bib](docs/research/references.bib)
- [Engineering research](docs/research/engineering/README.md) and
  [evaluation framework](docs/research/experiments/evaluation-framework.md)

Anything described as a proposal (for example CRDTs, an independent local
Android app, or reward loops) is **not** implemented; the matrix says so.

## Explore more

- [Setup and account-connection guide](docs/setup.md)
- [Testing guide](docs/testing.md)
- [Architecture overview](docs/architecture.md)
- [Design research](docs/calendar-sync-architecture.md)
- [Backend architecture survey](docs/backend-architecture-research.md)
- [Research and audit history](docs/research/README.md)
- [Annotated bibliography](docs/research/BIBLIOGRAPHY.md)
- [Android guide](mobile/README.md)
- [Beta release status](docs/release-status.md)
- [Changelog](CHANGELOG.md)
