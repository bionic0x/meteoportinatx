# FORECAST-LEDGER-P0-A1 — Station-Aligned Prospective Verification

Specification v1.0, 2026-12-17. A1.1: opt-in structural contract only; **no campaign and no demonstrated skill**. Base main 4c4895f (#201 merged). G0 remains open pending deployment, permissions and real recovery. See [P0 ledger](FORECAST-LEDGER-P0.en.md).

## Invariants and scope

Extend the existing ledger; preserve v1 identities and bytes. Use `Ledger.add(..., schema=2)` or CLI `add-forecast --schema 2` / `add-observation --schema 2`. Legacy export stays v1; mixed export is v2; imports remain unattested. A1 records are excluded from legacy scoring and local A1 records block the old campaign counter. Use a separate private burn-in root. No adapter changes, automated capture or PORTUS acquisition in A1.1.

Do not confuse download with run time, requested location with grid centre, sensor elevation with NWP orography, absence with zero, derived values with direct measurements, a day with an independent episode, or CI with skill. Never retrospectively reconstruct a prospective forecast.

## A1.1 record contract

Existing v1 fields plus the following. All offset-aware times normalized to UTC. Initial variables: Pirineo temperature, hourly precipitation, gust; unknown fields rejected.

| Fields | Rule |
|---|---|
| campaign_id, station_id, site_id, station_version, station_manifest_sha256 | station identity, site_id = station_id, versioned catalogue |
| station_alt_m, lat, lon | actual instrument metadata; never copy POI coordinates to observation |
| aggregation, sample_at, source_window_spec_id | INSTANT T, SUM RR, MAX gust, exact UTC hour; sample_at = start for INSTANT and null otherwise |
| acquired_at, dataset_sha256, episode_policy_id | acquisition, evidence hash, episode policy |
| forecast_group_id, prediction_variant | NATIVE_RAW, RAW_PROVIDER_GRID, PROVIDER_DOWNSCALED, SYSTEM_OPERATIONAL, BASELINE_PERSISTENCE, BASELINE_CLIMATOLOGY |
| provider_run_at, provider_run_id, run_provenance, provider_available_at | VERIFIED with actual run identity/time; UNKNOWN with both null; NOT_APPLICABLE for non-NWP references |
| model_orography_m, model_grid_lat/lon, grid_distance_km, delta_z_m, vertical_reference | complete consistent grid metadata or all null/UNKNOWN; dz=station−grid; geodesic distance |
| correction_id, parent_forecast_id, config_sha256, code_sha256 | operational correction requires parent and version; hashes mandatory |
| reference_id, reference_cutoff_at, baseline | persistence/climatology cutoff no later than issue; raw comparison by variant |
| source_qc_code, qc_policy_id, source_published_at, source_timestamp, measurement_type | retain original QC; DIRECT for QC PASS; MF 0/1 accepted; 2/9/missing excluded |

Run (if known) ≤ availability (if known) ≤ acquisition ≤ issue ≤ capture < window start for prospectivity. Late capture remains HINDCAST. Structural metadata checks are not external attestation; A1.3/4 must resolve actual manifest, parent, run, reference and time-window evidence. No attribution of correction skill if grid/run unverified.

## A1.2 — Station catalogue

Freeze `docs/datos/ledger-a1/stations.v1.json`: official station ID/version, source/product, name, country, WGS84 coordinates, elevation/datum, terrain and geographic stratum, sensor height, variable window specs, QC policy, permission evidence, metadata hash and validity. Do not invent missing fields. Tentative 6–10 French and 2–3 Spanish stations subject to QC and permissions; otherwise restrict conclusions to the French coverage.

## A1.3 — Capture

For same run/location freeze provider output without elevation downscaling (Open-Meteo elevation=nan if supported), provider station-adjusted output, actual operational value. NATIVE_RAW only if proven. Preserve per-model returned grid metadata. Unknown run must remain unknown, not local issue time. Correct current POI-coordinate copy and run-time substitution in ledger_pirineo before A1.

## A1.4 — Windows, QC, references

T/QT instant at t in [t,t+1h); RR1/QRR1 previous-hour sum [t−1h,t), retain original boundary convention. FXI3s and corresponding QC require verified dictionary and matching NWP maximum, not automatically equivalent to historical FXI. Do not turn negatives into zero or disaggregate maxima. Deaccumulate within same run, reject gaps/resets. UTC/DST/year tests. Daily MF archive is delayed and revisable; do not pretend real-time persistence. Freeze baseline raw model, prior available QC persistence and pre-campaign climatology, with original hashes and cutoff. Resolve real reference and parent IDs before scoring.

## A1.5 — Scoring

Extend existing scoring, stratified by campaign/catalogue, variable/window, variant, model, station/terrain, lead and threshold. BSS only on identical probabilistic reference pairs; undefined if reference BS=0. Reliability with denominators. Null = complete QC observation below threshold, not missing data. Fixed all-weather sampling; proposed RR≥1/5mm/h and gust≥15m/s, ≥10 complete null days for exploration only. Meteorological blocks via linked immutable classification, not rewriting forecasts; proposed 48h no-signal separation with synoptic review. Block bootstrap subject to sufficient sample. No dynamic weights.

## A1.6 — Gates and start

G0: #201 deployed, PORTUS withdrawal verified, authorized durable storage and external restore with matching hashes. Delete only disposable test copy. G1: frozen catalogue, QC/licences, windows and physical representation. G2: same-run variants, reference cutoff, identities, hashes and immutability. G3: 72h prospective capture, ≥80% planned slots per primary station/variable, no chronology/unit errors, real QC pairs/nulls if present, exclusions and recovery. Allow delayed observations to mature (proposed up to 7 days, verify latency). Burn-in excluded from campaign. Immutable start receipt with G0–G3 evidence, time, hashes, cadence, policies and references. Incompatible changes require a new campaign. Existing operational criteria: 90 days/2160h, ≥80% coverage, max gap 48h, ≥20 distinct paired observations over ≥10 days, external restore; not evidence of skill.

## Tests and exclusions

A1.1: identity/variants/dz, unknown run, chronology, units/aggregation, QC, future reference, replay/conflict, bundles, legacy compatibility, campaign/scoring hold. Subsequent PRs: actual catalogue/datum/permissions, same run, parent/reference verification, window alignment, RR reset, gust aggregation, DST, QC revision, nulls, blocks, BSS zero, gate and live capture/recovery. No alert changes or new outflow engine in A1.

Product documentation to verify: https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires ; https://open-meteo.com/en/docs .
