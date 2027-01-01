# Daymark — release status

Last verified: 2027-01-02 · `main @ f2afff6b2565328dcbca234d9502dfc37bc8d947` (after PR #47 merge `f76fe8d` and PR #48 merge `f2afff6`; earlier baseline `main @ 4a9be0337dee97ac8bdb81e85c45e3cad259b2b8` preserved below)

This page tracks beta readiness. Completed code work is separated from work
that still needs provider access, a packaging decision, or physical hardware.
Open blockers are tracked in the linked GitHub issues. For the investigation
history behind these decisions, see the [research and audit history](research/README.md).
The phased plan is in the [recovery roadmap](roadmap.md).

## Latest verification (`main @ f2afff6b2565328dcbca234d9502dfc37bc8d947`, 2027-01-02)

| Check | Result |
| --- | --- |
| Mobile Flutter analysis (`flutter analyze --no-pub`) | **No issues found** (on integrated `main @ f2afff6`) |
| Mobile Flutter tests (`flutter test --no-pub`) | **10 passed** (after PR #47 `f76fe8d` and PR #48 `f2afff6` merged) |
| CI debug APK (`android-arm64`) | Built in CI using pinned Flutter `3.50.1`, JDK `21`, and NDK `28.2.13676358` |
| Local debug APKs (`android-arm64`, `android-x64`) | Built locally (Flutter `3.50.3`, NDK `28.2.13676358`); `android-x64` used for API 37 emulator verification |
| Android emulator (`Medium_Phone_API_37.0`, `x86_64`, API 37) | Application shell & native `uiautomator` accessibility-tree verified (`android-x64` debug APK; see [#2](https://github.com/Abhi-1808/daymark-planner/issues/2) and PR #48) |
| Android physical device & TalkBack speech | **Not tested** (no physical Android device connected) |
| Android release APK / store signing | **Not configured / unattempted** (tracked separately in [#39](https://github.com/Abhi-1808/daymark-planner/issues/39)) |

> **Prior verification baseline (`2027-01-02`, `main @ 4a9be0337dee97ac8bdb81e85c45e3cad259b2b8`, PR #46 merge, CI [`53215540559`](https://github.com/Abhi-1808/daymark-planner/actions/runs/53215540559)):** backend `138 passed`, frontend `14 passed`, Flutter `8 passed` (prior to PR #47 and PR #48), Vite 7.3.8 production build passed, Chromium browser smoke passed (incl. multi-week CSV/ICS UI lifecycle + server-restart persistence), dependency audits clean in CI.
>
> **Historical baseline (`2026-12-29`, branch `recover-connectors`):** backend `71 passed`, frontend `11 passed`, Vite 7.3.8 build passed, browser smoke passed, audits clean, local Android debug APK previously blocked by missing NDK `28.2.13676358` (since resolved locally and in CI).

No physical Android device has been tested yet. Real-account connector verification status is tracked in [live-provider-verification.md](live-provider-verification.md) and open issues [#1](https://github.com/Abhi-1808/daymark-planner/issues/1), [#16](https://github.com/Abhi-1808/daymark-planner/issues/16)–[#23](https://github.com/Abhi-1808/daymark-planner/issues/23).

## Completed backlog items

| # | Status | Work |
| --- | --- | --- |
| 1 | Done | Provider snapshot response validation preserves prior data on malformed or incomplete responses. |
| 2 | Done | File import preview and explicit merge/replace reconciliation are revision-bound and range-scoped. |
| 3 | Done | Purge removes workspace records, connections, sync state, sessions, OAuth state and preferences; protected tabs are invalidated. Purge is documented as logical deletion, not secure erase. |
| 4 | Done | Durable sync-attempt ownership prevents stale runs from overwriting newer snapshots. |
| 9 | Done | Web runtime, desktop runtime, and developer/test Python dependencies are hash-locked and audited in CI; frontend dependencies are audited in CI. |
| 10 | Done | Obsolete MyCamu architecture reports were removed; the ADR and architecture note are authoritative. |
| 11 | Done | Revision-token polling avoids repeatedly transferring full workspaces; status and authentication failures have explicit UI handling. |
| 12 | Done | Issue templates, tester guide and changelog are present. |

Repository governance, contributor guidance, CSV export formula escaping,
backup/restore, offline-cache protections and session-revocation handling are
also implemented.

## How a refresh reaches the calendar

The connector fetches a source snapshot, validates it before publishing, and
commits records, token updates, sync status and the revision together. Failed
or incomplete responses leave the previous snapshot available.

```mermaid
flowchart TD
    A[Scheduled or user-requested refresh] --> B[Provider connector]
    B --> C{Response complete and valid?}
    C -- No --> D[Save safe error; keep prior snapshot]
    C -- Yes --> E[Check durable sync-attempt ownership]
    E --> F{Attempt still owns source?}
    F -- No --> D
    F -- Yes --> G[Atomically publish records, token and status]
    G --> H[Advance workspace revision]
    H --> I[Browser sees revision change]
    I --> J[Fetch updated workspace]
    J --> K[Render current schedule]
    D --> L[Show connection status; retain previous schedule]
```

## Beta go/no-go path

The beta must advertise only integrations that have been verified for its
distribution target. MyCamu's automatic path is not a supported connector;
authorized file imports remain available.

```mermaid
flowchart TD
    A[Choose beta scope] --> B{Automatic MyCamu refresh promised?}
    B -- Yes --> C[Wait for approved API, ICS or M365 feed]
    C --> D[Verify completeness, changes and revocation live]
    B -- No --> E[Document authorized ICS/CSV and calendar fallbacks]
    D --> F{Windows installer ready?}
    E --> F
    F -- No --> G[No Windows installer distribution]
    F -- Yes --> H[Clean-profile install and upgrade checks]
    H --> I{Advertised provider live-verified?}
    I -- No --> J[Exclude or label provider unverified]
    I -- Yes --> K[Publish beta for verified platforms]
```

## Remaining work

| # | Priority | Status | Blocker / next step |
| --- | --- | --- | --- |
| 5 | P0 if automatic MyCamu is required | Blocked — [issue #3](https://github.com/Abhi-1808/daymark-planner/issues/3) | Obtain a provider-approved student API, personal ICS subscription, or confirmation of a complete M365 timetable. Do not bypass portal restrictions. Until then use authorized imports or confirmed calendar sources. |
| 6 | P1 | Not implemented — [issue #4](https://github.com/Abhi-1808/daymark-planner/issues/4) | Choose and build a Windows installer, bundle the app/runtime and publisher-owned public OAuth metadata, add CI packaging, and clean-profile install/uninstall tests. |
| 7 | P1 | Pending — [issue #1](https://github.com/Abhi-1808/daymark-planner/issues/1) | Verify Microsoft Graph, Google, Classic Outlook and Bennett behavior with consenting real accounts, including restart, refresh, account switch, cancellation and revocation. |
| 8 | P1 if Android is in scope | Partially verified (emulator only) — [issue #2](https://github.com/Abhi-1808/daymark-planner/issues/2) | CI builds the `android-arm64` debug APK with NDK `28.2.13676358`; `android-arm64` and `android-x64` debug APKs have been built locally (`android-x64` used for API 37 emulator verification). Physical-device verification, TalkBack speech, and connected-server Android flows remain open. Release signing/R8/ABI splits are tracked separately in [#39](https://github.com/Abhi-1808/daymark-planner/issues/39). |

## Beta release gates

- Decide whether the beta promises automatic MyCamu timetable refresh. If yes,
  do not release that claim until issue #3 is resolved and live-verified.
- Do not distribute a Windows installer until issue #4 has a clean-profile
  install test and release metadata is packaged without confidential secrets.
- Complete issue #1 for each provider advertised as beta-supported. Keep
  unverified integrations clearly identified as unverified.
- If an Android build is distributed, complete issue #2 on a physical device.
- Publish release notes, supported-platform/setup instructions, privacy and
  purge limitations, and a way for beta testers to report defects.

## Issue mapping

The original numbered backlog maps to current status as follows:

- Completed: 1–4, 9–12.
- Open GitHub issues: 5 → #3, 6 → #4, 7 → #1, 8 → #2.
