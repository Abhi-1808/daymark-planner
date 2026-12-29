# 2026-12-24 — Sync and import audit (correction pass)

This report superseded the 2026-12-23 results for the active `daymark-planner`
working tree on top of `fc6ff01`. Four files changed between the audits:
`backend/main.py`, `backend/providers.py`, `backend/store.py` and
`tests/test_api.py`. The checks ran against a separate copy with temporary
databases, synthetic accounts and provider responses.

**Release decision:** the earlier "hold" was revised after a correction pass.
Five fixable findings were implemented and covered by six regression tests
(`AuditRegressionTests`), which then passed alongside the original 25
(31 backend tests total).

## Verified improvements

| Claim                                      | Result                                                                                                                                                    |
| ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Older sync-state tables upgrade            | The regression suite migrated a populated six-column table, reopened it twice, retained the last success and wrote new counts.                            |
| A revoked grant pauses scheduled retries   | A mock token endpoint returning `invalid_grant` received one call over multiple scheduled cycles, then the state became `needs_sign_in`.                  |
| One provider failure leaves others running | An injected Bennett failure allowed MyCamu to finish and refresh on a later cycle. Restarting after an interrupted run produced `error` and `busy=false`. |
| Periodic sync counts                       | Ordinary provider sync compared stored payloads; an identical second Bennett refresh reported zero new and zero updated.                                  |

## Remaining release-scope gap

The MyCamu one-week browser import had no remote refresh — a sign-in-once
experience was not yet possible. That became the focus of the 2026-12-26
MyCamu review and the 2026-12-27 connection roadmap.
