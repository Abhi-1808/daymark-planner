# Daymark research hub

Daymark has substantial research behind it — foundational literature, product
and competitive analysis, a Daymark 2.0 blueprint, a Milestone 2 engineering
report, and a series of 2026 engineering audits. This hub connects those bodies
of work and traces research → engineering decisions → code → validation.

Start with the [research methodology](RESEARCH-METHODOLOGY.md) if you want to
understand evidence classes and status rules first.

## Navigate

### Foundations

- [Research methodology](RESEARCH-METHODOLOGY.md) — domains, evidence classes, status vocabulary, reproducibility rules
- [Annotated bibliography](BIBLIOGRAPHY.md) · [references.bib](references.bib)
- [Research-to-features traceability matrix](RESEARCH-TO-FEATURES.md)
- [Research inventory (historical + audits)](historical-research/README.md)
- [Bibliography reconciliation](historical-research/bibliography-reconciliation.md) · [source register (JSON)](historical-research/source-register.json) · [generated statistics](historical-research/register-stats.md) · [builder](historical-research/build-source-register.py)
- [Final QC report](QC-REPORT.md)

### Literature reviews (by domain)

- [Scheduling and optimization algorithms](literature/scheduling-algorithms.md)
- [Calendar protocols and standards](literature/calendar-protocols.md)
- [Distributed systems and local-first](literature/distributed-systems.md)
- [Learning science](literature/learning-science.md)
- [Behavioral science and motivation](literature/behavioral-science.md)
- [HCI and accessibility](literature/accessibility-and-hci.md)

### Product research

- [Competitive analysis](product-research/competitive-analysis.md)
- [Pilot study design](product-research/pilot-study-design.md)

### Engineering research

- [Legacy → current engineering consolidation](engineering/README.md)
- [Reproducible evaluation framework](experiments/evaluation-framework.md)

### Engineering audits (current repository, Dec 2026)

- [2026-12-23 sync audit](2026-12-23-sync-audit.md)
- [2026-12-24 sync correction](2026-12-24-sync-audit.md)
- [2026-12-25 sync review](2026-12-25-sync-audit.md)
- [2026-12-25 recovery audit](2026-12-25-recovery-audit.md)
- [2026-12-26 MyCamu review](2026-12-26-mycamu-review.md)
- [2026-12-27 connection roadmap](2026-12-27-connection-roadmap.md)
- [2026-12-29 beta audit](2026-12-29-beta-audit.md)
- [2027-01-01 live verification & engineering handover](2027-01-01-live-verification-and-handover.md)
- [2027-01-02 Excel CSV qualification evidence](2027-01-02-excel-csv-qualification.md)

## Related repository documents

- [Recovery roadmap](../roadmap.md)
- [Release status and issue backlog](../release-status.md)
- [Architecture overview](../architecture.md)
- [MyCamu architecture](../camu-architecture.md) and [ADR 0001](../adr/0001-mycamu-timetable-sync.md)
- [Setup](../setup.md) · [Testing](../testing.md)
- [Design research notes](../calendar-sync-architecture.md) ·
  [Backend architecture survey](../backend-architecture-research.md)

## Timeline

| Era                       | Dates    | Documents                                        |
| ------------------------- | -------- | ------------------------------------------------ |
| Pre-development research  | Nov 2026 | reading guide, backend brief, 2.0 plan (R01–R03) |
| Daymark 1.0 / Milestone 2 | Nov 2026 | report, presentation, submission (R04–R06)       |
| Engineering audits        | Dec 2026 | sync, recovery, MyCamu, roadmap, beta            |

Historical documents are preserved and indexed; audits describe the current
code. Findings from one era are not evidence for another.
