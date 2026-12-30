# Design research: four pillars

Study notes distilled from the planner-design reading guide, with what each
pillar means for Daymark. The guide is a reading map, not a set of mandates;
Daymark currently implements parts of pillars 1–3 and none of pillar 4.

## 1. UI & layout — sweep-line interval packing

Calendar grids detect overlapping intervals and compute side-by-side column
widths with a sweep-line algorithm (Sedgewick & Wayne), which is O(N log N)
rather than the naive pairwise O(N²).

**Daymark:** the calendar packs overlapping time blocks into columns; the
day/week view is the hot path when many classes or study blocks collide.
A sweep-line pass is the right complexity target as the number of events in a
day grows, and avoids visible collisions.

## 2. State & sync — local-first and CRDTs

- _Local-First Software_ (Kleppmann et al., 2019): primary state on-device
  removes spinner lag from interaction.
- _CRDTs_ (Shapiro et al., 2011): offline edits to tasks and blocks can merge
  deterministically without a lock server.

**Daymark:** already local-first — FastAPI + SQLite on the device, with a
lightweight revision-token poll. Daymark does not use CRDTs today; its
multi-session model relies on session revocation and optimistic revision
checks (`revision` hash). A CRDT/merge layer is a candidate only if
multi-device editing becomes a requirement (see the roadmap's mobile phase).

## 3. Calendar core — iCalendar / CalDAV / task extensions

- **RFC 5545** (iCalendar): the canonical schema for `VEVENT`, `VTODO`,
  `RRULE` recurrence, `EXDATE`/`RDATE` overrides and `VTIMEZONE` definitions.
- **RFC 4791** (CalDAV): XML-over-HTTP sync for iCloud / self-hosted calendars
  (CTag/ETag polling, `VFREEBUSY`).
- **RFC 10051**: task extensions to iCalendar.

**Daymark:** uses `icalendar` + `recurring_ical_events` for ICS import and
recurrence expansion, and normalizes provider payloads into Daymark records.
The RFC 5545 recurrence semantics (recurrence exceptions, DST-safe time zones)
are the part that most commonly causes drift; keeping ICS handling aligned
with RFC 5545 is the priority rather than adding CalDAV.

## 4. Psychology — motivation and time perception

- **Self-Determination Theory** (Ryan & Deci): gamification sustains engagement
  only when it supports autonomy, competence and relatedness; controlling or
  punitive points erode intrinsic motivation.
- **Habit automaticity** (Lally et al., 2010): a median ~66 days (range
  18–254); missing a single day does not derail formation.
- **Time perception in adult ADHD** (PMC): proportional visual timelines and
  active countdowns outperform plain text lists for time blindness.
- **Externalized time cues** and breaking large tasks into immediate next steps
  reduce initiation friction.

**Daymark:** the Today view already shows time left in the day and a
proportional timeline — the evidence-backed direction for the target user.
If Daymark adds reward mechanics, the studies argue for forgiving streaks
(a missed day is buffered), difficulty-weighted progress, and no punitive loss;
punitive or scarcity-driven loops are the documented burnout trap.

**Watch for:** over-justification (points displacing intrinsic interest),
complexity creep (tracking taking over the day), and the plateau problem
(flat rewards losing pull).

## Open-source references worth studying

- **Cal.com** — availability calculation, multi-calendar OAuth token
  management, timezone conversion, booking conflict resolution.
- **Habitica** — Habits/Dailies/To-Do modelling and a timezone-aware midnight
  cron engine for streaks.

Neither should be copied wholesale; both are useful patterns for the parts of
Daymark that overlap (multi-provider OAuth, conflict resolution, timezone
handling).

## Primary sources

Local-First Software (Kleppmann et al., 2019) · CRDTs (Shapiro et al., 2011) ·
RFC 5545 · RFC 4791 · RFC 10051 · Geometric Intersections (Sedgewick & Wayne) ·
Unified Calendar API Architecture Guide (Truto, 2026) · Real-Time Google
Calendar Integration (Nango, 2026) · SDT in behavior change apps (Ryan & Deci) ·
The Sustainability Paradox in Digital Behavior Change Interventions (JMIR, 2026) · Habit automaticity (Lally et al., 2010) · Time perception in adult ADHD
(PMC) · Cal.com · Habitica.

Full list with links: [bibliography](research/BIBLIOGRAPHY.md).
