# Literature review: distributed systems and local-first software

## Research problem

Keep a responsive, offline-capable planner whose state stays consistent when
syncs, imports and multiple sessions touch it.

## Existing literature

- **Local-First Software** (Kleppmann et al., 2019): put the primary copy of
  data on the device; sync is a background concern. Removes spinner lag from
  interaction and gives data ownership.
- **CRDTs** (Shapiro et al., 2011): conflict-free replicated data types allow
  concurrent edits to merge deterministically without a central lock.
- **Sync engines** (Replicache, PowerSync, ElectricSQL) implement practical
  local-first sync over SQLite.

## Findings

- Local-first is the right fit for a single-user planner: fast interaction,
  offline reads, no server round-trip to open a day.
- CRDTs solve _multi-writer_ conflicts. A single-user app does not have
  multi-writer conflicts between devices unless multi-device editing is added.

## Contrasting approaches

| Approach | Consistency model | Cost | Fit for a single-user planner |
| --- | --- | --- | --- |
| Server-authoritative | central lock/version | round-trip latency | poor offline |
| Local-first + optimistic revision | client proposes, server re-checks | low | **Daymark's model** |
| Local-first + CRDT merge | deterministic concurrent merge | high | only if multi-device editing |
| Last-write-wins | timestamp | loses edits | rejected |

## Limitations of the evidence

- Kleppmann et al. (2019) is an industry research report, not a peer-reviewed
  study; the CRDT paper is peer-reviewed but specifies a family of data types,
  not an app design.
- None of the sources evaluate an academic planner; applying them to Daymark
  is a design judgement.

## Relevance to Daymark

- Daymark is a **self-hosted, single-user** planner, not a multi-device
  local-first system: one FastAPI + SQLite server on the device, a read-only
  offline browser snapshot for unprotected workspaces, and a lightweight
  revision-token poll. There is no cross-device sync, merge or offline
  mutation queue.
- Daymark does **not** use CRDTs. Its concurrency model is optimistic
  revision checks (a `revision` hash) plus session revocation for multiple
  tabs, and durable sync-attempt ownership for background refreshes.

## Existing implementation

| Concept | File | Status |
| --- | --- | --- |
| On-device SQLite store | `backend/store.py` | Implemented and verified |
| Revision optimistic concurrency | `store.py::add_plan` / `revision` | Implemented and verified |
| Sync-attempt ownership | `store.py::begin_sync` / `finish_sync` | Implemented and verified |
| Offline browser snapshot | `frontend/src/api.js`, `app.jsx` | Implemented and verified |

## Alternative approaches considered

- CRDT merge (Shapiro 2011): **research-informed proposal** - not needed while
  single-user.
- Last-write-wins: **rejected** - loses edits.
- Server-authoritative only: **rejected** - breaks offline.

## Open question

Would a CRDT/merge layer be justified? Only if Daymark adds multi-device
editing (roadmap phase 06); today the single-user model does not need it.
