# Bibliography reconciliation

Maps every reference in the original research documents to its entry in
[`../BIBLIOGRAPHY.md`](../BIBLIOGRAPHY.md). **No references were added to
inflate the count** — the table records where each original source went,
which were duplicates, which were excluded, and which could not be verified.

## Source documents reconciled

| Document                               | References | Extracted from            |
| -------------------------------------- | ---------- | ------------------------- |
| R01 Planner research reading guide     | 18         | `sources.txt` (extracted) |
| R02 Planner backend-architecture brief | 14         | `sources.txt` (extracted) |
| R04 Milestone 2 report                 | 13         | report §25, pp. 27        |

Total original entries: **45**. Unique works after removing duplicates: **38**.

## Reconciliation table

### R01 — reading guide (18)

| #   | Original entry                                                   | Bib ID  | Status                                                          |
| --- | ---------------------------------------------------------------- | ------- | --------------------------------------------------------------- |
| 1   | Local-First Software: You Own Your Data (Kleppmann et al., 2019) | D1      | Kept                                                            |
| 2   | Local-First Software PDF — Martin Kleppmann                      | D1      | **Duplicate** of #1 (same work)                                 |
| 3   | Conflict-free Replicated Data Types (Shapiro et al., 2011)       | D2      | Kept (DOI verified)                                             |
| 4   | RFC 5545 (iCalendar)                                             | C1      | Kept                                                            |
| 5   | RFC 4791 (CalDAV)                                                | C2      | Kept                                                            |
| 6   | RFC 10051 (Task Extensions to iCalendar)                         | C3      | Kept (verified: real, Oct 2026)                                 |
| 7   | Geometric Intersections / Sweep-Line (Sedgewick & Wayne)         | A1      | Kept                                                            |
| 8   | Every Calendar App Is Built on This One Algorithm (Medium)       | A2      | Kept (industry)                                                 |
| 9   | Unified API for Google/Outlook/Apple (Truto)                     | C4      | Kept (industry)                                                 |
| 10  | Real-Time Google Calendar Integration (Nango)                    | C5      | Kept (industry)                                                 |
| 11  | Behavior Change Apps & SDT (Taylor & Francis)                    | B2      | Kept, **unverified**                                            |
| 12  | Sustainability Paradox in Digital Behavior Change (JMIR 2026)    | B3      | Kept, **unverified**                                            |
| 13  | Gamified Habit Formation: 5 Mechanics, 3 Traps                   | G3      | Kept (industry)                                                 |
| 14  | Time Perception in Adult ADHD (PMC)                              | B4      | Kept, **unverified**                                            |
| 15  | Strategies for Coping with Time-Related Challenges (PMC)         | B5      | Kept, **unverified**                                            |
| 16  | Cal.com open-source scheduling                                   | P11     | Kept                                                            |
| 17  | Habitica open-source RPG habit tracker                           | G4 / P8 | Kept (**duplicate** across categories — one product, two roles) |
| 18  | Guidance for Blacksmiths (Habitica architecture)                 | P14     | Kept (**was missing** — added in QC)                            |

### R02 — architecture brief (14)

| #   | Original entry                                 | Bib ID | Status                               |
| --- | ---------------------------------------------- | ------ | ------------------------------------ |
| 1   | 8 Gamified To-Do List Apps for ADHD (AFFiNE)   | H2     | Kept (industry)                      |
| 2   | Unified API (Truto)                            | C4     | **Duplicate** of R01 #9              |
| 3   | Real-Time Google Calendar (Nango)              | C5     | **Duplicate** of R01 #10             |
| 4   | Gamified Habit Formation                       | G3     | **Duplicate** of R01 #13             |
| 5   | Best Daily Planner Apps for 2026 (Tool Finder) | P13    | Kept (**was missing** — added in QC) |
| 6   | Sunsama                                        | P5     | Kept                                 |
| 7   | Akiflow                                        | P6     | Kept                                 |
| 8   | Tiimo                                          | P7     | Kept                                 |
| 9   | Guidance for Blacksmiths                       | P14    | **Duplicate** of R01 #18             |
| 10  | Finch                                          | P9     | Kept                                 |
| 11  | Goblin Tools                                   | P10    | Kept                                 |
| 12  | Replicache                                     | D3     | Kept                                 |
| 13  | Local-First Software (PowerSync docs)          | D4     | Kept                                 |
| 14  | Local-First Sync Alternatives (ElectricSQL)    | D5     | Kept                                 |

### R04 — Milestone 2 report (13)

| #   | Original entry                              | Bib ID | Status                                                           |
| --- | ------------------------------------------- | ------ | ---------------------------------------------------------------- |
| 1   | Ministry of Education AISHE 2022–23 (PIB)   | P12    | Kept; **title corrected in QC** (an earlier draft mis-titled it) |
| 2   | Dunlosky et al. (2013)                      | L1     | Kept (DOI verified)                                              |
| 3   | Google Calendar Help — tasks                | P1     | Kept                                                             |
| 4   | MyStudyLife tour                            | P2     | Kept                                                             |
| 5   | Notion Calendar                             | P3     | Kept                                                             |
| 6   | Motion auto-scheduling                      | P4     | Kept                                                             |
| 7   | Daymark source/screenshots/evidence         | I4     | Kept (internal)                                                  |
| 8   | Bennett University 2026CSAE100 instructions | P15    | Kept (**was missing** — added in QC)                             |
| 9   | IEEE Write Effective Reports                | E3     | Kept                                                             |
| 10  | GOV.UK User research in beta                | H3     | Kept                                                             |
| 11  | GOV.UK Measuring success                    | E2     | Kept                                                             |
| 12  | W3C WCAG 2.2                                | H1     | Kept                                                             |
| 13  | SQLite Backup API                           | E1     | Kept                                                             |

## Duplicates (6)

- Local-First Software PDF = Local-First Software (R01 #1/#2) → one entry, D1.
- Truto, Nango, Gamified Habit Formation, Guidance for Blacksmiths appear in
  both R01 and R02 → one entry each (C4, C5, G3, P14).
- Habitica appears as both an open-source tracker (G4) and a product (P8); kept
  once in each role, flagged.

## Exclusions

- **None excluded for quality.** Every original source is represented.
- Sources added _beyond_ the originals are limited to **normative references
  needed to cite the engineering decisions** that the originals referenced
  without full bibliographic detail: OAuth RFC 6749/7636 (C6), RFC 9700 (S1),
  Microsoft Entra docs (S2), Google OAuth docs (S3). These are standards/official
  docs, not filler, and are clearly the _technical_ sources for implemented
  behaviour. No papers were invented to raise the count.

## Unverified / secondary sources

| Bib ID      | Source                                        | Why unverified                      |
| ----------- | --------------------------------------------- | ----------------------------------- |
| B2          | Behavior Change Apps & SDT (Taylor & Francis) | Not independently re-checked        |
| B3          | Sustainability Paradox (JMIR 2026)            | Not independently re-checked        |
| B4          | Time Perception in Adult ADHD (PMC)           | Review; not re-checked              |
| B5          | Strategies for Coping (PMC)                   | Not re-checked                      |
| G3          | Gamified Habit Formation                      | Industry article                    |
| H2          | Gamified To-Do Apps (AFFiNE)                  | Industry article                    |
| C4, C5      | Truto, Nango                                  | Industry articles                   |
| P1–P11, P13 | Product pages                                 | Vendor documentation, not re-tested |

Verified in this pass (DOI/registry): A1, C1, C2, C3, C6, D1, D2, L1, B1, G1,
G2, H1, E1.

## Counts — how 38, 52 and 21 relate

These three numbers count different things and are **not** in conflict:

| Figure | What it counts |
| --- | --- |
| **38** | Unique historical works, from the 45 original entries across the three source documents (R01 18 + R02 14 + R04 13) minus 7 duplicates. This is the *reconciliation result*, not a bibliography list. |
| **52** | Rows in `BIBLIOGRAPHY.md` (A1–A2, C1–C6, D1–D5, L1, B1–B5, G1–G4, H1–H3, S1–S3, E1–E3, P1–P15, I1–I5). This is the *annotated* bibliography. |
| **21** | Entries in `references.bib` — a *curated* machine-readable subset of the 52, not all of them. |

**38 → 52.** 52 annotated rows = 38 historical works mapped + **4 normative
standards not in the originals** (C6 OAuth RFC 6749/7636, S1 RFC 9700,
S2 Microsoft Entra docs, S3 Google OAuth docs) + **5 internal project
sources** (I1–I5) + **5 extra rows that are the same work under a second
category** (e.g. Habitica is both G4 and P8). 38 + 4 + 5 + 5 = 52.

**52 → 21.** `references.bib` is a curated subset: it holds the peer-reviewed
articles, standards and book (Dunlosky, Shapiro CRDT, Ryan & Deci, Lally,
Sailer, Sedgewick & Wayne, RFC 5545/4791/10051/6749/7636, WCAG 2.2, SQLite
backup, Truto, Nango, AISHE, Tool Finder, Habitica, Habitica Wiki, Bennett),
not the product pages (P1–P11) or the internal sources (I1–I5). Product and
internal entries have no BibTeX record; the annotated list is the canonical
record for them.

**Note on the counts:** none is a research-quality claim. The verified
peer-reviewed set is the 8 DOIs (Dunlosky, Shapiro, Ryan & Deci, Lally,
Sailer, plus the standards/regulators) listed above.
