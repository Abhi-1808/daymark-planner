# 2026-12-23 — Sync and import audit

Audited the `daymark-planner` working tree on top of `fc6ff01`, including the
untracked desktop connector files. All builds, migrations and provider fixtures
ran in a separate directory or temporary database.

**Release decision:** hold the sync changes. Ordinary refreshes worked on a
fresh database, and batches of distinct valid MyCamu weeks imported atomically,
but the tests missed failures in upgrades, automatic retries, competing
operations and browser-import accounting.

## Findings

| Priority | Observation                                                                                                                                              | Fix and regression check                                                                                                                                                                           |
| -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| High     | Schema initialization only used `CREATE TABLE IF NOT EXISTS`; a database with an earlier six-column `sync_state` table raised `IndexError` on a new run. | Added an idempotent migration for both counters, preserving timestamps and error state; tested upgrading both earlier shapes and reopening each database twice.                                    |
| High     | OAuth failure handling built no production error with `needs_sign_in=True`; a revoked grant received three consecutive automatic attempts.               | Distinguish revoked/expired grants from transient outages provider bodies out of status. Tested the periodic loop with a short fixture interval, restart, manual reconnect and subsequent refresh. |
| Medium   | Concurrent sync operations could overwrite newer data.                                                                                                   | Attempt ownership recorded on `sync_state` and required at completion.                                                                                                                             |
| Medium   | Browser-import accounting could report the wrong success state.                                                                                          | Attempt-scoped status writes and transaction-atomic publish.                                                                                                                                       |

## Result

All findings above were fixed and covered by new regression tests. The
release-scope gap — MyCamu's one-week browser import with no remote refresh —
remained open (see the later MyCamu review).
