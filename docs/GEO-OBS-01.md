# GEO-OBS-01 — experimental contract and E1 probe / contrato y sonda E1

Target: 0.8.0 research branch; no production integration, cron, provider weight change, or release claim.
Objetivo: rama experimental 0.8.0; sin cron, cambios de pesos, integración productiva ni declaración de release.

## Run manually / Ejecución manual

```sh
python3 scripts/geo_obs_catalogue_probe.py --self-test
python3 scripts/geo_obs_catalogue_probe.py --end 2026-12-19 --output geo-obs-inventory-20261219.json
# Optional authenticated metadata check (install the official openeo Python client in an isolated environment):
python3 scripts/geo_obs_catalogue_probe.py --end 2026-12-19 --authenticate-openeo --output geo-obs-auth-20261219.json
```

The fixed date is midnight UTC; the query spans the previous 14 days. STAC datetime interval is inclusive at the service boundary; exact boundary items must be checked before scoring. The bounding boxes are provisional discovery envelopes, not piste geometries. Replace with SHA-pinned audited geometries before spatial metrics. No credentials in Git, command line or report. OIDC may require browser authorization. Only catalogue requests are made, no raster access, process graph or processing credits consumed by jobs. Timing, HTTP status, response sizes, rate-limit headers when present, and metadata-response SHA-256 are logged. Missing headers do not establish quota. Pagination is bounded; ambiguous collection names, unsupported pagination and truncation prevent a complete claim. Empty results are not evidence of no snow. The source raster hash remains null until its bytes are acquired. Do not equate catalogue cloud percentage with valid sector area. Catalogue datetime is not necessarily sensing time.

La fecha fija representa medianoche UTC; se consultan los 14 días anteriores (intervalo inclusivo del servicio). Las envolventes son provisionales. No se descargan rásteres ni se lanzan trabajos openEO. El inventario público y la prueba OIDC son evidencias distintas. No se infiere cuota de procesamiento ni cobertura válida de pista.

## Contract / Contrato

Schema: schemas/geo_obs_record.schema.json (JSON Schema 2020-12). The inventory is intentionally not an observation record. Records require a raster processing stage.

* FSC: separate ground and top-of-canopy estimates; never average codes such as cloud, water or nodata. SWS/WDS: class areas and wet-area fraction, not numeric averages of class codes. Wet-area denominator is valid classified area; report snow-only wet fraction separately only if supported. Non-detection is not evidence of refreezing.
* SAR: exact sensing time and orbit from provenance. Do not infer ASC/DESC from UTC time. WDS has separate SAR and optical acquisition times; unknown or mixed orbit is not eligible for orbit-specific scoring. Mask layover and radar shadow using product flags or a verified geometry mask; foreshortening risk remains a stratum.
* Canopy strata: open/mixed/forested/unknown; actual thresholds and reference HRL version TBD. Do not infer from piste name. Keep cloud/shadow codes combined if source cannot separate them. Geometry area and statistics use a documented metric/equal-area calculation and exact overlap weights. Resampling does not create independent observations.
* GFSC: decode pixel AT timestamp, not product date. Effective start/end refer to included valid pixels; effective_observation_utc is latest included sensing time, not representative of the whole aggregate. source_age_h is area-weighted mean age of eligible pixels relative to verification_target_utc; source_age_max_h is maximum. Exclude unknown/future AT and pixels older than 48 h during active OR unknown regimes; retain excluded area in total denominator. Stable regime also uses conservative 48 h initially until predeclared sensitivity testing supports a different threshold. Compare model to each effective pixel time (or stratified time bin), never silently compare seven-day mosaics to midnight. Deduplicate reused pixels across daily products for scoring.
* Coverage: valid_area_m2 is post-mask, post-age area. Denominator is entire fixed geometry; stale and unknown-age areas are mutually exclusive accounting categories, not extra area. Require coverage >=50% provisionally; record selection bias and test 30/50/70% thresholds later. No coverage from missing images.
* Chronology: prediction issued and frozen before the target observation; actual observation time, availability, ingest time and nominal product date distinct. Later availability is permissible for retrospective scoring, not for online features. Late reprocessing must not overwrite archived original; record source version and acquisition interval.
* sha256_source: single original asset hash when one asset suffices; otherwise SHA-256 of canonical UTF-8 JSON manifest of sorted asset IDs/hashes (compact JSON, sorted keys). Record each mask/AT asset hash. Never use STAC response hash as raster hash.
* JSON Schema checks structural conditions only; cross-field checks (area arithmetic, timestamp order, per-pixel age exclusion, geometry, masks, source version, license) are mandatory before PASS. A record is not a forecast/observation ledger pair. No scoring code is enabled by this PR.

## Evidence gates / Puertas

E0: official product/version/terms identified.
E1a: complete catalogue inventory, actual items and reproducible request telemetry.
E1b: authenticated read and a tiny real raster/processing result with mask and AT access, bytes/hash and credit/quota evidence if exposed.
E2: audited native codes and temporal/geometric QC, reproducible area accounting and source integrity.
E3–E5: retrospective comparisons, frozen prospective holdout, demonstrated skill. FSC/SWS do not directly measure SWE, depth or cold content.

E1 remains unproven until a real execution and artifact are reviewed. No source-specific licensing approval is implied by a catalogue entry. OPERA: early licence/access gate; national radar fusion only where each source permits acquisition and derived publication. CMEMS: parallel candidate, product-specific attribution/terms review and metadata probe; does not reactivate PORTUS.

## Official references / Referencias

- https://documentation.dataspace.copernicus.eu/APIs/STAC.html
- https://documentation.dataspace.copernicus.eu/APIs/openEO/authentication.html
- https://documentation.dataspace.copernicus.eu/notebook-samples/geo/odata_download_and_explore_clms_hr-wsi_1_snow.html
- https://land.copernicus.eu/en/faq/products/snow/what-are-the-differences-between-high-resolution-wet-dry-snow-wds-and-sar-wet-snow-sws-products
- https://land.copernicus.eu/en/technical-library/product-user-manual-high-resolution-snow-products-europe
- https://toolbox-docs.marine.copernicus.eu/en/stable/

## E1a OData inventory / Inventario OData

The second catalogue route uses the four exact official datasetIdentifier values (FSC v2, GFSC v1, SWS v2, WDS v2) from the CDSE HR-WSI notebook, not product-name guessing. It follows bounded pagination, deduplicates IDs, checks returned dataset identity, stops on HTTP 429, and stores a canonical receipt SHA-256 (exclude the sha256_receipt field to recompute). Catalogue content times are not asserted to be sensing times. Orbit UNKNOWN is not a failure of catalogue access and cannot qualify for orbit-specific scoring. A complete inventory with empty datasets remains COMPLETE_WITH_GAPS, not no snow or E1b. Latency is telemetry, not a scientific pass criterion.

```sh
python3 scripts/geo_obs_e1_probe.py --self-test
python3 scripts/geo_obs_e1_probe.py --end 2026-12-19 --days 14 --out geo-obs-odata.json
# Optional --aoi path/to/audited.geojson (discovery envelope only, source file SHA-256 recorded).
```

La prueba OData no requiere autenticación. La prueba de ráster E1b sí requiere acceso real y evidencia de máscaras y AT. No se presupone que openEO exponga todas las colecciones. El workflow experimental del PR ejecuta pruebas sintéticas e inventario acotado, sin credenciales, cron ni despliegue. Los resultados son artefactos de diagnóstico, no datos operativos.


## v0.1.1 — temporal and categorical eligibility / elegibilidad temporal y categórica

GFSC: compute overlap-area-weighted AT p10/p90 and their difference in hours on eligible pixels, plus p90 and maximum age relative to verification_target_utc. Exclude individual pixels older than 48 h before aggregation. In active or unknown regimes, at_spread_h >24 h prevents PASS and produces TEMPORALLY_HETEROGENEOUS when no higher-priority rejection applies. Do not compare the heterogeneous sector against one H10 hour. Preserve timestamp-stratified evidence for a future time-aligned comparison. These thresholds are provisional, not validated. 

Wet fraction over sector = 100 * wet_snow_area_m2 / valid_area_m2 (not total geometry area). Wet fraction over detected snowpack = 100 * wet_snow_area_m2 / (wet_snow_area_m2 + detected_dry_snow_area_m2), null if denominator zero or dry snow cannot be distinguished. SWS merges dry snow, snow-free and patchy snow; its dry snow area and wet fraction over snowpack MUST remain null. WDS may support the latter only after auditing native classes, optical/SAR time offsets and masks. Do not infer an isothermal column from detected liquid water. The legacy wet_area_fraction_pct is an alias of the sector-valid fraction. JSON Schema is not a substitute for semantic arithmetic or native raster auditing.

E1a runner: GitHub requires workflow_dispatch definition on the default branch. To preserve main, this draft uses a branch-restricted pull_request event with read-only permissions, no secrets, no cron. It executes independent synthetic checks and public catalogue probes; artifacts are diagnostic only. This is not a manually dispatchable workflow and E1b remains separate.
