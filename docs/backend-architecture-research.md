# Backend architecture survey: planners and calendar sync

Distilled from the planner-design backend-architecture brief. It compares
existing planners, summarizes a behavioral reward loop, and maps the three
major calendar sync protocols. Daymark's position relative to each section is
noted so the material stays actionable.

## Planner categories

Existing planning software splits into two philosophies:

| Category                          | Examples                             | Core loop                                                                                      |
| --------------------------------- | ------------------------------------ | ---------------------------------------------------------------------------------------------- |
| Calendar-first orchestrator       | Sunsama, Akiflow, Motion             | Aggregate tasks from many tools onto one time-blocked grid                                     |
| Neurodivergent / dopamine planner | Habitica, Finch, Tiimo, Goblin Tools | Reduce executive dysfunction and time blindness with micro-feedback and low-friction breakdown |

Common UI layers that reduce cognitive load before asking for sustained
effort:

1. **Frictionless capture & breakdown** — command bars and step-splitters;
   tasks enter a staging inbox before hitting the calendar.
2. **Visual timeboxing canvas** — a proportional vertical timeline makes
   capacity limits and time blindness concrete.
3. **Single-task focus mode** — hide the backlog once a block starts; countdown
   timers and progress rings anchor attention.
4. **Immediate micro-feedback** — inject instant competence signals because
   real-world habits pay off weeks later.

**Daymark:** implements (1) via quick-add, (2) via the proportional Today
timeline, and part of (3). It has no (4) reward loop — see the psychology
notes in [design research](calendar-sync-architecture.md).

## Behavioral reward loop — what the research warns against

Naive gamification fails through three traps:

- **Overjustification effect** — points replace intrinsic interest.
- **Complexity creep** — tracking takes over the day.
- **Plateau problem** — flat rewards lose pull.

Documented mitigations: difficulty-weighted XP (e.g. 5/10/15/25 by
difficulty), a resilient streak that preserves progress on "lazy days" via a
short fallback, and variable bonuses introduced only after the habit is
established (~Day 40). Habit automaticity has a median of ~66 days (18–254
range), so a milestone near Day 50–66 reinforces users before the median.

**Daymark:** no XP/streak system today. If one is added, the evidence argues
for forgiving streaks and difficulty weighting, not punitive loss.

## Calendar sync protocols

The three major providers use incompatible schemas, auth flows and
change-detection protocols:

| Concern          | Google Calendar                               | Microsoft Graph                                          | Apple / CalDAV                             |
| ---------------- | --------------------------------------------- | -------------------------------------------------------- | ------------------------------------------ |
| Transport        | REST / JSON                                   | REST / JSON                                              | XML over HTTP (RFC 4791)                   |
| Auth             | OAuth 2.0 (Google Identity)                   | OAuth 2.0 (Entra ID)                                     | App-specific password / Sign in with Apple |
| Event shape      | Flat JSON (`start.dateTime` + `timeZone`)     | Nested JSON (`start.dateTime` + `originalStartTimeZone`) | `VEVENT` block (RFC 5545)                  |
| Recurrence       | Partial RRULE subset + `recurringEventId`     | Nested `recurrence.pattern` + range                      | Inline RRULE, EXDATE, RDATE                |
| Change detection | Push watch channels (7-day max) + `syncToken` | Graph subscriptions + delta links                        | Polling via CTag / ETag                    |
| Free/busy        | `freebusy.query`                              | `getSchedule` (6-min granularity)                        | `VFREEBUSY` report                         |

### Two-part real-time sync (Google example)

Google's `events/watch` push notifications carry headers only (no event
payload) and drop a small percentage of messages. A production integration
pairs webhooks with `syncToken` incremental delta pulls, automated 7-day
channel renewal, `410 Gone` full-resync recovery, and an hourly polling safety
net (Nango, 2026).

### Recurrence and DST drift

Custom integrations break most often on recurring series. Backends normalize
provider payloads into RFC 5545 RRULE strings while preserving per-event IANA
time zones (`VTIMEZONE` or `originalStartTimeZone`) so daylight-saving
transitions do not shift meetings by an hour (Truto, 2026).

### Local-first and cron workers

To keep drag-and-drop time-blocking instant, apps adopt local-first sync
engines (Replicache, PowerSync, ElectricSQL) backed by SQLite/PGLite.
Gamification backends run timezone-aware midnight cron jobs to tally missed
dailies, update streaks and dispatch reminders (Habitica).

## Daymark's position

| Area            | Current implementation                              | Gap / decision                                                               |
| --------------- | --------------------------------------------------- | ---------------------------------------------------------------------------- |
| Storage         | SQLite, local-first, on-device                      | Matches the local-first ideal; no CRDT/merge layer                           |
| Google          | OAuth 2.0, REST JSON, incremental reads             | No push watch channels or syncToken delta yet — polled sync                  |
| Microsoft Graph | OAuth 2.0 (public client + confidential), REST JSON | Reads calendarView/todo; no delta links or subscriptions                     |
| ICS / CalDAV    | ICS import with recurrence expansion                | No CalDAV; RFC 5545 alignment is the priority                                |
| Real-time sync  | Periodic refresh + revision-token poll              | Push/delta is a future improvement, not required for a single-user local app |
| Reward loop     | None                                                | Optional; the research warns against punitive loops                          |

### Enterprise / privacy note

The brief's guidance: if serving enterprise customers, default to a
pass-through calendar proxy over shadow storage — adding a local cache later is
easy, but removing replicated PII from a SOC 2 or HIPAA audit is not.
Daymark is local-first and does not operate a central server, so this trade-off
only becomes relevant if a hosted backend is chosen (see the roadmap's mobile
architecture phase).

## Primary sources

Gamified to-do apps for ADHD compared (AFFiNE, 2026) · Unified API for Google
Calendar, Outlook and Apple: The 2026 Architecture Guide (Truto) · How to Build
a Real-Time Google Calendar API Integration (Nango) · Gamified Habit Formation:
5 Mechanics, 3 Traps (Goals and Progress) · Best Daily Planner Apps for 2026
(Tool Finder) · Sunsama · Akiflow · Tiimo · Habitica · Finch · Goblin Tools ·
Replicache · Local-First Software (PowerSync) · Local-First Sync Alternatives
(ElectricSQL).

Full list with links: [bibliography](research/BIBLIOGRAPHY.md).
