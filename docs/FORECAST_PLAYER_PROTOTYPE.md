# SC-M02 — Archived numerical-model player prototype

Research branch, not an operational deployment. Related #37–40 and #31.

## Run / inspect

From the repository root, install the existing pinned model dependencies (Python 3.12), then:

```sh
python -m pip install -r pipelines/requirements-hrrr-pinned.txt
python -m unittest pipelines.tests.test_rrfs_refs_inventory pipelines.tests.test_forecast_player_archive -v
node --test web/tests/forecast-player.test.mjs
python -m pipelines.forecast_player_archive --out web/public/forecast-player/data
python -m http.server 4173 --bind 127.0.0.1 --directory web/public
```

Open http://127.0.0.1:4173/forecast-player/. Use a local HTTP server, not a file:// URL; the player fetches the archive and verifies each image SHA-256 using browser Web Crypto. An existing output directory is rejected; retain immutable results and use a fresh path for a new experiment. The Actions artifact includes the standalone player and its generated assets: extract, serve the directory containing forecast-player/ and open forecast-player/. No NOAA requests occur during playback.

## Scope and semantics

- Fixed archive: Dec 24 2026 00 UTC, F003/F004/F005, Southeast/Gulf Coast 87–78 W and 28–34.4 N. Six series, 18 requested frames: HRRR/RRFS 2m temperature and simulated composite reflectivity; REFS neighborhood REFC >40 dBZ and hourly max 2–5 km UH >75 m²/s².
- Source-specific key listing/index checks plus one bounded message per field; reuse each source index across the two products. Common metadata for model, cycle, valid time, lead, sector, product/units/statistic, source/asset hash and coverage. GeoTIFFs and PNG overlays accompany labeled preview imagery. The first player uses labeled raster previews, not a full MapLibre basemap; one fixed sector and one cycle only. Zoom is raster zoom, not independent detail.
- All products share the existing native-coordinate nearest-neighbor QA path with 16 registered reference pixels per successful field. That is same-source QA, not an independent decoder, observation verification, or validation of REFS radius and member composition.
- Missing/failed data represented explicitly in catalog. Viewer validates identity/timestamp, source, expected file name and image hash. Missing frame is never swapped with another cycle or product. User selects available series, frames, playback range, speed and loop; keyboard arrows/space and zoom are provided. Playback uses one bounded image request at a time and no prefetch.
- No production integration, paid services, or automated update scheduling. Review exact-head results, visually inspect screenshots, verify independent scientific reference products and then add the actual geospatial viewer and synchronized comparisons. Live data requires SC-R01 and separate model-specific cadence testing.
