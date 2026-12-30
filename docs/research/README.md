# Research and audit history

This folder records the investigation, audits and reviews that shaped Daymark's
current design. The detailed working notes and diagnostic scripts live outside
the repository (in the developer's review folders); this folder holds the
consolidated, current-state summaries so a reader of the repository can follow
what was found, what was fixed, and what remains open.

Each review target ran against a separate copy or temporary database with
synthetic accounts and provider responses. No live campus, Google or Microsoft
account was used unless explicitly noted as a live check, and no credentials or
session files were committed.

## Timeline

| Date       | Review                                                             | What it found                                                                                         | Status today               |
| ---------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------- | -------------------------- |
| 2026-12-23 | [Sync and import audit](2026-12-23-sync-audit.md)                  | Schema migration, OAuth retry, concurrent sync, browser-import accounting                             | Fixed                      |
| 2026-12-24 | [Sync and import audit, correction pass](2026-12-24-sync-audit.md) | MyCamu week-scoped import, relabeled provider errors, regression coverage                             | Fixed                      |
| 2026-12-25 | [Sync review](2026-12-25-sync-audit.md)                            | Eight sync/data failures (timezone pruning, overlapping weeks, stale writes, 403 quota misclassified) | Fixed                      |
| 2026-12-25 | [Recovery and folder audit](2026-12-25-recovery-audit.md)          | The missing connectors survived on disk in `project_phython`                                          | Connectors recovered       |
| 2026-12-26 | [MyCamu sign-in review](2026-12-26-mycamu-review.md)               | Three OTP/session defects; portal restricts automated sign-in                                         | Automatic sign-in disabled |
| 2026-12-27 | [Connection roadmap](2026-12-27-connection-roadmap.md)             | Ranked paths to the sign-in-once timetable goal                                                       | See roadmap                |
| 2026-12-29 | [Beta audit](2026-12-29-beta-audit.md)                             | Three data-integrity P0s, CSV escaping, purge, sync ownership, backup                                 | Fixed / tracked            |

## Documents in this repository

- [`../roadmap.md`](../roadmap.md) — phased recovery roadmap (investigation → beta).
- [`../release-status.md`](../release-status.md) — current state and the
  ready-to-file GitHub issue backlog.
- [`../architecture.md`](../architecture.md) — consolidated architecture overview.
- [`../camu-architecture.md`](../camu-architecture.md) — MyCamu integration map.
- [`../calendar-sync-architecture.md`](../calendar-sync-architecture.md) — design
  research: UI/layout, state/sync, calendar core, psychology.
- [`../backend-architecture-research.md`](../backend-architecture-research.md) —
  planner categories, reward loops, calendar sync protocols.
- [`../bibliography.md`](../bibliography.md) — all research sources consulted.
- [`../adr/0001-mycamu-timetable-sync.md`](../adr/0001-mycamu-timetable-sync.md) —
  the MyCamu decision record.
- [`../setup.md`](../setup.md) — configuration and provider setup.
- [`../testing.md`](../testing.md) — how to test and audit dependencies.
