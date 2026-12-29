# 2026-12-25 — Sync review (eight failures)

Reviewed the local working tree on top of `fc6ff01`, including the untracked
desktop connector. A candidate patch and standalone checks were produced in a
separate copy; the checkout itself was left untouched.

**Release decision:** hold the connector release — a user could lose a saved
class by importing the preceding week.

## Eight reproduced failures

| Priority | Reproduction                                                                                                                                                                  | Fix                                                                                                  |
| -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| High     | A class at 05:00 IST on Sunday 20 December disappeared when 13–19 December was imported, because the store compared the UTC timestamp's date (Saturday) against campus dates. | Convert stored timestamps to Asia/Kolkata before pruning covered days.                               |
| High     | Overlapping Sunday and Monday views containing the same Monday lesson in one request saved two copies; batch validation only caught identical start dates.                    | Reject overlapping ranges in one batch before writing anything; apply the same rule to browser data. |
| High     | Importing a Monday 05:00 IST lesson in a Sunday view then a Monday view left two identical lessons.                                                                           | Compare the local class day and match the stable lesson key across views.                            |
| Medium   | Importing the same daytime lesson in successive shifted views reported unchanged while giving the record a new ID.                                                            | Preserve the stored ID and skip unchanged rows.                                                      |
| Medium   | Disconnecting Bennett immediately after browser installation restored a success timestamp for the disconnected account.                                                       | Commit the verified feed, records and success state in one transaction.                              |
| Medium   | Disconnecting while a scheduled Bennett request failed recreated an error on the disconnected provider.                                                                       | Let only the active attempt publish the failure.                                                     |
| Medium   | The first JSON import succeeded with a null start time.                                                                                                                       | Record the start, prevent concurrent claims, commit counts with the data.                            |
| Medium   | A Google Calendar HTTP 403 `rateLimitExceeded` caused renewal and a second request, then paused scheduled sync indefinitely.                                                  | Renew only on authentication evidence; quota responses stay eligible for the next cycle.             |

## What still blocked the sign-in-once experience

1. **MyCamu** opened a temporary browser and read one displayed week; automatic
   refresh across restarts still required an authorized persistent connection.
2. **Bennett** needed live verification of sign-in, feed generation and refresh.
3. **Google/Microsoft** needed real consent, restart and renewal checks.
4. **Snapshot skipping** was absent.
5. **Packaging and UI** needed a clean-install check and clearer provider
   status.

All eight failures were fixed by the patch; the release-scope blockers carried
forward to the MyCamu review and roadmap.
