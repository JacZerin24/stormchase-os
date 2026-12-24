# StormChase OS — Master product vision and recovery plan

Status: proposed development plan, not an operational service. Multi-model foundation proposal: [SC-M01](MULTIMODEL_FOUNDATION.md) (2026-12-24). Checkpoint: main 4387233f7fd52d31a0559ecde9d82de9d4958a4e, audited 2026-12-16.

## Product vision

A single professional, map-first desktop/mobile storm-chasing workspace from extended-range planning to day-of mesoscale analysis, chase selection, live navigation and retrospective verification. Integrate meteorology and geographic practicality without implying a safe route or guaranteed tornado interception.

| Workstream | Current evidence | Next acceptance gate |
|---|---|---|
| Foundation | React/MapLibre, SPC categorical Days 1–3, NWS TOR/SVR polygons | Real browser, official geometry/revisions, error/freshness and mobile QA |
| Model intelligence | Regional HRRR 2-m T publisher; seven archived convective maps; 69 matched source index fields in a sampled run | Reliable delivery first, independent bitmap/numerical checks, then live REFC/UH/CAPE/SRH and valid-hour animation |
| Foundational multi-model guidance | HRRR pilot; operational RRFS/REFS source catalogs documented; RAP inventory research | Qualify actual RRFS/REFS data in parallel with SC-R01; shared model contract and separate adapters before expanding live HRRR-only fields. RAP remains optional. |
| Soundings and upper air | Wind-only research primitives | Real RAOB/model profiles, independent MetPy verification, thermodynamics and interactive Skew-T/hodographs |
| Severe-weather center | Categorical overlays; probability/CIG schema research | Product semantics and geometry, watches/MDs, warning lifecycle |
| Live operations | Not established | NEXRAD/MRMS, GOES, surface and mesoscale observations, storm motion and uncertainty, source-specific latency |
| Geographic intelligence | Not established | Road graph, terrain, canopy, viewsheds, road classes/closures, lawful observation areas and uncertainty |
| Chase targeting | Not established | Separate meteorological and practicality indices; transparent baselines, event-grouped/temporal/geographic holdouts and calibration before probability claims |
| Personal chase and replay | Not established | Mobile GPS with consent, offline/stale behavior, logs, historical data available at decision time, forecast verification |

## SC-R01: recovery before expanding

Evidence from latest 100 runs in December 4–17 UTC: publisher 26/26 successes, median execution interval 11.32 h and maximum 21.4 h; inventory monitor 24/24 successes, median 12.08 h; public QA 29/50 successes. Three December 16 CST failed QA jobs reported stale or excessively future-dated forecasts. The subsequent successful December 17 UTC public probe verified files and timestamps. These are execution samples, not an uptime measure.

- [Failed QA](https://github.com/JacZerin24/stormchase-os/actions/runs/49953747034)
- [Successful publisher](https://github.com/JacZerin24/stormchase-os/actions/runs/49962528059)
- [Successful public QA](https://github.com/JacZerin24/stormchase-os/actions/runs/49962768788)

P0: structured diagnostics, no relaxation of three-hour valid-age gate; quantify expected vs actual scheduled windows and source/processing/deployment timing. Evaluate independent scheduler using least-privilege credentials held outside Git, idempotent per-cycle dispatch and explicit failure reporting. GitHub cron remains best-effort; an external trigger is not a proven cure until measured. No provider purchase or credential creation authorized by this plan.

P1: address telemetry push errors without force writes; prevent concurrent/stale Pages deployments from rolling back catalogs. Review action/runtime upgrades in a separate tested PR; optimize frontend bundle with measurements. Reconcile issues #2, #12–15 without closing scientific gates.

Proposed recovery gate: seven days of independent measurements covering expected hourly windows; at least 95% of eligible hourly refresh windows served, no silent stale displays, integrity checks for each publication, and explicit exclusions/denominators for verified upstream unavailable cycles. Report source latency, publication latency, scheduler gaps and public freshness separately. Do not equate success among executed jobs with reliability.

## Subsequent development

1. Decouple model asset publication from website deployments; assess object storage/CDN, external scheduler, resource caps and cost at expected traffic. Keep GitHub authoritative for code, CI and docs. No paid commitment before budget and approval.
2. Build the shared HRRR/RRFS/REFS forecast center and official SPC/NWS data QA, starting with a narrow verified multi-model slice. See [SC-M01](MULTIMODEL_FOUNDATION.md); source qualification may proceed during SC-R01, but new production publishing waits for reliability and scientific gates.
3. Add live radar, satellite and mesoscale analysis, then forecast-object and observed-storm tracking with distinct labels.
4. Add terrain/road intelligence and mobile navigation context, never promise safe routes.
5. Develop and independently validate chase-target methods, historical replay and personal chase tools.

Each slice requires tests, source/units/time/geometry provenance, explicit errors, reproducible evidence and reviewed deployment. Forecast skill is separate from data integrity. Preserve the original charter's scientific and safety standards.
