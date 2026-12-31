# Live-provider verification runbook & Phase 01 connector qualification matrix

**Roadmap phases:**
- [Phase 01 — Camu feasibility investigation / connector qualification](roadmap.md#01--camu-feasibility-investigation) (tracks each connector systematically end-to-end across auth, session, retrieval, processing, and regression status).
- [Phase 03 — Integration recovery](roadmap.md#03--integration-recovery) (uses the completed live verification evidence as its exit criterion).

**Safety rule:** **Never record credentials, tokens, private ICS links, email subjects, or personal schedules in issues or PRs.** Record only pass/fail, counts, timestamps, and sanitized error messages.

## Preconditions

- Dedicated disposable workspace (`DAYMARK_DB` pointing to a fresh test file; never a student's real DB).
- Approved publisher OAuth app IDs (`microsoft-desktop-client.json` / `google-desktop-client.json` or env vars). No client secrets committed.
- MyCamu automatic sign-in remains disabled (HTTP `410`/`503`).

## Phase 01 Connector Qualification Matrix & Structured Backlog

| ID | Subsystem | Issue | Status | Synthetic Coverage | Live Verification | Measurable Acceptance Criteria |
| --- | --- | --- | --- | --- | --- | --- |
| `CON-01` | Microsoft Graph — Calendar | `#1` | Pending live | Verified (`PR #11`, `PR #14`: `Prefer` scoping, pagination, DST, all-day IST, falsy/dual cursor rejection) | **Unverified** | Consent, multi-page import, restart refresh, edit/delete reconciliation, and shared-calendar visibility confirmed on a consenting account. |
| `CON-02` | Microsoft Graph — To Do | `#1` | Pending live | Verified (`PR #11`, `PR #13`: date-only vs instant `dueDateTime`, unknown-zone fallback, HTML stripping, repeated-sync idempotency) | **Unverified** | Real `dueDateTime` encoding confirmed for UTC+ and UTC- user zones; HTML notes clean; completed/deleted tasks reconcile. |
| `CON-03` | Microsoft Graph — Mail headers | `#1` | Pending live | Verified (`PR #13`: single-finalization, rotated-token retention on `503`, `restore_sync_state()` timestamps, mid-flight disconnect/reconnect, `access.mail` UI gating) | **Unverified** | Button hidden without `Mail.ReadBasic`; fetching headers leaves Calendar/To Do `last_success`/counts unchanged; `401` retry works live. |
| `CON-04` | Classic Outlook (Windows COM) | `#1` | Pending live | Verified (`PR #11`, `PR #13`: worker unit doubles, `EntryID` guard, error allowlist, `local_token_key()` `PermissionError` isolation) | **Unverified** | Open Bennett profile connects on loopback; locale short-date Jet filter, recurring IDs, missing Tasks folder, and closed/offline retention pass on real Windows Outlook. |
| `CON-05` | Google Calendar & Tasks | `#1` | Pending live | Verified (`PR #14`: `google_sub` isolation, `403` quota non-renewal, `nextPageToken: ""` terminal vs malformed, `google_due_date()` strict parsing) | **Unverified** | Full/partial consent, scope downgrade warnings, account switch clearing, revocation → `needs_sign_in`, and multi-calendar pagination pass live. |
| `CON-06` | Bennett LMS (Moodle ICS) | `#1` | Pending live | Verified (`PR #14`: Playwright HTML fixtures, SSO `302` → `needs_sign_in`, BOM/HTML body sniffing, `2 MB` cap, malformed ICS retention) | **Unverified** | Live SSO capture & pasted URL persist encrypted (`feed:`), refresh after restart, reconcile cancellations, and pause on expired token. |
| `CON-07` | MyCamu (direct / browser) | `#3` | **Blocked** | Characterization only (`test_camu_characterization.py`; endpoints disabled at `410`/`503`) | **Blocked (no approved contract)** | Requires written provider-approved student API, personal ICS feed, or confirmed M365 timetable publication before any auth work. |
| `SEC-01` | Microsoft `(tid, oid)` reconnect identity | `#1` | Design review | Design only ([ADR 0002](adr/0002-microsoft-account-identity.md)) | **N/A (not implemented)** | Maintainer approves Option A vs B (JWKS RS256), `nonce` decision, and `openid profile` reduced-permission matrix before coding. |
| `PKG-01` | Windows ACL & Beta Installer | `#4` | Planned | Proposal + plan only ([installer-and-acl-plan.md](installer-and-acl-plan.md)) | **Unverified** | New `%LOCALAPPDATA%\Daymark` applies protected DACL; existing/shared/custom dirs are **never** auto-modified; clean-profile install/upgrade/uninstall pass. |

## Detailed Live Verification Scenarios

| Provider | Scenario | What to Verify | Critical Open Question |
| --- | --- | --- | --- |
| **Microsoft Graph — Calendar** | Consent, import, restart, modify 1 event, delete 1 event | All-day IST dates stay exact; recurring & cancelled instances handled; restart refreshes cleanly; deletions reconcile | Does Bennett tenant require admin approval? Is any timetable published as a shared calendar (`Calendars.Read.Shared`)? |
| **Microsoft To Do** | Calendar+Tasks **and** Tasks-only; due-today, HTML-body, completed, deleted tasks | No `Prefer` header sent to To Do; HTML body stripped cleanly; repeated sync does not drift dates or revision | **Confirm real `dueDateTime` encoding** for both UTC+ (`Asia/Kolkata`) and UTC- (`America/New_York`) user zones: UTC midnight vs mailbox-local midnight |
| **Microsoft Mail** (`DAYMARK_MICROSOFT_MAIL=1`) | Without `Mail.ReadBasic` → button hidden; with consent → fetch headers | Calendar/To Do `last_success`, `last_started`, `last_finished`, and counts do **not** change after mail fetch; `401` retry works | Does `mail` header display match expectations (`address` fallback to `name`)? |
| **Classic Outlook (Windows COM)** | Open Classic Outlook with Bennett profile; connect, refresh, close & retry, test missing Tasks folder | Loopback-only guard; Jet date filter works under local Windows regional settings; recurring instances get unique IDs; offline/closed error keeps prior data | Verify Windows locale short-date parsing and any Outlook Object Model Guard permission prompt |
| **Google Calendar & Tasks** | Full consent, calendar-only, tasks-only, switch accounts, revoke grant | `google_sub` mismatch clears prior rows; scope downgrade warns cleanly; revocation sets `needs_sign_in` and pauses polling | Confirm multi-calendar pagination and recurring event DST transitions on a real account |
| **Bennett LMS (Moodle ICS)** | Local browser capture & pasted URL; restart refresh; expired token | `authtoken` encrypted (`feed:`) and never returned by `/api/workspace`; expired SSO redirects set `needs_sign_in`; valid feed reconciles cancellations | Confirm live Moodle DOM selectors, SSO redirect target host, and real `content-type` header |

## Evidence Template (Per Qualification ID)

```text
Tracking ID / Provider / Mode:
Daymark commit:
OS / Browser / App version:
Consent scopes granted:
Initial import counts (events / tasks):
Restart refresh result & timestamp:
Edit / delete reconciliation:
Revocation / failure retention result:
Pass / Fail / Blocked & sanitized notes:
```
