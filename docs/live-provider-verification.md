# Live-provider verification runbook (Issue #1)

**Roadmap phase:** [Phase 03 — Integration recovery](roadmap.md#03--integration-recovery) (defines the **live-provider verification** exit criterion; pairs with [ADR 0002](adr/0002-microsoft-account-identity.md) for Microsoft reconnect checks).

**Purpose:** Repeatable, consent-only checklist for Engineer 1 when verifying Daymark against real provider accounts. **Never record credentials, tokens, private ICS links, email subjects, or personal schedules in issues or PRs.** Record only pass/fail, counts, timestamps, and sanitized error messages.

## Preconditions

- Dedicated disposable workspace (`DAYMARK_DB` pointing to a fresh test file; never a student's real DB).
- Approved publisher OAuth app IDs (`microsoft-desktop-client.json` / `google-desktop-client.json` or env vars). No client secrets committed.
- Confirm MyCamu automatic sign-in remains disabled (HTTP `410`/`503`).

## Verification Matrix

| Provider | Scenario | What to Verify | Critical Open Question |
| --- | --- | --- | --- |
| **Microsoft Graph — Calendar** | Consent, import, restart, modify 1 event, delete 1 event | All-day IST dates stay exact; recurring & cancelled instances handled; restart refreshes cleanly; deletions reconcile | Does Bennett tenant require admin approval? Is any timetable published as a shared calendar (`Calendars.Read.Shared`)? |
| **Microsoft To Do** | Calendar+Tasks **and** Tasks-only; create due-today task, HTML-body task, completed task, deleted task | No `Prefer` header sent to To Do; HTML body stripped cleanly; repeated sync does not drift dates or revision | **Confirm real `dueDateTime` encoding** for both UTC+ (`Asia/Kolkata`) and UTC- (`America/New_York`) user zones: UTC midnight vs mailbox-local midnight |
| **Microsoft Mail** (`DAYMARK_MICROSOFT_MAIL=1`) | Without `Mail.ReadBasic` → button hidden; with consent → fetch headers | Calendar/To Do `last_success`, `last_started`, `last_finished`, and counts do **not** change after mail fetch; `401` retry works | Does `mail` header display match expectations (`address` fallback to `name`)? |
| **Classic Outlook (Windows COM)** | Open Classic Outlook with Bennett profile; connect, refresh, close & retry, test missing Tasks folder | Loopback-only guard; Jet date filter works under local Windows regional settings; recurring instances get unique IDs; offline/closed error keeps prior data | Verify Windows locale short-date parsing and any Outlook Object Model Guard permission prompt |
| **Google Calendar & Tasks** | Full consent, calendar-only, tasks-only, switch accounts, revoke grant | `google_sub` mismatch clears prior rows; scope downgrade warns cleanly; revocation sets `needs_sign_in` and pauses polling | Confirm multi-calendar pagination and recurring event DST transitions on a real account |
| **Bennett LMS (Moodle ICS)** | Local browser capture & pasted URL; restart refresh; expired token | `authtoken` encrypted (`feed:`) and never returned by `/api/workspace`; expired SSO redirects set `needs_sign_in`; valid feed reconciles cancellations | Confirm live Moodle DOM selectors, SSO redirect target host, and real `content-type` header |

## Evidence Template (Per Provider)

```text
Provider / Mode:
Daymark commit:
OS / Browser / App version:
Consent scopes granted:
Initial import counts (events / tasks):
Restart refresh result & timestamp:
Edit / delete reconciliation:
Revocation / failure retention result:
Pass / Fail & sanitized notes:
```
