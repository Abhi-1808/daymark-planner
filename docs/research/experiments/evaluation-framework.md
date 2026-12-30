# Reproducible evaluation framework

An experimental framework to evaluate Daymark as an engineering and research
project. **Proposed until executed** — every metric below is labelled proposed;
none is a measured result yet.

## Candidate metrics

| #   | Metric                             | Definition                                                                                               | How to measure          |
| --- | ---------------------------------- | -------------------------------------------------------------------------------------------------------- | ----------------------- |
| M1a | Schedule validity                  | Fraction of scenarios where the produced plan is **structurally valid**: no overlaps, no block outside planning hours, no block inside a busy event, and every block ends after it starts | Synthetic fixture suite |
| M1b | Workload coverage                  | Allocated work minutes / total work minutes the student intended to plan (regardless of deadline)      | Fixture suite           |
| M1c | Deadline satisfaction              | Fraction of work due by a deadline that is allocated to a slot that **ends before** that deadline      | Fixture suite           |
| M2  | Unscheduled workload               | Minutes reported as unallocated (correctly surfaced, not hidden)                                         | Fixture suite           |
| M4  | Conflict detection accuracy        | Precision/recall of overlap detection vs. labelled fixtures                                              | Labelled fixtures       |
| M5  | Calendar import correctness        | Imported records vs. source (time, recurrence, DST)                                                      | ICS/CSV fixtures        |
| M6  | Synchronization latency            | Time from provider change to local record (simulated)                                                    | Mock transport          |
| M7  | Duplicate prevention               | Duplicate rows after repeated/re-scoped imports                                                          | Fixture suite           |
| M8  | Recovery after incomplete response | Previous records preserved after a malformed/partial response                                            | Release-safety tests    |
| M9  | Runtime and memory scaling         | Plan/import time vs. input size (1k/5k/10k)                                                              | Benchmark script        |
| M10 | Offline and reconnect behaviour    | Offline view, reconnect, protected lock                                                                  | Browser smoke           |
| M11 | Accessibility                      | Automated (axe) + keyboard journey                                                                       | Manual + axe            |
| M12 | Time to complete a planning task   | Seconds to build+confirm a plan                                                                          | Pilot study             |

## Datasets and fixtures

- **Synthetic** only, checked into fixtures: timetables (ICS/CSV), assignment
  lists, calendars with overlaps, malformed responses.
- No real student data.
- Each fixture names the defect or scenario it targets.

## Procedures

1. **Baseline vs current**: run the same fixture set against the legacy
   baseline (Milestone 2) and current code where possible.
2. **Scheduling**: feed fixtures to `buildPlan` (frontend) and `plan()`
   (backend); record M1–M4, M9.
3. **Import**: feed ICS/CSV fixtures to `parse_ics`/`parse_csv` and reconcile;
   record M5, M7, M8.
4. **Sync**: mock provider transport; record M6.
5. **UI**: browser smoke at 390/820/1366 px; record M10, M11.

## Baseline algorithms

- Naive pairwise overlap (O(n²)) vs current.
- Greedy earliest-fit planner vs current planner.

## Environment reporting

Every result records: commit hash, OS, Python/Node versions, hardware (CPU /
RAM), and the fixture revision.

## Result-reporting template

```
Experiment: <name>        Commit: <hash>   Date: <YYYY-MM-DD>
Environment: OS, Python, Node, CPU, RAM
Fixtures: <files>
Metric | Baseline | Current | Notes
M1 ..  |          |         |
Limitations / what would invalidate this result:
```

Store machine-readable outputs (JSON/CSV) alongside the markdown summary.
Proposed experiments stay labelled **proposed** until run.

## Current measured evidence (for reference)

- Milestone 2 `evidence-results.json`: API decision tests T1–T6 (plan
  validation) — all `Pass`, against Daymark 1.0.
- Current: the backend/frontend/browser suites pass (counts in
  [release-status](../../release-status.md)); these are regression tests, not
  benchmark results.

## Open questions

- What weights make plans most useful (needs the pilot)?
- Is sweep-line layout measurably faster than CSS layout at peak overlap?
- Does forgiving-streak feedback improve repeat use (pilot)?

## Related

- [Research-to-features matrix](../RESEARCH-TO-FEATURES.md)
- [Pilot study design](../product-research/pilot-study-design.md)
