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

### 10:30 UTC scheduled checkpoint

- All four exact-head CI workflows passed on cadence commit `3ed694ef5efe4f9542fd1b2d7e91677bd6dcae56`, including [cadence CI](https://github.com/JacZerin24/stormchase-os/actions/runs/50011514640).
- SC-R01C separate stacked draft: offline provider-neutral monotonic pointer contract, content-addressed readback, and a proposed ADR comparing Pages, R2 and S3. Six new offline tests; 33 selected Python tests passed together. No provider selected for production, no cloud account change, no deployment. The adapter, browser and scientific linkage are not verified; see `docs/ADR-0001-WEATHER-PUBLICATION.md`.
- Next: verify the stacked draft's CI; add independent observation classification for the seven-day gate without positing missing samples as upstream downtime.

### 12:30 UTC scheduled checkpoint

- SC-R01C original draft [#32](https://github.com/JacZerin24/stormchase-os/pull/32) head `f95a7f85e6ff3e2b5cc457cc50462461121d3ff1` passed [model CI](https://github.com/JacZerin24/stormchase-os/actions/runs/50032742168) and [Web CI](https://github.com/JacZerin24/stormchase-os/actions/runs/50032742290).
- SC-R01D added the offline public-window scorer and proposed trial protocol. New tests cover missing probes, older-but-fresh catalogs, unverified results, failure semantics, duplicate/late observations and synthetic seven-day coverage. 39 selected Python tests passed locally (six additional tests). No live observer was activated; no uptime or reliability-gate success was established.
- No change to production, paid resources, accounts or credentials. Next: review drafts with exact-head CI; resolve scientific payload linkage and idempotence in the publication prototype; then approve an independent bounded observation design before starting any live trial. Keep fallback dispatch disabled.

## 2026-12-23 target membership correction (UTC)

- Offline [SC-R01D draft #33](https://github.com/JacZerin24/stormchase-os/pull/33): corrected headline-only scorer/probe mismatch before any independent reliability trial. Probe reports every verified member, scorer checks exact target membership, keeps legacy results unknown, and exposes ahead/aligned/behind headline separately. Valid-age and hash acceptance remain unchanged. Local: 23 targeted probe/scorer tests passed, 0 failed, including a verified two-member catalog and legacy/malformed evidence. CI extended to cover the probe and scorer together. No monitor activated; no production reliability or model skill claim.
- This evidence interface is a prerequisite for duplicate-work suppression within serialized publisher runs, not an atomic lock. Next design a conservative skip only with positively verified preferred target from current slot; preserve manual runs and proceed normally on unknown, late or invalid evidence. Review separate workflow guard before integration and obtain explicit approval before deployment or dispatch activation.
