# 2026-12-25 — Recovery and folder audit

The four missing connector modules (the MyCamu and Bennett sign-in capture and
their API clients) were not present in the `daymark-planner` tree. This audit
located surviving originals on disk and verified they could be recovered.

## What was found

- The original MyCamu and BCC LMS connector source survived in the untracked
  `project_phython` directory (a different copy of the app), alongside their
  tests and the `Backend/sync.py`, `item_sync.py`, `scheduler.py`,
  `source_configuration.py` and `runtime.py` helpers.
- The four connector modules had zero `Backend.*` relative imports at runtime,
  so they were self-contained and portable.
- The previously private repository `daymark-student-planner` was archived; its
  reachable history, two source snapshots, issues, pull request and CI logs were
  preserved in the `daymark-student-planner-recovery` folder.

## Outcome

The connectors were recovered and adapted to Daymark's SQLite/Pydantic sync
flow (a separate SQLAlchemy stack was not reintroduced). Lost secrets and the
original team's private credential files were not copied; no credentials were
read.

## Related

- [`../camu-architecture.md`](../camu-architecture.md) — what the MyCamu
  front-end bundles revealed and the supported paths that followed.
- The original recovery manifest (`daymark-student-planner-recovery/RECOVERY.md`)
  is kept outside the repository with the archived history and evidence.
