# 2026-12-27 — Connection roadmap

This roadmap mapped the remaining work to reach Daymark's original goal:
sign in once and automatically import everything (timetable, calendar, tasks).

## Connection methods assessed

### Outlook, Google Calendar and Tasks — recommended approach

The installable app should use **publisher-registered public-client OAuth**:

| Integration      | Approach                       |
| ---------------- | ------------------------------ |
| Outlook Calendar | Microsoft public-client OAuth  |
| Microsoft To Do  | Same Microsoft connection      |
| Outlook Mail     | Optional read-only permission  |
| Google Calendar  | Google Desktop OAuth           |
| Google Tasks     | Same Google connection         |
| Classic Outlook  | Optional Windows-only fallback |

The developer registers the Microsoft and Google applications once. Students
install Daymark and sign in normally — they supply no API keys or client
secrets. This pattern is implemented (Microsoft public-client OAuth with PKCE;
Google Desktop OAuth).

### MyCamu — routes considered

| Method                                 | Feasibility                                  |
| -------------------------------------- | -------------------------------------------- |
| Bennett timetable through Outlook/M365 | High, if Bennett publishes it                |
| Personal timetable subscription (ICS)  | High, if Bennett offers one                  |
| Official Camu API with Microsoft SSO   | Promising, provider-approved access required |
| BU Student app integration             | Worth investigating                          |

Camu advertises institutional REST APIs and OAuth integration. Bennett's
specific student timetable contract remains unconfirmed. The BU Student app is
a possible lead but not yet examined.

## Decision

- The direct MyCamu password/OTP form and browser capture are disabled
  ([ADR 0001](../adr/0001-mycamu-timetable-sync.md)).
- Automatic MyCamu refresh needs a provider-approved API, an ICS subscription,
  or confirmation that the timetable is published to the student's Microsoft
  365 calendar.
- The Outlook/Google connections shipped. Independent of the calendar
  connection, Outlook/Google and tasks work today with the publisher-owned
  registration model.
