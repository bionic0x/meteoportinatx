# NIVO-01–07 | Isolated shadow sprint / sprint experimental

Base: ece38f4ed77ae869a58fef1bf478b02d90d0f711. No modification to main, existing source receipts, rulesets, environments, credentials, operational outputs or ledger. No paid acquisitions.

| Work | Existing implementation | Increment / remaining evidence |
|---|---|---|
| NIVO-01 | #501, geo_obs_fsc_paired.py, geo_obs_fsc_tcd_join.py, GEO-OBS STAC/identity workflows | Reuse frozen CLMS identity and native QA; no new parallel catalogue. Explicit SAR parent and independent physical validation remain open. |
| NIVO-02 | No named S2M adapter found in the pinned tree | Public DataCite discovery and local SHA-pinned NetCDF inspection. Obtain actual authorised FORCING/PRO original via AERIS. |
| NIVO-03 | geo_obs_h11_skill_gate.py and WFJ experiments | Common denominator comparison H10/H11/SNOWPACK/persistence; no simulation or independent results yet. |
| NIVO-04 | regional_grid_mf_nivo.py and replay; open #574 | Do not equate partner nivo archive with automatic NIVOSE. Discover NIVOSE catalogue and CHE/ERHIN inventory plus public N004 page; exact time series, QC and native units still needed. |
| NIVO-05 | alp_xema_inversion_replay.py (frozen artifact 17306563302) | Add point-pair and provisional foehn signatures. Preserve original replay; Jan 22 2024 pair from supplied study is a synthetic regression example until official bytes verified. |
| NIVO-06 | docs/PIRINEO-REGIMEN-DIARIO.md | Add directional/moist-precip candidate labels, no change to operational daily regime. Thresholds uncalibrated. |
| NIVO-07 | ALP/regional prospective and retrospective workflows | Fixed expected denominator and common-support four-model evaluator. No tuning on holdout. |

## Sources and evidence boundaries
- S2M: https://doi.org/10.25326/37#v2020.2 ; https://essd.copernicus.org/articles/14/1707/2022/ . Select Pyrénées, flat geometry, one annual meteo and snow file, v2020.2, e.g. 2019–2020. Reanalysis is not independent truth. Acknowledge Météo-France – CNRS, CNRM, Centre d'Études de la Neige, through AERIS.
- ERHIN: https://portal.chebro.es/web/guest/erhin and https://www.saihebro.com/datos/graficas . Inventory geometry is not SWE series. Station N004 page values are not automatically QC-qualified.
- French automatic NIVOSE: confirm resource identity and observation timestamps, not partner archive equivalence.
- SNOWPACK: https://snowpack.slf.ch/ ; freeze executable version, configuration, forcing and initial conditions before running, record native output units, point support and hashes. H10/H11 and persistence share exact expected support; H11 vs SNOWPACK alone is model disagreement, not skill.
- Calibration: independent whole events, disjoint training/holdout, UTC exact support; never use S2M or FSC as observed SWE. Thresholds are hypotheses only. No fallback, weights, hazard alerts or release approval.

Public capture workflow archives bounded response bytes and SHA manifest, not validated samples. HTTP success does not establish product identity or data availability. Local S2M validator needs netCDF4 and owner-authorized original SHA; no raw scientific data committed. Tests are synthetic. CI pass is code regression only. Preserve existing receipts and keep all new evidence diagnostic until independent raw readback.
