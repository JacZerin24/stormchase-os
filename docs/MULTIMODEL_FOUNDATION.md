# SC-M01 — Multi-model forecast foundation

Status: proposed source qualification and architecture milestone, 2026-12-24. No new production model feed, storage, scheduler, credentials, or expenditure authorized. SC-R01 (#31) remains the production reliability gate. Source discovery and offline design can proceed in parallel without changing the deployed HRRR pipeline.

## Official source evidence
Reviewed 2026-12-24:
- NWS Central Operations RRFS inventory (updated Dec 1): https://www.nco.ncep.noaa.gov/pmb/products/rrfs/
- NWS Central Operations REFS inventory (updated Dec 1): https://www.nco.ncep.noaa.gov/pmb/products/refs/
- NOAA NODD operational RRFS/REFS bucket: https://registry.opendata.aws/noaa-rrfs-ops/ — s3://noaa-rrfs-ops-pds, us-east-1, anonymous listing documented. The old prototype bucket is no longer updated. Registry date text predates the final Nov 3 implementation; see SCN 26-47 termination confirmation and SCN 26-48 for implementation. The registry describes CC0 and requests NOAA attribution; modified data must not imply NOAA endorsement.
- Candidate NOMADS production directories: https://nomads.ncep.noaa.gov/pub/data/nccf/com/rrfs/prod/ and https://nomads.ncep.noaa.gov/pub/data/nccf/com/refs/prod/ . Direct listing was not accessible in this review. Do not infer availability, latency, or exact object keys from documentation alone.

NCO documents deterministic CONUS pressure-level and 2-D files on a 3 km Lambert conformal grid, plus subhourly output. Its CONUS patterns include rrfs.tCCz.2dfld.3km.fFFF.conus.grib2 and matching .idx, directory rrfs.YYYYMMDD/CC. NCO documents REFS ensemble product filenames refs.tCCz.PTYPE.fFF.conus.grib2 plus .idx (confirm actual lead width; inventory uses inconsistent FF/FFF notation), with product families prob, mean, sprd, pmmn, lpmm, avrg, eas and ffri. RRFS hourly short forecasts and six-hourly extended cycles are distinct; do not assume every file or field appears every hour. REFS is an ensemble product, not a deterministic run. Confirm exact available lead windows, members and products from live metadata.

## SC-M01A — Read-only source discovery
- [ ] List the operational bucket with anonymous HTTPS/S3, bounded prefix and response size; capture real exact RRFS and REFS keys for one recent completed synoptic cycle. Check a non-synoptic cycle separately. Record HTTP, observed UTC and listing limits. Keep provider fallback explicit; no retry storm.
- [ ] Fetch one small actual index per selected family. Record source URL, object size, cycle, lead, domain, index record identities, byte offsets and time windows. Compare inventory to official catalog. Missing field is unavailable, not zero.
- [ ] Initial targets: RRFS 2-m temperature as transport/control; REFC, SB CAPE, 0–1 km SRH, hourly 2–5 km UH where present. REFS official reflectivity or UH exceedance product (one threshold and time window), ensemble mean and spread later. Inventory is not proof of valid GRIB values. No exact probability threshold assumed until source-confirmed.
- [ ] Acquire just one small indexed GRIB message from each new source with verified HTTP Range, bounded transfer and checksum; record actual parameter, units, level, step, grid/CRS, missing bitmap and independent reference values. No full-domain bulk downloading by default. Report failures and source timing separately.

## SC-M01B — Common contract, model-specific adapters
Keep HRRR behavior intact. Reuse generic GRIB inspection, immutable asset checks, and rendering only after testing; do not infer grid or file naming compatibility. Design a normalized record keyed by model/system and version, provider, domain/grid, run UTC, valid UTC, lead, valid interval, parameter/level/units, statistic, threshold/operator, neighborhood and accumulation/window, ensemble composition/count (if available), source URI, observation timestamp, source hash and derived asset hash. Unknown semantics must stay unknown; reject ambiguous products for display. Separate deterministic, member, ensemble mean/spread, probability and other derived statistics. Distinguish native grid from display grid. Pair deterministic comparison at common valid time and compatible physical definition; disclose runs/leads and resampling, do not compare dissimilar intervals. Do not count HRRR and REFS as independent evidence without checking ensemble composition. Model UH/reflectivity probabilities are not calibrated tornado occurrence probabilities.

- [ ] Offline fixture tests for valid/invalid metadata, cycle rollover, missing fields, mismatched units/intervals, ensemble statistics, probability scale/threshold, stale and partial states. Add independent decoded reference comparisons before real data promotion.
- [ ] Implement separate source adapters with shared bounded download/validation pipeline and per-product cadence/freshness policy. No weakening HRRR current age gate.
- [ ] Benchmark acquisition bytes, compute, cache, publication latency and estimated serving costs for one field each. Use no new paid resources without approval.

## SC-M01C — Narrow vertical slice (after source qualification and SC-R01 production gate)
- [ ] Produce same-valid-time regional HRRR and RRFS temperature maps and one REFS product with a fully sourced legend, independent geographic/numeric QA and immutable manifests. Keep experimental/archive labels until reliable current publishing is established.
- [ ] Add model selector, run/valid controls and model-specific availability/error status in UI only after validated assets exist; REFS products in distinct ensemble panel. Browser QA desktop/mobile.
- [ ] Expand to convective fields only after per-field independent reference checks and measured reliability. Assess multi-model scheduling, storage and bandwidth before expansion; preserve seven-day HRRR reliability target >=95% eligible windows, report each model's expected cadence separately. No public operational reliability claim without independent measurement.
- [ ] Subsequent release: same-valid deterministic comparisons, ensemble guidance/uncertainty, and independent forecast verification before chase-target claims.

## Immediate review sequence
1. Continue SC-R01 diagnostic read-only deployment and HTTP failure investigation, review drafts #32, #33, #35 against main; no external dispatch until separately authorized and duplicate safeguards verified.
2. Execute M01A read-only source discovery on a suitable network-enabled runner; store small sanitized index/metadata fixtures, not GRIB bulk archives.
3. Implement M01B in a separate reviewed PR. Do not deploy new model assets or merge scheduler changes with this plan.
