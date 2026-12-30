# Bibliography and research sources

Sources consulted across Daymark's research, design, audit and connection
investigation. Grouped by topic; each entry names where it informed a decision.

## 1. Design and planner research

Distilled in [design research](calendar-sync-architecture.md) and
[backend architecture research](backend-architecture-research.md), from two
reading briefs (the planner research reading guide and the planner backend
architecture brief).

### Calendars, sync and protocols

- **RFC 5545** — iCalendar (VEVENT, VTODO, RRULE, VTIMEZONE) ·
  https://datatracker.ietf.org/doc/html/rfc5545
- **RFC 4791** — CalDAV (XML sync, CTag/ETag, VFREEBUSY)
- **RFC 10051** — task extensions to iCalendar
- **Geometric Intersections / Sweep-Line Algorithm** — Princeton Algorithms,
  4th Edition (Sedgewick & Wayne). Basis for calendar overlap packing.
- *Every Calendar App You Use Is Built on This One Algorithm* — Medium.
- *Unified API for Google Calendar, Outlook, and Apple: The 2026 Architecture
  Guide* — Truto. Provider schema/auth/change-detection comparison.
- *How to Build a Real-Time Google Calendar API Integration* — Nango. Push
  channels, syncToken delta, 410 resync, polling safety net.
- **Local-First Software** — Kleppmann et al. (2019) ·
  https://www.inkandswitch.com/local-first/
- **CRDTs** — Shapiro et al. (2011).
- **Replicache** — client-side realtime sync framework ·
  https://replicache.dev
- **Local-First Software** — PowerSync docs ·
  https://www.powersync.com
- **Local-First Sync Alternatives** — ElectricSQL ·
  https://electric-sql.com
- **Cal.com** — open-source scheduling infrastructure ·
  https://github.com/calcom/cal.com

### Psychology, motivation and time perception

- **Self-Determination Theory** — Ryan & Deci. Autonomy, competence,
  relatedness; over-justification.
- *Behavior Change Apps & Self-Determination Theory* — Taylor & Francis.
- *The Sustainability Paradox in Digital Behavior Change Interventions* —
  JMIR (2026).
- *Gamified Habit Formation: 5 Mechanics, 3 Traps* — Goals and Progress.
- **Habit automaticity** — Lally et al. (2010), ~66-day median.
- *Time Perception in Adult ADHD: Findings from a Decade — A Review* — PMC.
- *Strategies for Coping with Time-Related and Productivity Challenges* — PMC.
- **Habitica** — open-source RPG habit tracker ·
  https://github.com/HabitRPG/habitica
- **Guidance for Blacksmiths** — Habitica Wiki (architecture; midnight cron).

### Product comparisons

- *Gamified To-Do List Apps for ADHD, Compared (2026)* — AFFiNE.
- *Best Daily Planner Apps for 2026* — Tool Finder.
- Sunsama · Akiflow · Tiimo · Finch · Goblin Tools — planner category
  examples.

## 2. Provider and platform documentation

Used in [setup](../docs/setup.md) and the connection work.

- **Google OAuth** — desktop/native app flow ·
  https://developers.google.com/identity/protocols/oauth2/native-app
- **Google OAuth** — web-server flow ·
  https://developers.google.com/identity/protocols/oauth2/web-server
- **Google OAuth** — surface-specific scopes ·
  https://developers.google.com/identity/protocols/oauth2/scopes
- **Google** — sensitive scope verification ·
  https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification
- **Google Calendar** — API error guide (403 `rateLimitExceeded`, backoff) ·
  https://developers.google.com/workspace/calendar/api/guides/errors
- **Microsoft Entra** — desktop app registration ·
  https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-app-configuration
- **Microsoft Entra** — localhost redirect URI rules ·
  https://learn.microsoft.com/en-us/entra/identity-platform/reply-url
- **Microsoft Entra** — authorization code flow ·
  https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow
- **Microsoft Entra** — consent types ·
  https://learn.microsoft.com/en-us/entra/identity-platform/consent-types-developer
- **Microsoft Graph** — list calendarView ·
  https://learn.microsoft.com/en-us/graph/api/user-list-calendarview
- **Microsoft Graph** — list To Do tasks ·
  https://learn.microsoft.com/en-us/graph/api/todotasklist-list-tasks
- **Microsoft Graph** — list mail messages ·
  https://learn.microsoft.com/en-us/graph/api/mailfolder-list-messages
- **Microsoft Graph** — shared calendars ·
  https://learn.microsoft.com/en-us/graph/outlook-get-shared-events-calendars
- **Microsoft Support** — Classic Outlook vs New Outlook ·
  https://support.microsoft.com/en-us/outlook/getstarted/feature-comparison-between-new-outlook-and-classic-outlook

## 3. Campus portals (MyCamu, Bennett LMS)

Used in [MyCamu architecture](camu-architecture.md) and
[ADR 0001](adr/0001-mycamu-timetable-sync.md).

- **Camu** — interfacing capabilities (REST APIs, Microsoft AD, OAuth 2.0) ·
  https://camudigitalcampus.com/camu-interfacing-capabilities/
- **Camu** — product technology ·
  https://camudigitalcampus.com/product-technology/
- **Camu** — student self-support ·
  https://camudigitalcampus.com/camu-self-support/
- **camu.in** — public portal (read-only front-end bundle inspection) ·
  https://camu.in/
- **Bennett LMS** — Moodle calendar export ·
  https://lms.bennett.edu.in/calendar/export.php
- **Moodle** — using Calendar / calendar export ·
  https://docs.moodle.org/en/Using_Calendar#Calendar_export

## 4. Infrastructure and tooling

- **Tailscale Serve** — private HTTPS proxy ·
  https://tailscale.com/kb/1242/tailscale-serve
- **Android** — port forwarding ·
  https://developer.android.com/develop/ui/views/layout/webapps/access-local-server
- **Vite advisory (GHSA-p4f5-76q4-ffq7)** —
  https://github.com/advisories/GHSA-p4f5-76q4-ffq7
- **esbuild advisory (GHSA-g7r4-m6w7-qqqr)** —
  https://github.com/advisories/GHSA-g7r4-m6w7-qqqr
- **Carlito** font — https://github.com/googlefonts/carlito

## 5. Audit and review history

The findings above were reproduced and recorded in the
[research and audit history](research/README.md):

- 2026-12-23 · 2026-12-24 — sync and import audits
- 2026-12-25 — sync review (eight failures) and recovery audit
- 2026-12-26 — MyCamu sign-in and refresh review
- 2026-12-27 — connection roadmap
- 2026-12-29 — beta readiness audit

Detailed working notes and diagnostic scripts remain outside the repository
with the developer's review folders.
