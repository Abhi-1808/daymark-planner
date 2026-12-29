# 2026-12-29 — Beta readiness audit

Reviewed the current working tree (24 changed, staged or untracked paths) on the
`recover-connectors` baseline and a separate copy with 90 source and candidate
files. All diagnostic requests used synthetic data.

**Release recommendation:** share a private review branch for synthetic-data
testing after curating the changes. Hold a real-account beta until the P0
data-integrity and privacy issues are corrected.

## P0 — fix before real-account testing (all fixed)

| Finding                                                                                                               | Fix                                                                                                                           |
| --------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| A malformed Google response deleted existing events (an HTTP 200 JSON object with an unrelated field became "empty"). | Validate the provider response contract; preserve previous records on malformed/incomplete pages.                             |
| Importing a second timetable week silently removed the previous week.                                                 | Week/range-scoped reconciliation with explicit merge vs replace; preview shows additions, changes and removals.               |
| CSV formula escaping was incomplete (title escaped, other string fields not).                                         | Escape every exported string field; import→export round-trips stay stable.                                                    |
| Competing sync attempts could publish stale data across a restart.                                                    | Durable attempt identity at every completion; startup recovery; single-process workspace ownership.                           |
| Purge did not fully clear local workspace (another session stayed authenticated; the display name remained).          | Purge deletes records, connections, sync state, sessions, OAuth states and preferences; session checks invalidate other tabs. |

## P1 — beta and engineering improvements

| Finding                                                  | Status                                                                |
| -------------------------------------------------------- | --------------------------------------------------------------------- |
| Lossless backup/restore absent                           | Fixed — versioned `WorkspaceBackup`, credentials excluded.            |
| Large-workspace polling (10,000 tasks → 5.6 MB/response) | Fixed — lightweight revision token polling.                           |
| Refresh reliability (sequential loop)                    | Improved — bounded per-provider loop.                                 |
| Import UX (preview bypassed)                             | Fixed — preview/confirmation step.                                    |
| Android build (NDK missing)                              | Open — toolchain.                                                     |
| Release dependency audit                                 | Fixed — hash-locked requirements.lock, pip-audit in CI, Vite upgrade. |
| Stale architecture reports                               | Fixed — removed; markdown + ADR are the source of truth.              |
| Windows single-click installer                           | Open — packaging.                                                     |
| Live account verification                                | Open — pending consenting accounts.                                   |
| Stale "Developer tools" error                            | Addressed via the MyCamu decision; automatic sign-in disabled.        |

## Milestone sequence

1. Fix P0 data integrity, export, deletion/privacy and sync ownership; update dependencies and stale documents.
2. Package a Windows personal beta with sample data.
3. Verify Google, Bennett and permitted Outlook modes with consenting accounts.
4. Confirm and implement a supported MyCamu/Bennett timetable source.
5. Expand to a small private pilot.

See [`../release-status.md`](../release-status.md) for the current status and
[`../architecture.md`](../architecture.md) for the architecture overview.
