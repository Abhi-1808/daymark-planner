# Research inventory

A record of every research document that informed Daymark, including those
that live outside the repository. The originals are preserved in the
developer's archive; this inventory is the index.

## Historical research (pre-development and Daymark 1.0)

| ID | Document | Date | Purpose | Key findings | Relation to current implementation | Limitations |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | `planner-research-reading-guide.pdf` (4 pages, 18 sources) | 2026-11-24 | Foundational literature map | Sweep-line overlap, local-first/CRDTs, iCalendar/CalDAV, SDT/habit/ADHD psychology | Informs `calendar-sync-architecture.md`; adopted conceptually | Reading guide, not a review; some industry sources |
| R02 | `planner-design-backend-architecture.pdf` (6 pages, 14 sources) | Nov 2026 | Competitive + backend survey | Nine apps; Google/Graph/CalDAV protocols; reward traps; local-first storage | Informs `backend-architecture-research.md`, `architecture.md` | Desk research from product docs; no benchmarks |
| R03 | `Daymark_2.0_Five_Module_Development_Plan.pdf` (8 pages) | 2026-11-24 | Daymark 2.0 blueprint | Input/Slots/Output/Testing/Integration modules; contracts | Proposed plan — **not** a record of completed work | Proposal; role ownership is a planning estimate |
| R04 | `Daymark-Milestone-2-Report.pdf` (57 pages, 13 references) | Nov 2026 | Project + engineering report | Problem origin, market context, workflow, algorithms, evidence, pilot design | Historical baseline (Daymark 1.0); reproduced evidence tests | Course report; evidence is against Milestone 2 code |
| R05 | `Daymark-Research-and-Project-Presentation.pdf` (30 slides) | Nov 2026 | Research presentation | Summary of the report | Presentation only | Slide text was not machine-extractable; not verified |
| R06 | `Daymark-Milestone-2-Submission.zip` | Nov 2026 | Submission + evidence | Source, `evidence-results.json` (T1–T6), screenshots, EL activities | Original evidence package; see [engineering research](../engineering/README.md) | Evidence is Daymark 1.0, not the current app |

## Engineering audits (current repository, Dec 2026)

These are in the repository and summarized under [`../`](../README.md):

| Date | Audit | Outcome |
| --- | --- | --- |
| 2026-12-23 | [Sync and import audit](../2026-12-23-sync-audit.md) | Schema migration, OAuth retry, concurrency fixed |
| 2026-12-24 | [Sync audit correction](../2026-12-24-sync-audit.md) | Five fixes, six regression tests |
| 2026-12-25 | [Sync review](../2026-12-25-sync-audit.md) | Eight failures fixed |
| 2026-12-25 | [Recovery audit](../2026-12-25-recovery-audit.md) | Connectors located and recovered |
| 2026-12-26 | [MyCamu review](../2026-12-26-mycamu-review.md) | Three defects fixed; auto sign-in disabled |
| 2026-12-27 | [Connection roadmap](../2026-12-27-connection-roadmap.md) | Methods ranked |
| 2026-12-29 | [Beta audit](../2026-12-29-beta-audit.md) | P0 data-integrity/privacy fixes |

## How to read the eras

- **R01–R03** describe *intentions and the literature*, before Daymark 1.0.
- **R04–R06** describe *Daymark 1.0 as built and tested* for Milestone 2.
- **Dec audits** describe *the current repository* after recovery and fixes.

They are distinct snapshots. A finding from one era is not presented as
evidence for another.

## Archive layout

The originals and extracted text are in the developer's local archive
(`daymark-research-archive/` and the review folders under
`Projects/`), not redistributed in this repository (see the copyright note in
[`../BIBLIOGRAPHY.md`](../BIBLIOGRAPHY.md)).