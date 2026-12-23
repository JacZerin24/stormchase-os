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

48 scheduled checks/day, at most 72 GitHub API requests/day. GitHub documents that scheduled workloads can be delayed or dropped; this explains a possible mechanism, not the cause of each missing window. Workers Free plan has a 10 ms CPU cap for cron; benchmark actual execution against that limit. The design targets the Free plan, but free-tier feasibility is not proven, and account quotas/terms can change. GitHub workflow compute and asset hosting costs are separate. No paid services or account changes authorized by this document.

## Setup (owner action required; not performed)

1. Review/merge relevant tested code. Use existing or new Cloudflare account on a free plan only after verifying terms and limits. Install a reviewed pinned Wrangler version locally, authenticate to your own account; do not send credentials through chat or commit them.
2. Start with no GitHub credential at all: public workflow history supports anonymous GET. Shared-IP rate limits can still produce read failures; do not silently retry or enable dispatch to bypass them.
3. From infra/scheduler, deploy with ENABLE_DISPATCH=false (the committed default). The Free plan must be confirmed in your account. Verify the Worker has no public route and only the two UTC cron triggers. Run `node --test worker.test.mjs` locally first. Deploy with a reviewed Wrangler installation using `wrangler deploy` from this directory; inspect Cloudflare Observability for scheduled invocations.
4. Verify dry-run decisions, missed triggers, HTTP errors and actual CPU usage for at least 24 hours (48 expected checks). Only after review create a short-expiry fine-grained GitHub token restricted to this repository, Actions write permission, and store it using `wrangler secret put GITHUB_TOKEN` (interactive prompt). Never send it through chat, print it or commit it. Actions write confers more privileges than this Worker needs. Enable ENABLE_DISPATCH=true only after approval and redeploy. The versioned 2026-03-10 API documents a 200 response with the workflow run ID; 204 compatibility is retained, and malformed receipts fail as ambiguous without blind retries. Inspect dispatch IDs, duplicate frequency and public QA. API acceptance is not publication.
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

## Cloudflare runtime compatibility correction

December 17 CST: the first observed scheduled invocation failed before sending its API request because the dashboard runtime rejected `redirect:"error"` without the fetch_redirect_error compatibility flag. The owner reported that the dashboard flag search had no matching option. Use `redirect:"manual"` for both requests; the existing GET and POST status checks reject redirects without following them. Regression tests cover GET and POST redirects. Keep dispatch disabled and restart the observation period after the first successful corrected invocation; actual deployed behavior remains to be verified. See https://developers.cloudflare.com/workers/runtime-apis/fetch/.

## December 18–19 dry-run outcome and next correction (reviewed December 23 UTC)

The first fixed 24-hour dry-run window (December 18 04:58 through December 19 04:58 UTC, exclusive) has been independently preserved. All 48 nominal invocations were observed, with 22 successful checks and 26 failures at the GitHub run-list API (HTTP 403). The :58 trigger produced 12 hypothetical candidates and 12 errors; the :18 trigger observed seven windows, skipped three successful native runs and failed 14 checks. One candidate preceded a successful late native run in the same calendar slot; this demonstrates possible duplicate work, not an actual duplicate dispatch. No live dispatch was attempted. The error status alone does not identify a rate limit or missing permission, and these invocation results do not measure public forecast availability.

The next offline correction records a bounded allowlist of HTTP status, numeric rate-limit/retry headers, constrained request ID, authentication presence (never credential value), and classified error type; successful listing decisions also retain comparable rate-limit metadata. Error bodies are sampled only up to 2 KiB/16 reads to classify a known message; neither raw body nor arbitrary headers are logged. 403 without evidence remains unclassified. On a dry-run error, fail closed without POST or blind retry; preserve the failed invocation and its structured diagnostic. The nine added tests exercise primary/secondary limit, permission, 401/429, unknown/malformed/oversized response, dispatch failure, success metadata and the scheduled handler. Existing dry-run and deadline checks remain intact. All 34 scheduler tests passed locally on Node 24.24.0; deployed CPU, actual header availability and CI remain to be verified.

Next owner-approved deployment must remain read-only with ENABLE_DISPATCH=false. Confirm actual auth presence and errors from a small bounded observation, then use a reviewed read-only credential only if evidence justifies it (never commit or log credentials). Resolve duplicate-work prevention inside the publisher's serialized workflow independently of REST visibility, and repeat the 48-check dry run. Do not activate dispatch until both failure and duplicate gates pass, including rollback and independently monitored publication checks. Source: [GitHub REST troubleshooting](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api) and [rate-limit handling](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api).
