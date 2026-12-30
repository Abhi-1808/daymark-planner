# Daymark recovery roadmap

Status: **investigation roadmap** (approved direction). Not yet an
implementation roadmap — each phase has an exit criterion and must earn the
next one.

## Principles

- Current Daymark remains the development foundation, but functional parity
  with the original app is not yet verified.
- Legacy Camu authentication stays disabled for production until reviewed.
  "Disabled", "insecure as implemented", and "impossible to implement
  securely" are three different claims; only the first two are established.
- Undocumented endpoints are not inherently unsafe, but they carry
  authorization, stability and maintenance risk.
- Database migration needs explicit field mapping and is deferred until the
  current architecture is stable.
- Test-file counts do not measure test quality; behavioral coverage and
  regression detection do.
- More modules do not automatically mean better architecture.
- Android CI passing only resolves the NDK blocker if it actually builds the
  APK with the required NDK. Physical device testing is still required.
- An independent Android app is a separate product decision.
- Both Git histories must be preserved.

## Product priority (subjective, to be validated)

| Capability                               | Priority |
| ---------------------------------------- | -------- |
| Automatic academic timetable integration | 5/5      |
| Reliable synchronization                 | 5/5      |
| Security and privacy                     | 5/5      |
| Academic planning                        | 4/5      |
| Easy installation                        | 4/5      |
| Independent Android                      | 3/5      |
| Internal code restructuring              | 2/5      |
| Further visual redesign                  | 1/5      |

Daymark's differentiator is reducing the inconvenience of fragmented academic
platforms. Timetable integration must not be displaced by architecture work or
mobile packaging.

## Phases

### 00 — Preserve and establish baseline

Preserve both Git histories, resolve the branch divergence safely, record
current CI results, and protect private files.

Known state (updated 2026-12-30): `origin/main` is at the PR #7 merge
(`3ebf5fd`); earlier the local `main` diverged at `fc6ff01` (origin at the PR #5
merge `4fad390`, ahead 1 / behind 24, common ancestor `8219810`), and a backup
branch `backup/recover-connectors-before-author-normalization` was preserved.
The research documentation branch `docs/research-foundations` descends from
`origin/main` (merge-base `d0ede5d`).

**Exit criterion:** both versions recoverable.

### 01 — Camu feasibility investigation

Inspect the legacy connector in four independent layers:

| Layer                  | Scope                                       | Assessment                             |
| ---------------------- | ------------------------------------------- | -------------------------------------- |
| 1 — Authentication     | Browser login, Microsoft OAuth, OTP         | Security and authorization review      |
| 2 — Session management | Token storage, expiry, renewal, logout      | Adapt to current encrypted storage     |
| 3 — Data retrieval     | Timetable requests and response handling    | Verify supported and authorized access |
| 4 — Data processing    | Parsing, normalization, duplicate detection | Strong candidate for selective reuse   |

Also investigate authorized integration methods (Camu/Bennett API, ICS
subscription, M365-published timetable). Security criteria for Layer 1:
portal terms, whether Microsoft SSO completes in a user-controlled browser,
what the portal detects, session lifetime/renewal, and the isolation/cleanup
requirements for any browser-based flow (remote debugging is a risk to assess,
not a categorical ban).

**Exit criterion:** documented feasibility decision.

### 02 — Functional regression audit

Compare user-facing workflows, API behavior and scheduling algorithms.
Adapt useful legacy tests.

**Exit criterion:** verified feature parity matrix.

### 03 — Integration recovery

Recover approved connector functionality and verify Google, Bennett LMS,
Outlook and Camu where supported.

**Exit criterion:** live-provider verification.

### 04 — Beta distribution

Windows installation, physical Android testing, onboarding, backup and
recovery.

**Exit criterion:** usable end-to-end release.

### 05 — Optional data migration

Explicit field mapping, dry run, record verification and rollback.

**Exit criterion:** verified data integrity.

### 06 — Mobile architecture decision

Compare hosted backend, offline-capable PWA and native offline against real
user requirements. A hosted backend changes the privacy model (student data on
a server), not just the deployment model.

**Exit criterion:** architecture decision record.

## Android architecture options (input to phase 06)

| Architecture                              | Development cost | Works without laptop | Offline   |
| ----------------------------------------- | ---------------- | -------------------- | --------- |
| Existing WebView + local server           | Low              | No                   | Limited   |
| WebView + hosted backend                  | Low–Medium       | Yes                  | Limited   |
| Offline-capable PWA + hosted backend      | Medium           | Yes                  | Partial   |
| Flutter + local SQLite + optional backend | High             | Yes                  | Extensive |
| Fully independent native app              | Very high        | Yes                  | Extensive |

## Architecture refactoring gate

Before refactoring, measure: functional duplication and coupling, provider
complexity, test coverage of critical workflows, difficulty of adding a
provider, error isolation between integrations, and maintainability of
authentication and synchronization. Refactor only to address demonstrated
engineering problems.

## Related

- [Research and audit history](research/README.md)
- [Release status and issue backlog](release-status.md)
- [Design research (UI, sync, calendar core, psychology)](calendar-sync-architecture.md)
- [Backend architecture survey (planners, reward loops, sync protocols)](backend-architecture-research.md)
- [MyCamu architecture map](camu-architecture.md) and
  [ADR 0001](adr/0001-mycamu-timetable-sync.md)
