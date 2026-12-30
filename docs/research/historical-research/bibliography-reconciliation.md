# Bibliography reconciliation

Maps every reference in the original research documents to its entry in
[`../BIBLIOGRAPHY.md`](../BIBLIOGRAPHY.md). **No references were added to
inflate the count** — the table records where each original source went,
which rows were duplicates, which were excluded, and which could not be verified.

**Scope note — annotated-reference reconciliation, not canonical-source
deduplication.** Each tool works at the *annotated-reference* level: it maps
historical reference rows to annotated entry IDs (A1, C1, …). It does **not**
merge two annotated IDs that describe the same work under different roles
(for example G4 and P8 are both Habitica). Duplicate detection therefore
counts and reports duplicate *rows* in the tables; a full canonical-source
merge is out of scope for this tool.

## Source documents reconciled

| Document                               | References | Extracted from            |
| -------------------------------------- | ---------- | ------------------------- |
| R01 Planner research reading guide     | 18         | `sources.txt` (extracted) |
| R02 Planner backend-architecture brief | 14         | `sources.txt` (extracted) |
| R04 Milestone 2 report                 | 13         | report §25, pp. 27        |

Total original entries: **45**. Explicitly documented duplicate rows: **5**
(see the [Counts](#counts--derived-from-the-source-register) section, computed
from the [source register](source-register.json)).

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

## Duplicates (5 rows, register-derived)

The reconciliation table marks exactly **5 duplicate rows** (rows that repeat a
source already listed earlier):

| Row | Repeats |
| --- | --- |
| R01 #2 | R01 #1 — Local-First Software (D1) |
| R02 #2 | R01 #9 — Truto (C4) |
| R02 #3 | R01 #10 — Nango (C5) |
| R02 #4 | R01 #13 — Gamified Habit Formation (G3) |
| R02 #9 | R01 #18 — Guidance for Blacksmiths (P14) |

Separately, **R01 #17** maps to two annotated ids (G4 and P8) for one product
(Habitica); that is one row mapping to two ids, not a duplicate row.

## Exclusions

- **None excluded for quality.** Every original source is represented.
- Sources added _beyond_ the originals are listed in
  [the counts section](#sources-introduced-beyond-the-historical-documents-11).
  No papers were invented to raise the count.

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

## Counts — derived from the source register

All numbers below are computed by
[`build-source-register.py`](build-source-register.py) from
[`source-register.json`](source-register.json). An earlier draft asserted a
"38 + 4 + 5 + 5 = 52" decomposition that the table does not support; it has
been replaced with the computed figures.

| Count | Value | How it is derived |
| --- | --- | --- |
| Historical reference rows | **45** | R01 18 + R02 14 + R04 13 |
| Explicitly documented duplicates | **5** | rows marked "Duplicate": R01 #2; R02 #2, #3, #4, #9 |
| Non-duplicate historical rows | **40** | 45 − 5 |
| Distinct mapped annotated IDs | **41** | 40 rows → 41 IDs (R01 #17 maps to two: G4 / P8) |
| Annotated IDs without a historical mapping | **11** | see the table below |
| Annotated bibliography entries | **52** | 41 mapped + 11 additional |
| BibTeX entries (`references.bib`) | **22** | a curated subset of the 52 |

**41 + 11 = 52.** The annotated bibliography is the historical works mapped
plus the 11 sources introduced beyond the historical documents (below).

**52 → 22.** `references.bib` is a curated subset of the 52 annotated entries,
not all of them: it covers the peer-reviewed articles, standards, the
Sedgewick book and selected reports. Product pages (P1–P11), internal sources
(I1–I5) and several industry articles have no BibTeX record; the annotated
list is the canonical record for those.

### Sources introduced beyond the historical documents (11)

These annotated entries are **not** in the source lists of the three recovered
documents (R01/R02/R04):

| ID | Source | Why it was added | Evidence class |
| --- | --- | --- | --- |
| B1 | Ryan & Deci (2000), Self-Determination Theory | Peer-reviewed source for the SDT design reasoning; named in the review's "important sources" but absent from the three documents' lists | Peer-reviewed (DOI verified) |
| G1 | Lally et al. (2010), habit formation | Same — peer-reviewed habit-formation source | Peer-reviewed (DOI verified) |
| G2 | Sailer et al. (2017), gamification | Same — peer-reviewed gamification source | Peer-reviewed (DOI verified) |
| C6 | OAuth 2.0 RFC 6749 / PKCE RFC 7636 | Normative standard for the implemented OAuth flows | Standard |
| S1 | OAuth 2.0 Security BCP (RFC 9700) | Normative standard for OAuth hardening | Standard |
| S2 | Microsoft Entra docs | Official documentation for the Microsoft OAuth path | Official docs |
| S3 | Google OAuth docs | Official documentation for the Google OAuth path | Official docs |
| I1 | Daymark Milestone 2 Report | Internal project source | Internal |
| I2 | Daymark 2.0 Five-Module Plan | Internal proposal | Internal |
| I3 | Reading guide / architecture brief | Internal reading briefs | Internal |
| I5 | Engineering audits (Dec 2026) | Internal audits in this repository | Internal |

**Note:** B1, G1 and G2 were listed in the review's summary of "important
sources from the previous bibliography", but they do not appear in the source
lists of R01/R02/R04; their DOIs were verified independently. The other eight
are normative standards, official documentation or internal project sources
used to support the engineering decisions.

**Note on the counts:** none is a research-quality claim. The register
records **5 verified peer-reviewed** entries (Dunlosky L1, Shapiro D2,
Ryan & Deci B1, Lally G1, Sailer G2), plus the standards/regulators listed
above. All register statistics are emitted by `build-source-register.py` into
[`register-stats.md`](register-stats.md).
