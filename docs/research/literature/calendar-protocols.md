# Literature review: calendar protocols and data standards

## Research problem

Bring a timetable, deadlines and personal events in from heterogeneous
providers into one consistent, validated record model — correctly handling
recurrence, time zones and provider differences.

## Standards

- **RFC 5545 (iCalendar)** — the data model: `VEVENT`, `VTODO`, `RRULE`,
  `EXDATE`/`RDATE`, `VTIMEZONE`.
- **RFC 4791 (CalDAV)** — XML-over-HTTP sync; CTag/ETag polling, `VFREEBUSY`.
- **RFC 10051 (Task Extensions to iCalendar, Oct 2026)** — updates RFC 5545;
  adds `VTODO` scheduling, `VSTATUS`, and `ESTIMATED-DURATION`.
- **OAuth 2.0 (RFC 6749) + PKCE (RFC 7636)** — authorization for provider APIs.

## Provider differences (from industry research)

| Concern          | Google                          | Microsoft Graph            | CalDAV                    |
| ---------------- | ------------------------------- | -------------------------- | ------------------------- |
| Transport        | REST/JSON                       | REST/JSON                  | XML/HTTP                  |
| Event shape      | flat JSON                       | nested JSON                | VEVENT                    |
| Recurrence       | RRULE subset + recurringEventId | recurrence.pattern + range | inline RRULE/EXDATE/RDATE |
| Change detection | watch + syncToken               | subscriptions + delta      | CTag/ETag                 |

_Sources: Truto, Nango — industry articles, indicative not peer-reviewed._

## Key findings

- **Recurrence/DST drift** is the most common failure in custom integrations;
  preserving the provider's original time zone (`originalStartTimeZone` /
  `VTIMEZONE`) avoids an hour shift across DST.
- **Incremental sync** (Google `syncToken`, Graph delta) with 410/Gone full
  resync and a periodic polling safety net is the robust pattern (Nango).

## Contrasting approaches

| Approach | Standard | Sync model | Daymark |
| --- | --- | --- | --- |
| iCalendar file (ICS) | RFC 5545 (+ RFC 10051) | import/snapshot | **used** (ICS import, Bennett feed) |
| Provider REST APIs | OAuth 2.0 + vendor JSON | polled or push | **used** (Google, Microsoft Graph) |
| CalDAV | RFC 4791 | CTag/ETag polling | not used |
| Push watch + delta | provider-specific | push + syncToken/delta | not used (polled only) |

## Limitations of the evidence

- Provider differences come from **industry articles** (Truto, Nango), not
  peer-reviewed research; they are indicative and change over time.
- The RFCs define data formats and sync semantics, not a specific vendor's
  implementation quirks; live verification is still required per provider.

## Alternative approaches considered

- **CalDAV (RFC 4791)** — deferred; ICS import covers the file need.
- **Push watch / delta sync** — deferred; polling suffices for a single-user
  local app and delta links add complexity.
- **RFC 10051 task duration fields** — research-informed proposal, not yet
  adopted.

## Relevance to Daymark

- Daymark imports ICS with recurrence expansion and normalizes Google/Graph
  payloads into `Record` (event/task).
- Daymark does **not** implement CalDAV, push watch channels, or delta sync —
  it polls on a schedule. That is adequate for a single-user local app but is a
  known limitation.

## Existing implementation

| Function                                                                | File                   |
| ----------------------------------------------------------------------- | ---------------------- |
| `parse_ics()` (RFC 5545 + recurrence)                                   | `backend/transfer.py`  |
| `google_events()`, `google_tasks()`, `microsoft()`, `microsoft_tasks()` | `backend/providers.py` |
| `graph_time()` (time zone handling)                                     | `backend/providers.py` |

## Open questions

- Should Daymark adopt `RFC 10051` task fields (estimated duration) for planned
  vs. estimated work?
- Is delta sync worth the added complexity once timetables auto-refresh?
- How do the providers differ on cancelled/rescheduled occurrences in practice
  (validated live per provider, see [`../engineering/`](../engineering/README.md))?
