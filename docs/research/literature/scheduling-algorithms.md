# Literature review: scheduling and optimization algorithms

## Research problem

Given classes, deadlines, estimated workloads and planning hours, find study
blocks that fit around fixed commitments, detect conflicts, and decide what
cannot be scheduled.

## Existing literature and findings

- **Interval scheduling / sweep-line geometry** (Sedgewick & Wayne,
  *Algorithms*, 4th ed.): intersecting intervals are found and assigned to
  side-by-side columns in O(n log n), versus O(n²) for naive pairwise checks.
- **Greedy allocation and interval scheduling** (classical algorithms): given
  a set of intervals, greedily choose compatible ones or assign work to free
  windows.
- **Constraint optimization / weighted scoring**: the Daymark 2.0 plan proposes
  a candidate score `S = w1·urgency + w2·importance + w3·deadline risk` —
  weights are a *research question*, not evaluated.

## Contrasting approaches

| Approach | Complexity | Strength | Limitation |
| --- | --- | --- | --- |
| Pairwise overlap check | O(n²) | simplest | slow on many same-day events |
| Sweep-line interval packing | O(n log n) | fast, exact overlap columns | doesn't decide *what* to schedule |
| Greedy earliest-fit allocation | O(n log n) | deterministic, explainable | not globally optimal |
| Constraint/ILP optimizer | higher | optimal under weights | weights/hard constraints are research questions |

## Limitations of evidence

The algorithms are established; what is *not* established is which weighting
produces the most useful plans for students. That needs evaluation (see the
[evaluation framework](../experiments/evaluation-framework.md)).

## Relevance to Daymark

- Daymark currently finds free slots and builds a preview with a deterministic
  greedy approach (`frontend/src/planner.js`), then validates the batch
  server-side (`backend/main.py` `plan()`).
- Sweep-line column packing is a **research-informed proposal** for calendar
  overlap layout; the current calendar uses CSS layout.

## Existing implementation

| Function | File |
| --- | --- |
| `freeSlots()`, `buildPlan()` | `frontend/src/planner.js` |
| `plan()` (overlap/order validation) | `backend/main.py` |
| `Store.add_plan()` | `backend/store.py` |

## Alternative approaches considered

- Global optimizer (ILP) — deferred; needs validated weights and a solver
  dependency.
- CRDT-based concurrent plan merge — not applicable (single user).

## Open questions

- Do the urgency/importance/deadline-risk weights match student decisions?
- What is the runtime/memory scaling of the plan builder at 10k events?
- Is sweep-line column assignment measurably better than the current CSS
  layout at peak overlap?