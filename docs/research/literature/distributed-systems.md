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
- CRDTs solve *multi-writer* conflicts. A single-user app does not have
  multi-writer conflicts between devices unless multi-device editing is added.

## Relevance to Daymark

- Daymark **is** local-first: FastAPI + SQLite on the device, an offline
  browser snapshot for unprotected workspaces, and a lightweight
  revision-token poll.
- Daymark does **not** use CRDTs. Its concurrency model is optimistic
  revision checks (a `revision` hash) plus session revocation for multiple
  tabs, and durable sync-attempt ownership for background refreshes.

## Status

| Concept | Status |
| --- | --- |
| Local-first storage | **Implemented and verified** (`backend/store.py`, offline smoke) |
| Revision optimistic concurrency | **Implemented and verified** |
| Sync-attempt ownership | **Implemented and verified** (`tests/test_release_safety.py`) |
| CRDT merge | **Research-informed proposal** (not implemented) |
| Multi-device editing | **Deferred** (product decision; see roadmap phase 06) |

## Open question

Would a CRDT/merge layer be justified? Only if Daymark adds multi-device
editing; today the single-user model does not need it.