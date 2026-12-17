# Pyrenees route planner (`/pirineo/ruta/`)

**Language / Idioma:** [Español](RUTAS-PIRINEO.md) · English

Overlays the forecast on the **estimated position** along a GPS track using departure time and pace. Status: **MVP, eastern Pyrenees only, tested with synthetic data and a real published-grid fixture**.

## What it does

1. Upload a **GPX** (or use the synthetic demonstration route) and choose departure time and pace.
2. The track is resampled approximately every 200 m. Each point receives an **estimated time** (Tobler × factor + breaks, or recorded track times) and a **window** of ±15% of elapsed time.
3. The forecast grid is interpolated at each point and time (bilinear in space; linear in time; accumulation in three-hour blocks).
4. **Each hazard is assessed separately:** rain, wind (gust), snow and cold (wind chill). Results appear in a summary, terrain map, profile with hazard bands and segment table.

## Privacy (design requirement)

- The GPX is read and processed **in the browser**; it is not uploaded or stored (including in `localStorage`).
- The page uses no third-party fonts or tiles: the only requests are for the site's own public JSON (`core`, `dem`, `grid`).
- `tests/test_route_page_browser.py` checks this in real Chrome: zero external requests, no requests after uploading a track, no track in URL or request body, only `GET`.

## Project principles applied

- **Fail closed.** Outside the grid or 48-hour horizon, with missing data or an invalid grid, the result is *no data*, never “no risk”. The page says so and uses striped grey.
- **One indicator per hazard**, no overall score.
- **Time windows**, not exact times.
- **Context ≠ observation.** This tool does not issue warnings or change engine levels.
- **Thresholds without official provenance** are declared `UNVERIFIED` or `ORIENTATIVE` in `THRESHOLDS` (`src/route_engine.js`).

## Input data

Pyrenees `grid.json` (model `OM_MODELS[0]`, 0.05°, three-hour step, 48 h), expanded in this version with `dew_point_2m` and `wind_speed_10m`, plus `paso_h` and `acumulado` declaring accumulation semantics: the block timestamped `t_k` sums hours `k..k+2` and covers `(t_k − 1 h, t_k + 2 h]`. It also uses `dem.json` (~440 m terrain) and `core.avisos` (listed without geolocating them on the route).

## Physics (and parity with Python)

- **Temperature at track elevation:** a lapse rate is derived using cell altitude and model freezing level; if it is 3–9 K/km it is used, otherwise 6.5 K/km is used and the profile is marked uncertain (possible inversion).
- **Phase:** same rule as `pirineo.snow_frac` (ramp on wet-bulb temperature centred on 0.7 °C, width ±1 °C; uncalibrated HYPOTHESIS), using dew point at track elevation assuming constant dew-point depression. JS↔Python numerical parity tests in `tests/test_route_engine.py` (solid fraction, wet bulb and DEM).
- **Snow:** mm of water equivalent; no conversion to cm (snow-to-liquid ratio varies).
- **Gust:** maximum of the two adjacent model outputs. On ridges and passes (DEM, 1.5 km ring, ≥150 m above surroundings), users are warned actual gusts may exceed the model; no invented factor is applied.
- **Cold:** wind chill (JAG/TI, T ≤ 10 °C and wind > 4.8 km/h).

## Not assessed (declared on the page)

Thunderstorms and lightning, fog and visibility, **flooding and watercourse crossings**, avalanches and ground snow conditions. Sources (CAPE, hydrology) are missing and no indicators are invented.

## Known limitations

- One deterministic model, no probabilities; three-hour temporal resolution dilutes brief showers.
- Grid domain: AROME HD 42.30–42.80 N (42.65 N without the northern extension), 1.45–2.20 E (Cerdanya, Capcir, Andorra and surroundings). The central Pyrenees and Huesca Pyrenees are outside it and marked no data.
- Activity factors (1.0 / 0.75 / 1.7 / 0.6) are indicative and uncalibrated.
- Rain and snow level cutoffs are recalled from usual conventions and have not been checked against the official glossary.
- **Real grid checked (2026-12-08)** using the published `grid.json` (fixture in `tests/fixtures/`): 128 cells in latitude-major order, 7 variables, 16 three-hour blocks (48 h), UTC times. However, in the real model **`freezing_level_height` is empty** in every cell, and `snowfall` is empty too (it is a 3-hour sum that becomes null if one hour is missing; without the raw response it is unknown whether the model does not provide it or an hour is missing): the engine always uses 6.5 K/km ("standard" profile, not freezing level), and the last rain block is incomplete (UNKNOWN, not zero). The raw Open-Meteo response could not be stored: the single test request returned 429.
- Check Open-Meteo terms if the site receives intensive public use (observed limit: 10,000 requests/day per IP).
- GPX only in the MVP.

## Real grid, quota, daylight saving and performance (issue #32)

- **Quota (429):** if Open-Meteo answers 429, `src_grid_om` raises and `build()` publishes `{"status": "error: …"}`, which the engine rejects ("Rejilla inválida") and the page shows as an error: it **fails closed**; the error body is never published as a grid. With a local cache under 6 h the previous grid is served and flagged; the Pages deployment has no grid cache, so a 429 leaves the planner without data until the next cycle. Tests: `tests/test_route_grid_contract.py` (`QuotaExhausted`, with the real 429 response).
- **Daylight saving:** the grid is requested with `timezone=UTC` and the engine works in UTC milliseconds; local time (`Europe/Madrid`) is applied only for display. Tests for March and October 2026: real three-hour blocks, no duplicated or missing local hours, and a grid with a repeated local hour is rejected.
- **`grid.json` size (2026-12-08):** 69,303 B uncompressed; 13,638 B transferred with gzip (GitHub Pages serves it compressed).
- **Engine time (Node 22, 4-core container, 30 runs, median / p95):** `JSON.parse` + `createGrid` 0.4 / 0.7 ms; reading and preparing a 2,500-point GPX (~170 km, 859 samples) 3.0 / 7.7 ms; `evaluateRoute` + `summarize` 6.1 / 15.3 ms.
- **Not measured:** performance on a real phone (CPU, mobile network and browser). The Node figures are an indicative lower bound, not a mobile measurement.

## Next phases

1. TCX/FIT and ensemble probabilities along the route; extend the grid to central and Huesca Pyrenees.
2. Hydrology: watercourses from DEM, track crossings and upstream accumulated-rain indicator (not a hydrological warning).
3. Accounts, saved routes and shareable links (the phase with the greatest privacy implications).

## Verification

`node tests/test_route_engine.cjs` (22 tests) · `python3 -m unittest tests.test_route_engine tests.test_route_grid_contract tests.test_route_page_browser`. The browser test is skipped without Node, Playwright and Chrome.

**Grid contract hardening:** exactly 48 consecutive UTC hours are required. Missing, short or invalid series remain null, including freezing level and incomplete precipitation blocks. A 429 is not retried by the shared HTTP client. No extra model request is made to fill missing freezing levels; the existing standard lapse-rate fallback remains an explicitly uncertain estimate.
## Pages grid verification

AROME HD uses two 64-cell batches and an optional 48-cell northern extension. Each must share the same 48 UTC hours.
If the base grid is unavailable, Pages can reuse the same export’s hourly ICON-EU surface grid at 0.08°.
The planner identifies the model and grid spacing. Missing hours invalidate precipitation totals. Providers are never spliced.
Without a valid grid the planner declines to evaluate the route.
