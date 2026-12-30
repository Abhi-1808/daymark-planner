# Research methodology

This document explains how Daymark's research was produced, how sources are
classified, how findings are linked to code, and what evidence is and is not
claimed. It is the entry point for anyone evaluating the research behind the
project.

## Research domains

Daymark sits at the intersection of eight domains, each recorded in
[`literature/`](literature/):

1. **Scheduling algorithms** — interval scheduling, conflict detection, greedy
   allocation, optimization.
2. **Distributed systems** — local-first architecture, CRDTs, synchronization,
   consistency.
3. **Calendar engineering** — iCalendar, CalDAV, recurrence, timezones,
   provider APIs.
4. **Learning science** — distributed practice, revision scheduling, study
   behavior.
5. **Behavioral science** — motivation, habit formation, gamification, task
   initiation.
6. **Human-computer interaction** — accessibility, cognitive load, visual
   timeboxing, usability.
7. **Security engineering** — authentication, credential storage, isolation,
   recovery.
8. **Empirical evaluation** — regression testing, benchmarks, pilot studies,
   reproducibility.

## Evidence classification

Every claim in the research documentation carries an evidence class. These are
**not equivalent** and must not be presented as if they were:

| Class | Meaning | Example |
| --- | --- | --- |
| **Peer-reviewed** | Published academic research | Dunlosky et al. (2013), DOI `10.1177/1529100612453266` |
| **Technical standard** | Normative specification | RFC 5545, WCAG 2.2 |
| **Official documentation** | Vendor/provider normative documentation | Google OAuth docs, Microsoft Graph docs, SQLite Backup API |
| **Industry article** | Secondary summary; indicative, not peer-reviewed | Truto, Nango, AFFiNE comparison articles |
| **Internal experiment** | Daymark-controlled run with synthetic data | The evidence tests in the Milestone 2 submission |
| **Product documentation (marketed)** | Vendor feature pages; describes *documented* capabilities | MyStudyLife tour, Motion help |

Where a source is an industry article or a secondary summary, the
literature review says so. Clinical or learning-outcome claims are **not made**
unless Daymark-specific evidence supports them.

## Research → engineering chain

The chain the documentation tracks is:

> source → finding (with limitations) → engineering decision → implementation
> (file, commit, test) → validation (tests, benchmarks, experiments) → open
> question or future work.

[`RESEARCH-TO-FEATURES.md`](RESEARCH-TO-FEATURES.md) is the traceability matrix
for this chain. Literature reviews give the source → finding half; the matrix
gives finding → decision → code → validation.

## Status vocabulary

The traceability matrix uses these statuses consistently, and they are the
only permitted descriptions of implementation state:

- **Implemented and verified** — behaviour exists and is covered by a
  regression test or a measured run.
- **Implemented but incompletely verified** — exists; verification is partial.
- **Prototype** — exists but not production-ready or not wired into the app.
- **Research-informed proposal** — appears in the design research, not built.
- **Rejected alternative** — considered and rejected (with the reason).
- **Deferred** — deliberately postponed.
- **Blocked by external dependency** — cannot proceed without a provider,
  hardware, or consenting account.

A concept appearing in a research proposal does **not** mean it is implemented.
For example, CRDTs, an independent local-first Android backend and sweep-line
optimization were *proposals*; the matrix records them as research-informed
proposals, not features.

## Historical vs current evidence

The research spans three eras and they are kept distinct:

1. **Pre-development research (Nov 2026)** — the foundational literature
   reading guide, the backend architecture brief and the Daymark 2.0
   five-module plan. These are *proposals* for the original project.
2. **Daymark 1.0 / Milestone 2 (Nov 2026)** — the original application,
   evidence package and report (course 2026CSAE100).
3. **Engineering audits (Dec 2026)** — the retired-baseline recovery, sync
   audits, MyCamu review, connection roadmap and beta audit. These describe the
   *current* repository.

Historical documents are preserved and indexed rather than silently replaced.

## Reproducibility rules

- Tests use synthetic data and fixtures; no live accounts are required.
- Test counts from different snapshots are **not** combined into one suite
  figure. Each measured run names its commit and date.
- Proposed experiments are labelled *proposed* until executed.
- Sources that cannot be verified are flagged, never fabricated.

## What this documentation does not claim

- No claim of improved grades, reduced cognitive load, improved retention,
  or superior performance versus other apps.
- No claim of clinical efficacy.
- No market dominance or novelty claim. The competitive review notes
  established alternatives and states Daymark's narrower product question.

## Related

- [Research hub](README.md)
- [Bibliography](BIBLIOGRAPHY.md) and [references.bib](references.bib)
- [Research-to-features matrix](RESEARCH-TO-FEATURES.md)
- [Evaluation framework](experiments/evaluation-framework.md)