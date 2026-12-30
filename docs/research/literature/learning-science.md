# Literature review: learning science and academic planning

## Research problem

How can a planner support study habits that are actually effective, without
overclaiming learning outcomes?

## Existing literature

- **Dunlosky et al. (2013)**, _Improving Students' Learning With Effective
  Learning Techniques_, Psychological Science in the Public Interest 14(1),
  4–58. DOI [10.1177/1529100612453266](https://doi.org/10.1177/1529100612453266).
  Rated 10 study techniques by utility. **Distributed practice** was rated
  high-utility; rereading and highlighting low.

## Findings

- Spreading study across days (distributed practice) is one of the few
  techniques with strong evidence.
- The paper measures _learning techniques_, not _planners_. It does **not**
  show that using a planner improves grades or retention.

## Contrasting approaches

Single-session cramming vs. spaced/distributed practice; interleaving vs.
blocking. Distributed practice has the stronger evidence base.

## Limitations

- No Daymark-specific data. Any claim that Daymark improves retention is
  unsupported and is **not made**.

## Relevance to Daymark

Daymark offers **optional multi-day spreading** of study work and **Exam prep**
spaced revision. These implement an evidence-supported _technique_, but the
benefit to Daymark users is unmeasured.

## Existing implementation

- Study planner with spreading: `frontend/src/planner.js` (`buildPlan`).
- Exam prep: `frontend/src/study.jsx`.
- Scheduled refresh / recurrence: `backend/transfer.py`.

## Alternative approaches considered

- Single-session cramming — weaker evidence base.
- Automatic spaced repetition (SRS like Anki) — **deferred**; Daymark offers
  optional multi-day spreading, not a card-based SRS.
- Claiming learning-outcome benefit — **rejected**; no Daymark evidence.

## Open questions

- Do students who enable spreading follow the suggested dates?
- Does spaced planning change self-reported study consistency (pilot study,
  not a clinical trial)?
