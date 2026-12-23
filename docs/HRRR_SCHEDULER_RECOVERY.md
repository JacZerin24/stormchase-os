# SC-R01B — Independent scheduler candidate and cadence measurement

Status: offline implementation; not deployed or an uptime promise. Related issue #31 and draft PR #30.

## Measured baseline

The December 16/17 audit of the newest 100 repository runs (excluding incomplete outer windows) covered 290 complete UTC publisher slots from 2026-12-05 02:48 to 2026-12-17 04:48. 24 slots had a run created and successfully completed within the same slot (8.28%). 266 had no run created. These are execution metrics from the bounded retrieved history, not independently measured public service uptime. No upstream-unavailable windows were excluded. The actual production pipeline and QA must be measured independently.

## Proposed trial

Cloudflare Workers scheduled handler, no exposed HTTP route. GitHub native cron remains at :48 UTC. Candidate fallback checks :58 and :18 (the latter checks the preceding :48 slot and can only observe, even when dispatch is enabled). A POST may start only during the first minute after the :58 trigger; HTTP requests have an 8-second abort signal. Existing main publisher run success or active work suppresses dispatch; one recorded manual dispatch suppresses repeat in same slot. Expired trigger does not backfill. Unknown/malformed API results fail closed. No automatic POST retry after ambiguity. Existing GitHub workflow concurrency serializes executions, but REST listing is not an atomic lock; duplicate dispatch remains possible if native cron races or API visibility lags. Duplicate delivery of the same :58 trigger and uncertain POST outcomes cannot be ruled out; no exactly-once claim. The :18 observation cannot resubmit a possibly accepted POST. Trial must quantify duplicates, latency and missed slots.

Reference:
- https://developers.cloudflare.com/workers/configuration/cron-triggers/
- https://developers.cloudflare.com/workers/platform/limits/
- https://docs.github.com/en/rest/actions/workflows
- https://docs.github.com/en/rest/actions/workflow-runs

48 scheduled checks/day, at most 72 GitHub API requests/day. GitHub documents that scheduled workloads can be delayed or dropped; this explains a possible mechanism, not the cause of each missing window. Workers Free plan has a 10 ms CPU cap for cron; benchmark actual execution against that limit. No paid plan is required by this design but free-tier feasibility is not proven, and account quotas/terms can change. GitHub workflow compute and asset hosting costs are separate. No paid services or account changes authorized by this document.

## Setup (owner action required; not performed)

1. Review/merge relevant tested code. Use existing or new Cloudflare account on a free plan only after verifying terms and limits. Install a reviewed pinned Wrangler version locally, authenticate to your own account; do not send credentials through chat or commit them.
2. In GitHub create a short-expiry fine-grained token restricted to this repository. Actions read is sufficient for dry-run; Actions write is required to dispatch, with broader workflow privileges than this code uses. Store it as the Worker secret GITHUB_TOKEN. Never print token or commit it. Restrict repository access and revoke on rollback. 
3. From infra/scheduler, deploy the Worker with ENABLE_DISPATCH=false and verify scheduled logs; use wrangler secret put GITHUB_TOKEN (interactive prompt) in the same project. Deployment may initially fail checks until secret exists; configure before enabling triggers if using dashboard. No public route.
4. Verify dry-run decisions and CPU usage for at least 24 hours; confirm main workflow and branch identity. Only after review set ENABLE_DISPATCH=true in config and redeploy with properly scoped secret. Inspect accepted dispatch IDs in GitHub, duplicate frequency and public QA. API acceptance is not publication.
5. If errors/duplicates/limits occur, set ENABLE_DISPATCH=false, remove cron triggers (crons=[]), redeploy, and revoke token if discontinuing. Native GitHub cron remains best-effort. Do not relax freshness or integrity limits.

## Repeatable measurement

Run with authenticated gh CLI; obtain complete paginated workflow history for the interval, including every event on main:
```bash
gh api --paginate --slurp 'repos/JacZerin24/stormchase-os/actions/workflows/hrrr-live-publish.yml/runs?branch=main&per_page=100&created=2026-12-05T02%3A48%3A00Z..2026-12-17T04%3A48%3A00Z' > /tmp/hrrr-runs.json
python -m tools.hrrr_cadence_audit --runs /tmp/hrrr-runs.json --start 2026-12-05T02:48:00Z --end 2026-12-17T04:48:00Z --out reports/hrrr-cadence.json
```
Always capture the full closed interval for the publisher workflow and main, without restricting event or status. The CLI rejects missing rows, duplicate IDs, inconsistent page counts and captures at the 1,000-result search ceiling. Shorten the capture interval if capped. Matching the page counts does not prove the original API filters were correct; retain the query alongside the capture. The audit counts only complete :48-to-:48 windows; a completion outside its own start window is not a same-window success. No successful job can fill multiple windows. Reruns and source readiness need separate accounting; updated_at is a completion proxy, not a public timestamp.

Seven-day trial: target >=95% of eligible refresh windows served, independently verified public asset hashes/valid age, no silent stale data. Measure source readiness and actual publication timestamp separately, document missing observations, duplicate runs and failures. Do not infer public availability from workflow success. A trial that misses windows remains a failed or incomplete reliability gate.

## Remaining work

Implement stronger workflow-level duplicate suppression and deployment monotonicity (separate PR); investigate direct object storage and CDN, keeping web code deploys independent of data. External monitoring must eventually be independent of both scheduling systems.

## Serialized publisher duplicate-work guard — offline draft (December 23)

The read-only 24-hour Worker trial identified a real overlap candidate: one hypothetical :58 fallback would have preceded a successful native publisher in its slot. Both paths must converge on the existing workflow-wide serialization; workflow list success alone is not an independent proof of delivery or a lock. This draft adds a conservative preflight inside that same concurrency group. Only automatic main-branch scheduled runs and explicitly slot-tagged external fallback requests are eligible. Manual dispatch, pushes, non-main refs and a newly preferred valid hour continue normally. Invalid/expired explicit fallback inputs fail rather than being counted as success; a late native run uses its actual execution window, not a guessed scheduled time.

The guard first checks the public catalog headline for the inventory's exact preferred valid hour, then independently re-reads and verifies the full public catalog and hashes. Only positive evidence that the preferred target is already delivered, verified, within age limits, and inside the unchanged current clock window permits skipping the expensive acquisition, build and deployment steps. Missing/unknown/stale/failed evidence and probe timeouts continue the original publisher path. There is a 30-second whole-preflight cap; GitHub status alone, prior workflow success, legacy probe results and a catalog name alone cannot suppress data acquisition. A later manual rerun can investigate source revisions; the guard does not certify source version or model skill. This reduces repeated expensive work after successful publication but cannot guarantee exactly-once dispatch (e.g., stale CDN view, ambiguous POST or delayed native visibility).

The Worker dry-run remains disabled for dispatch. Its draft POST payload now explicitly includes canonical `fallback_slot`, matching a new optional input of the publisher. Review/merge the diagnostic correction #34 and verified-membership dependencies before this stack; reconcile any overlapping Worker/docs changes before integration. Do not deploy a slot-tagging Worker until the workflow input is confirmed present in reviewed main. No production update, credential creation, or live dispatch is authorized by this draft. Run a read-only dry-run with diagnostics, then test serialized race and expired/unknown evidence handling before requesting approval for live dispatch. No additional external lock provider is activated.
