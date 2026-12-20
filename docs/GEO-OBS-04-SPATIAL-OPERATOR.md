# GEO-OBS-04 / Spatial Observation Operator (SOO) v0.1

Research only, target release/0.8.0-dev. No schedule, scoring, operational state/weight change, credentials or new processing jobs.

## E0 / NDSI–SCL disagreement

Frozen aggregate source: docs/datos/geo-obs/openeo-s2-grandvalira-output-audit-20261219.json, blob 27a02fea251b7e0509f851e51d74cd7d38ce5c78. Native contrast run 50520100322 verified archive SHA256 7a0315af7081908a45c84c65c3c8741631398ac332b9c17d6323b30ebfdf22a0. At threshold 0.4: both=3, SCL11 only=31, NDSI only=0, neither=66. Jaccard 3/34, agreement 69/100 dominated by the 66 neither; **not** accuracy. SCL11 mean BOA ratio 0.07675, SCL4 -0.62153, SCL5 -0.46617. The source receipt is an aggregate, not a new raw replay.

Official Sen2Cor uses TOA multispectral threshold tests and confidence masks, whereas this pilot is a single BOA green/SWIR ratio. See https://sentiwiki.copernicus.eu/web/s2-processing and https://sentiwiki.copernicus.eu/web/s2-products. Identical native/output radiometry excludes the double-offset hypothesis in this AOI but cannot prove class correctness. Test TOA vs BOA and native 20m B03 vs 2x2 mean, SNW/CLD, solar/view geometry, terrain/shadows, canopy and independent observation. Wet/dirty/mixed snow is a hypothesis, not a finding. Fixed thresholds 0.0–0.6 in 0.1 increments are sensitivity-only, never select on SCL or on this AOI. Do not equate any threshold with FSC or SWE.

Private replay: extract verified contrast.json from original ZIP (do not overwrite originals). Run:
```sh
python scripts/geo_obs_ndsi_scl_audit.py --nc /private/openEO.nc --contrast /private/contrast.json --out /private/ndsi-replay.json
```
Original NetCDF size 27554, SHA256 f1fd37c96c8ebae9c8afb3e6eba4e8735369f39e6d45139a8c9492a401dd624a. It was located in Library, but raw-byte materialization denied; no fresh replay or new paid acquisition. Offline CI emits aggregate-only diagnostic.

## E1 / Marine SST

Frozen catalogue 50498846210 / 17314376413, version 202611, SHA256 0d8f0e94512216de7c43165b59018b423fe157120be4009b139283101538a868. Metadata coordinate step is approximately 0.008333333 degrees (1/120), not exactly 0.01; exact strict-inside AOI expects 54 latitude × 66 longitude = 3564 cells. Target 2026-12-18, both dataset versions and mask/error/anomaly fixed in existing script. Metadata establishes availability window, not actual fields. Marine credentials separate from CDSE; use existing explicitly authorized local run only, never secrets in PR workflow:
```sh
python -m pip install copernicusmarine==2.4.1
# Set COPERNICUSMARINE_SERVICE_USERNAME and COPERNICUSMARINE_SERVICE_PASSWORD locally via your secret manager.
python scripts/geo_obs_cmems_sst_probe.py --authenticated --out /private/cmems-20261218
# Preserve original receipt bytes SHA-256 in independent archive metadata.
python scripts/geo_obs_cmems_sst_replay.py --root /private/cmems-20261218 --receipt-sha256 EXPECTED_RECEIPT_BYTES_SHA256 --out /private/cmems-replay.json
```
No Marine credentials proven in this environment. Replay enforces exact 54×66 native grid, mask, units, receipt and both subset hashes, same diagnostics. Subset hash does not imply full native file hash. Daily foundation SST not local buoy or instantaneous SST, analysis_error not area-mean uncertainty. See https://help.marine.copernicus.eu/en/articles/8185007-copernicus-marine-toolbox-credentials-configuration.

## E2 / Spatial Observation Operator

Pair schema geo-obs-spatial-pair/0.1: explicit measurement/units/physical support, common cell overlap areas and eligible mask, independent source identity, native and working resolution, UTC forecast issue/freeze, effective observation interval and availability, policy frozen before issuance. CLI requires externally pinned complete pair JSON bytes. Source hashes are assertions from input; adapter must independently verify original source assets/geometry. Cell IDs and geometry are supplied by upstream spatial overlap; this is not a reprojection engine. No missing-to-zero conversion, no area extrapolation. Innovation = observation minus forward-model prediction over joint eligible support; area-weighted means, MAE, RMSE only above predeclared coverage. Unknown acquisition/availability, different intervals or absent explicit forward model block metrics. Never confidence intervals from pixel count. No ledger eligibility or state update.

Current H10/H11 single-column/scenario packs do not supply a spatial forward FSC/SWS/NDSI/LST/SST field. H10 SWE and H11 layer enthalpy are not observations of snow extent, NDSI, wet-snow fraction or surface radiometric temperature. A separate distributed-state occurrence sensitivity explicitly requires subcell SWE and a frozen positive threshold; same mean SWE may yield different area occurrence; result is not FSC, cannot enter pair. For real FSC compare independently derived forward ground/top-canopy fraction on exact common support. For SWS require scattering/wet snow forward diagnostic, not melt flux; NDSI requires spectral forward reflectance, LST requires skin radiometric model, SST uses daily foundation temperature, not air T. Albedo distinct from NDSI. Any comparison remains shadow-only, even for independently validated adapter. No H10/H11 integration or calibration until real co-located inputs and independent observation uncertainty are available.

ES: operador de comparación, no de asimilación. El estado del manto permanece intacto. Los resultados sin cobertura o cronología verificadas son nulos, nunca cero. Ningún ajuste de umbral sobre el piloto.
