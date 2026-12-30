# Annotated bibliography

Every source consulted in Daymark's research, grouped by domain. Each entry
names its **evidence class** (see
[RESEARCH-METHODOLOGY.md](RESEARCH-METHODOLOGY.md#evidence-classification))
and its **relevance to Daymark**.

Verification: peer-reviewed DOIs, RFC numbers and official documentation
links below were checked against their publisher/registry. Sources that could
not be verified are flagged. Industry articles and product pages are marked as
such and are **not** presented as equivalent to peer-reviewed evidence.

Machine-readable citations: [`references.bib`](references.bib).

---

## 1. Scheduling and optimization algorithms

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| A1 | Sedgewick, R. & Wayne, K. *Algorithms, 4th ed.* — Geometric Intersections (sweep-line) | Textbook | O(n log n) interval overlap/column assignment; proposed for calendar layout |
| A2 | *Every Calendar App You Use Is Built on This One Algorithm* — Medium | Industry article | Secondary explanation of sweep-line calendar layout |

## 2. Calendar protocols and data standards

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| C1 | **RFC 5545** — Internet Calendaring and Scheduling Core Object Specification (iCalendar) · https://datatracker.ietf.org/doc/html/rfc5545 | Standard | VEVENT/VTODO, RRULE, EXDATE, VTIMEZONE — Daymark ICS import |
| C2 | **RFC 4791** — Calendaring Extensions to WebDAV (CalDAV) · https://datatracker.ietf.org/doc/html/rfc4791 | Standard | CTag/ETag sync, VFREEBUSY; not implemented (ICS only) |
| C3 | **RFC 10051** — Task Extensions to iCalendar (Apthorp & Douglass, Oct 2026; updates RFC 5545) · https://www.rfc-editor.org/rfc/rfc10051.html | Standard | VTODO extensions, ESTIMATED-DURATION; **verified**; relevant to task time-planning |
| C4 | Truto. *Unified API for Google Calendar, Outlook, and Apple: The 2026 Architecture Guide* | Industry article | Provider schema/auth/change-detection comparison |
| C5 | Nango. *How to Build a Real-Time Google Calendar API Integration* | Industry article | Push channels, syncToken delta, 410 resync, polling safety net |
| C6 | OAuth 2.0 — RFC 6749 / RFC 7636 (PKCE) · https://datatracker.ietf.org/doc/html/rfc7636 | Standard | Authorization code + PKCE; Daymark OAuth flows |

## 3. Distributed systems and local-first software

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| D1 | Kleppmann, M. et al. (2019). *Local-First Software: You Own Your Data, in spite of the Cloud.* Ink & Switch. · https://www.inkandswitch.com/local-first/ | Industry research | On-device primary state; Daymark's SQLite local-first design |
| D2 | Shapiro, M., Preguiça, N., Baquero, C., Zawirski, M. (2011). *Conflict-free Replicated Data Types.* SSS 2011. DOI: [10.1007/978-3-642-24550-3_29](https://doi.org/10.1007/978-3-642-24550-3_29) | Peer-reviewed (verified) | Concurrent merge without a lock server; proposed, not implemented |
| D3 | Replicache — client-side realtime sync · https://replicache.dev | Product docs | Local-first sync engine reference |
| D4 | PowerSync — Local-First Software docs · https://www.powersync.com | Product docs | SQLite-backed sync reference |
| D5 | ElectricSQL — Local-First Sync Alternatives · https://electric-sql.com | Product docs | Local-first sync reference |

## 4. Learning science and academic planning

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| L1 | Dunlosky, J., Rawson, K. A., Marsh, E. J., Nathan, M. J., Willingham, D. T. (2013). *Improving Students' Learning With Effective Learning Techniques.* Psychological Science in the Public Interest, 14(1), 4–58. DOI: [10.1177/1529100612453266](https://doi.org/10.1177/1529100612453266) | Peer-reviewed (verified) | Distributed practice as high-utility technique; Daymark's optional multi-day spreading |

## 5. Behavioral psychology and motivation

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| B1 | Ryan, R. M. & Deci, E. L. (2000). *Self-determination theory and the facilitation of intrinsic motivation, social development, and well-being.* American Psychologist, 55(1), 68–78. DOI: [10.1037/0003-066X.55.1.68](https://doi.org/10.1037/0003-066X.55.1.68) | Peer-reviewed (verified) | Autonomy/competence/relatedness; basis for motivation design |
| B2 | *Behavior Change Apps & Self-Determination Theory* — Taylor & Francis | Peer-reviewed (not fully verified) | SDT applied to behavior-change apps |
| B3 | *The Sustainability Paradox in Digital Behavior Change Interventions* — JMIR (2026) | Peer-reviewed (not fully verified) | Long-term engagement/sustainability concerns |
| B4 | *Time Perception in Adult ADHD: Findings from a Decade — A Review* — PMC | Peer-reviewed review | Proportional visual timelines, countdowns for time blindness |
| B5 | *Strategies for Coping with Time-Related and Productivity Challenges* — PMC | Peer-reviewed | Externalized time cues |

## 6. Gamification and habit formation

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| G1 | Lally, P., van Jaarsveld, C. H. M., Potts, H. W. W., Wardle, J. (2010). *How are habits formed: Modelling habit formation in the real world.* European Journal of Social Psychology, 40(6), 998–1009. DOI: [10.1002/ejsp.674](https://doi.org/10.1002/ejsp.674) | Peer-reviewed (verified) | Median ~66 days (18–254); missing one day did not derail formation |
| G2 | Sailer, M., Hense, J. U., Mayr, S. K., Mandl, H. (2017). *How gamification motivates.* Computers in Human Behavior, 69, 371–380. DOI: [10.1016/j.chb.2016.12.033](https://doi.org/10.1016/j.chb.2016.12.033) | Peer-reviewed (verified) | Specific game elements and need satisfaction |
| G3 | *Gamified Habit Formation: 5 Mechanics, 3 Traps* — Goals and Progress | Industry article | Over-justification, complexity creep, plateau traps |
| G4 | Habitica — open-source habit tracker · https://github.com/HabitRPG/habitica | Open-source | Timezone-aware midnight cron for streaks |

## 7. Human-computer interaction and accessibility

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| H1 | **WCAG 2.2** (W3C) — §2.1.1, §2.4.7, §2.4.11 · https://www.w3.org/TR/WCAG22/ | Standard | Keyboard operation, focus visible, target size |
| H2 | *Gamified To-Do List Apps for ADHD, Compared (2026)* — AFFiNE | Industry article | Planner category comparison |
| H3 | GOV.UK Service Manual — *User research in beta* / *Measuring success* | Official guidance | Public-sector UX research method |

## 8. Security, authentication and privacy

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| S1 | OAuth 2.0 Security Best Current Practice (RFC 9700) / PKCE RFC 7636 | Standard | OAuth hardening; Daymark PKCE flows |
| S2 | Microsoft Entra — authorization code flow, redirect URI, consent types | Official docs | Microsoft public-client + confidential OAuth |
| S3 | Google OAuth 2.0 — native app / web server / scopes / verification | Official docs | Google Desktop OAuth, account-swap subject check |

## 9. Software testing and empirical evaluation

| # | Source | Class | Relevance |
| --- | --- | --- | --- |
| E1 | SQLite Backup API · https://sqlite.org/backup.html | Official docs | Backup/restore mechanism |
| E2 | GOV.UK — *Measuring the success of your service* | Official guidance | Pilot success measures |
| E3 | IEEE Professional Communication Society — *Write Effective Reports* | Official guidance | Report/method structure |

## 10. Competitive and industry research

| # | Product | Class | Documented capability |
| --- | --- | --- | --- |
| P1 | Google Calendar & Tasks | Product docs | Tasks with start time, duration, deadlines |
| P2 | MyStudyLife | Product docs | Student timetable sync, homework, revision planning |
| P3 | Notion Calendar | Product docs | Calendar view of Notion databases |
| P4 | Motion | Product docs | Auto-scheduling by deadline, priority, duration |
| P5 | Sunsama | Product docs | Mindful timeboxing |
| P6 | Akiflow | Product docs | Task aggregation / time-blocking |
| P7 | Tiimo | Product docs | Visual planner for neurotypes |
| P8 | Habitica | Product docs | Gamification / RPG habit tracker |
| P9 | Finch | Product docs | Self-care pet / positive reinforcement |
| P10 | Goblin Tools | Product docs | AI task breakdown |
| P11 | Cal.com | Open-source | Scheduling infrastructure |
| P12 | Mind the Bump — Ministry of Education AISHE 2022–23 (PIB) | Government | Higher-education enrolment context |

## Internal project sources

| ID | Source | Class |
| --- | --- | --- |
| I1 | Daymark Milestone 2 Report (57 pp., 13 refs), Nov 2026 | Internal |
| I2 | Daymark 2.0 Five-Module Development Plan, Nov 2026 | Internal proposal |
| I3 | Planner research reading guide / backend architecture brief, Nov 2026 | Internal reading briefs |
| I4 | Evidence `evidence-results.json` T1–T6 (plan API tests), `Evidence/` screenshots | Internal experiment |
| I5 | Engineering audits, Dec 2026 (saved in `docs/research/`) | Internal |

## Verification status

- **Verified** against publisher/registry: A1 (textbook), C1, C2, C3, C6,
  D1, D2, L1, B1, G1, G2, H1, S2, S3, E1.
- **Not independently re-verified** in this pass (cited from the original
  documents): B2, B3, B4, B5, G3, H2, H3, E2, E3, C4, C5, D3–D5. Treated as
  secondary/indicative.
- **Product documentation** (P1–P11): describes *documented* capabilities from
  vendor help pages; no feature was independently re-tested.

## Copyright note

Daymark links to authorized sources and does not redistribute copyrighted
papers. The original project documents (I1–I3) are internal course material and
are kept in the developer's archive, not committed to this repository.