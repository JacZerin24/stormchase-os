# SC-R01D: public HRRR reliability trial (draft, not started)

Freeze the scope before the trial: existing regional HRRR 2 m temperature product, UTC windows [HH:48, next HH:48), expected valid hour at the first whole UTC hour inside each window. The scored public sample is nominated before looking at outcomes and completed in the last ten minutes of the window. A served window needs the expected valid hour, allowed age, and a successful hash-verifying HTTPS probe. An older forecast may still be within the display age limit but is not evidence of an hourly refresh.

## Offline reporting

`python -m tools.hrrr_public_reliability --start <UTC> --end <UTC> --samples <json-file> --out <json-file>`

Input is a JSON list with one record per sampled slot: `observedAt` is the UTC probe-completion time, and `probe` is the delivery probe's result object including `checkedAt` (start time). Preserve the immutable raw evidence separately. Do not choose whichever retry or vantage point gives the best outcome. Missing probe rows stay distinct from recorded probe failures. No missing row is classified as NOAA downtime. Output counts conservative all-window service; it cannot establish collection independence or pass the final reliability gate.

## Before live activation

- Pick and document a bounded, independent monitor and preregister a seven-day interval. Do not depend on the publisher or the fallback trigger to initiate independent observations. Record vantage, probe identity, artifact hashes and actual observation time. This code does not activate collection.
- Run a separately timestamped upstream source-readiness check for the two required forecast cycles and exact fields. Define separately how coverage throughout each window proves unavailable vs unknown; preserve raw evidence. Do not exclude a slot based on a failed connection, an absent workflow or a single upstream poll.
- Collect and join available GitHub run IDs, attempts, event/created time and job start separately from source-index observation, model init/valid time, deployment completion, public first-seen bound and browser-rendered browser freshness checks. Unknown or unavailable timings stay unknown. Distinguish duplicate attempts from duplicates that actually published.
- Use separate browser stale-state checks, controlled fixtures, and retain separate evidence for edge-cache regressions and public asset integrity. Require seven days, at least 95% eligible hourly windows served, meaningful source-readiness evidence, and no observed silently stale displays. No seven-day data have been collected for this protocol.

No new provider, schedule, credential or expense is necessary for offline scoring.

## Verified target membership (offline correction, December 23)

The delivery probe records `verifiedSnapshotMembershipVersion: 1` and `verifiedSnapshotValidTimes` only after verifying all catalog members and their assets. The scorer validates the ordered list against `snapshotCount` and `latestValidAt`, then checks the exact target. A newer headline is not necessarily a missed target if its verified catalog also contains the target; an older headline cannot establish service. Legacy results without the list are explicitly `target_membership_unknown` and remain in the denominator. A failed/late probe still cannot count as a served window. Report headline relation separately from target membership; do not infer NOAA absence. This contract is a prerequisite to an eventual workflow-level duplicate suppression check, not permission to start independent monitoring or activate live fallback dispatch.
