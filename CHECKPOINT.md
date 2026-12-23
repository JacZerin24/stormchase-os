# StormChase OS development checkpoint

## 2026-12-17, first overnight review (UTC)

- Review base: draft [PR #30](https://github.com/JacZerin24/stormchase-os/pull/30), prior head `66f76c831a5e6447c4175e6e4cf21aa5633ec8aa`, production branch `main` at `4387233f7fd52d31a0559ecde9d82de9d4958a4e` at start. No merge, deployment, external scheduler activation or resource purchase.
- SC-R01A: matched the public candidate/catalog to the publisher contract and sampled live metadata for 03 UTC December 17. Public acceptance now verifies HRRR 2 m temperature, model (not observation) semantics, region/CRS, source checksum shape, and agreement between timestamp metadata; no redirected fetches. Rechecking the same immutable snapshot keeps its original source observation, not the new poll time. The 3 h stale and 1 h future thresholds are unchanged. The source timestamp is when the inventory was observed, not when NOAA published it; hashes verify delivered bytes against the manifest, not forecast skill.
- Verified the previous commit's four successful CI workflows. Local regression: 51 selected Python tests passed with pinned model dependencies and the original 13 Worker tests passed. This is not browser or operational verification.
- [Issue #31](https://github.com/JacZerin24/stormchase-os/issues/31) remains open. The [failed QA log](https://github.com/JacZerin24/stormchase-os/actions/runs/49953747034) confirmed failure on the public age gate but used the old combined stale/future message. [Publisher run](https://github.com/JacZerin24/stormchase-os/actions/runs/49962528059) shows a separate successful deployment. The earlier 24/290 same-window statistic is workflow cadence, not public uptime; do not infer unobserved windows were upstream failures.
- Next: verify exact-head CI, then address SC-R01B history completeness and cross-window duplicate risk while leaving dispatch disabled. Follow with SC-R01C provider-neutral publication ordering and evidence-backed provisional ADR; no provider activation, credentials or irreversible commitment. The seven-day independently monitored reliability gate has not been measured.

### Verified follow-up before the first scheduled overnight wake

- Provenance commit `47310408088551ca4221398586392447563a2336`: exact-head [Model CI](https://github.com/JacZerin24/stormchase-os/actions/runs/49984915594), [Web CI](https://github.com/JacZerin24/stormchase-os/actions/runs/49984915660), [scheduler CI](https://github.com/JacZerin24/stormchase-os/actions/runs/49984915740) and [NOAA smoke](https://github.com/JacZerin24/stormchase-os/actions/runs/49984915647) all succeeded.
- Independent live HTTP probe at 05:35 UTC: newest forecast valid 03:00 UTC, age 2.583 h at start; 37 verified public responses (catalog plus 6 manifests and 30 hashed assets); no failure. One successful sample, not a browser verification or uptime estimate.
- SC-R01B first slice: made the second scheduled check read-only, confined dispatch start to the first minute after the :58 trigger, put an 8 s timeout on each request, and prevented expired triggers from calling GitHub. All 18 Worker regression tests passed locally. The Worker is still undeployed and disabled by default; native cron races and repeat delivery of the same trigger require more evidence.
- Next review: verify exact-head CI for this slice; finish cadence-history completeness classification without relabeling the prior 24/290 sample, then start the provider-independent publication guard/ADR. See [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) and [Workers Free limits](https://developers.cloudflare.com/workers/platform/limits/#cpu-time). Free-tier CPU remains unbenchmarked on the provider.

### 08:30 UTC scheduled checkpoint

- The four workflows on scheduler guard commit `f56c235a46f5f41eb5ed295cf2e0fd4047676820` succeeded, including [scheduler CI](https://github.com/JacZerin24/stormchase-os/actions/runs/49985053534) and [model CI](https://github.com/JacZerin24/stormchase-os/actions/runs/49985053517).
- The cadence CLI now refuses incomplete or capped GitHub captures. All 11 cadence unit tests passed locally. A fresh read-only query scoped to the publisher workflow and main, with the full closed interval and no event or status filter, matched GitHub's total of 24 unique runs. Reproduced **24/290 (8.28%)** same-window successes and **266/290** windows with no run created in the returned workflow history. This does not establish public uptime, NOAA readiness, or why runs were missing.
- No deployment or scheduling change. Next priority: SC-R01C, draft provider-neutral monotonic publication and compare optional storage without activating a provider. Keep PR #30 in draft and the external scheduler disabled.

### P0 pre-merge independent review (December 17 UTC)

- Reviewed exact-head CI for 3ed694ef5efe4f9542fd1b2d7e91677bd6dcae56: all four workflows passed before new changes. Added token-free public dry-run, versioned dispatch receipt evidence, tighter dry-run deadline classification, wider publisher unit CI coverage, and a frontend-only ordinary Pages push trigger. See docs/SC-R01-P0-REVIEW.md. New head requires CI verification; owner approval and external dry-run setup remain separate. No paid resource, credential, production merge or scheduler activation.

## 2026-12-23 scheduler reliability recovery (UTC)

- Reviewed existing draft #34 at `8013361f62ffd17c1f25b1fbeebbd842e55ad9b1`, main `6492bdc4bb157458edae922d2c544e66fc67f9cb`. Main is unchanged by this candidate. The owner had separately deployed a read-only Worker; there was no live fallback dispatch.
- Preserved/reconciled the first complete observed 24 h Cloudflare dry run: 48/48 expected invocations, 22 successes, 26 GitHub run-list HTTP 403 failures; 12 hypothetical :58 candidates. A late native run followed one candidate. HTTP 403 cause not yet established. No uptime conclusion.
- This candidate introduces bounded structured diagnostics, including safe header values and recognized error categories, while retaining no POST retry, no raw error body logging and fail-closed checks. Actual local test: `node --test infra/scheduler/worker.test.mjs` 34 passed, 0 failed (Node 24.24.0). No Cloudflare deployment or credentials changes. See [scheduler recovery](docs/HRRR_SCHEDULER_RECOVERY.md).
- Next: inspect exact-head CI, independently review diagnostic code, obtain owner approval for a read-only diagnostic deployment, and design/test workflow-level duplicate prevention before enabling any live dispatch. The prospective 7-day reliability gate remains untested; no public forecast-science validation claimed.

### 21:09 UTC diagnostic deployment preflight

- Owner approved PR #34 and a read-only diagnostic Worker deployment. PR #34 merged at `9d883c765604496d5447b2fa3bc0a2f9628303d6` after exact-head scheduler and Web CI passed. No web or publisher push-path files changed.
- Cloudflare preflight confirmed `ENABLE_DISPATCH=false`, no GitHub token or connected binding, both existing Cron triggers, and active rollback version `3e36cd8f`. The exact merged source was staged but the deployment was blocked: Cloudflare's JavaScript editor reported TS2339 for an added property on `Error`. No deployment was performed; previous version remains active.
- This follow-up constructs the error with `Object.assign` so the structured diagnostic is inferred without changing the runtime shape or weakening checks. All 34 scheduler tests passed locally on Node 24.24.0. Require exact-head CI and clean Cloudflare editor diagnostics before any approved read-only deployment. No credentials, dispatch enablement, scheduler changes, or new dry-run collection until deployment is verified.
