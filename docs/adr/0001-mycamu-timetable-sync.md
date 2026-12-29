# ADR 0001 · MyCamu timetable sync

**Status** Superseded, 26 December 2026

The experimental browser-session connection described below is disabled. Use normal MyCamu sign-in followed by an authorized ICS/CSV import, or configure `DAYMARK_CAMU_FILE`, until a supported integration is confirmed. See [Daymark setup](../setup.md#bennett-lms-and-mycamu).

## Context

Daymark is a single-user local planner. Students can open MyCamu from onboarding, sign in at the school portal, and import an authorized CSV or ICS timetable. An installation can follow a local timetable file through `DAYMARK_CAMU_FILE`. The file is the source for refreshes, so students or their institution supply an updated copy when the timetable changes. [Daymark setup](../setup.md#bennett-lms-and-mycamu)

Camu documents integration capabilities for institutions, including REST APIs and OAuth 2.0. Its public product pages describe these capabilities at a platform level. Bennett’s availability of an approved, student-scoped timetable API or feed remains unverified. The web client’s implementation details leave questions about supported authentication, session expiry, tenant configuration, and timetable response changes. [Camu product technology](https://camudigitalcampus.com/product-technology/) · [Camu interfacing capabilities](https://camudigitalcampus.com/camu-interfacing-capabilities/)

The architecture notes identify a weekly timetable view and separate timetable reports in the web client. They describe per-day lesson slots with course codes, subjects, times, and room or faculty details. A report is worth checking as a source for file import. Its download format, access for Bennett students, and availability of stable lesson identifiers still need confirmation. The notes come from static client inspection, so treat the response shape as provisional until an authorized sample is available. [MyCamu timetable findings](../camu-architecture.md#3-timetable-endpoints-the-ones-that-matter-for-import)

## Decision

Keep guided file import and optional local-file refresh as a fallback. Also provide an opt-in, user-initiated sign-in in a temporary local browser. Daymark reads only the signed-in student's timetable through the observed read-only MyCamu endpoints, encrypts the session with the local token key, and refreshes four consecutive weeks. The workflow does not collect the student's password or automate MFA. It remains local-only until the provider's supported integration contract is confirmed.

The existing Bennett integration continues to use the user's Moodle-generated calendar subscription link, stored encrypted and refreshed on the normal sync schedule. Do not treat either school workflow as vendor-approved until its supported contract is confirmed.

## Conditions for automatic refresh

- Confirm the approved export or API contract, the account and term boundaries, and the supported authorization flow. Obtain a redacted timetable or report sample that covers changes and cancellations before treating the observed MyCamu endpoint as a stable production contract.
- Map the course code, subject, start and end, and room to Daymark events. Confirm how dates, the institution’s time zone, and stable lesson identifiers are represented before defining the mapping.
- Match replacement to the data’s coverage. Daymark currently replaces records across a whole source, so use that operation for a validated full snapshot. A weekly response can update only its confirmed week, or a refresh can collect and validate all required weeks before replacing the full snapshot. Preserve the previous timetable when a refresh fails and show the last successful import in Settings. [Current snapshot replacement](../../backend/store.py)
- Verify first import, repeat refresh, rescheduled and canceled classes, retention of other weeks after a refresh, term and time-zone boundaries, revoked access, persistence after restart, and recovery after a failed refresh with a consenting account. Keep file upload available for students whose institutions provide timetable files.
