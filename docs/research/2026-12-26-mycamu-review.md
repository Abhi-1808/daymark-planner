# 2026-12-26 — MyCamu sign-in and refresh review

Reviewed the `recover-connectors` branch working tree on `fc6ff01`.

## Decision

Temporarily disable the experimental MyCamu browser capture, provide a normal
browser link to Bennett's portal and the existing timetable import, and seek a
supported institution-approved timetable integration for automatic refresh.

The reported "Developer tools not allowed" portal behaviour was not reproduced
with a real student account. The Playwright browser flow depends on automated
browser control; closing a DevTools panel cannot remove that dependency.

## Published integration evidence

- Camu advertises institutional REST API integrations, Microsoft AD
  authentication and OAuth 2.0.
- No publicly documented Bennett student timetable scope, third-party callback
  registration or confirmed personal timetable feed was found.
- A Microsoft access token authorizes Microsoft Graph resources only; it does
  not establish Camu authorization.

## Three reproduced defects (fixed)

| Severity | Reproduction                                                                                                                                                                                   | Correction                                                                                                                                                                 |
| -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| High     | OTP start returned 200, verify returned 500, zero timetable fetches and the sync state stayed running — the route passed `True` as a session payload.                                          | The completion function owns installing the validated payload; the attempt guard covers completion failures. Tested with a real local store and mocked upstream responses. |
| High     | A failed timetable request during reconnect returned 422 but replaced the previously stored connection (the new session was installed before fetching).                                        | Verify the candidate and first refresh before replacing the old connection; commit connection, records and status together.                                                |
| High     | An incomplete four-week refresh returned HTTP 200 and success while deleting a previously saved class — a mocked weekly response with a null group was treated as an authoritative empty week. | Distinguish verified empty weeks from incomplete responses; validate coverage before pruning.                                                                              |

## Result

Automatic MyCamu sign-in was disabled in the HTTP routes and UI. Authorized
ICS/CSV import and the school Outlook path remain. The decision is recorded in
[ADR 0001](../adr/0001-mycamu-timetable-sync.md) and
[`../camu-architecture.md`](../camu-architecture.md).
