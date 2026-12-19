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


## E1b — native file inventory and bounded access / inventario de archivos y acceso acotado

E1a original: run 50495025532, artifact 17312024733, ZIP SHA-256 d5526b9b76b3e1a28f569b31e43e7702eb5300a0ccb14c42f1775805d9c35e52. The verified OData receipt yields 138 unique products, 206 domain references, 68 redundant references (33% of independent requests, not measured bandwidth). STAC remains unresolved. The pinned sample manifest selects one recent online product per type shared by catalogue discovery domains. This is not raster footprint verification. Preserve originals separately before expiry.

```sh
python3 scripts/geo_obs_e1b_raster_probe.py --self-test
python3 scripts/geo_obs_e1b_raster_probe.py --manifest docs/datos/geo-obs/e1b-samples-20261219.json --out nodes-e1b.json
# Only in an authorized environment with a provisioned CDSE token or credentials:
python3 scripts/geo_obs_e1b_raster_probe.py --manifest docs/datos/geo-obs/e1b-samples-20261219.json --authenticated --out raster-e1b.json
```

Authenticated mode requires rasterio with Python custom opener support (>=1.4) and numpy. Prefer short-lived CDSE_ACCESS_TOKEN; alternatively environment-only CDSE_CLIENT_ID/SECRET or CDSE_USERNAME/PASSWORD (+optional CDSE_TOTP). Token entitlement to the download endpoint must be demonstrated; never print credentials, raw exception URLs or token payload. No authenticated execution in public PR CI. The documented download host exposes public Nodes; ChildrenNumber controls recursion; missing/truncated inventory fails closed. GFSC native GF, AT and QAFLAGS are explicit roles. Other role suffixes remain candidates until native product-version audit. No arbitrary TIFF fallback.

Range transport: custom seekable reader for rasterio, requires 206 plus matching Content-Range and identity encoding; refuses 200 before reading body. 64 KiB blocks, 8 MiB per asset and 64 MiB total response payload budget, 180 requests maximum; redirects restricted to CDSE hosts. Range-level hashes and sampled-array hash are NOT full source hashes. Actual HTTP transfer remains unverified until real authorized execution. GeoTIFF window intersection is checked before reading; no clamping a disjoint window to a tile edge. Both provisional domain envelopes tested per asset; 32x32 pixel diagnostics, not representative sector stats. All raw integer codes are retained; no premature flag semantics. SAR parent candidates S1A/B/C/D looked up by exact name; disagreements or incomplete provenance remain UNKNOWN/MIXED; even consistent candidates require attribution audit. Read success does not imply E2.

Cache by product UUID/version + asset identity/hash, never by resort; don't equate partial-range hashes to a source checksum. Rolling 72 h query is a proposed initial overlap; use publication/modification watermark and backfill to avoid losing late/reprocessed items. GFSC +26 h is only a provisional nominal cadence, not provider SLA.

Fuentes / sources: https://documentation.dataspace.copernicus.eu/APIs/OData.html ; https://documentation.dataspace.copernicus.eu/APIs/Token.html ; https://documentation.dataspace.copernicus.eu/notebook-samples/geo/odata_download_and_explore_clms_hr-wsi_1_snow.html


### E1b Nodes evidence (2026-12-19) and S3 contingency

Run 50496023763, artifact 17313101203, ZIP SHA-256 116337283272646edd575f2573105bcff9bdba9b08005ef43c9cf9e6cda16b0f; internal canonical receipt SHA-256 86cc3240dfa80b3aebd112bac1641d1bf03cfe4d469ee607076fc24bcae79690. Public Nodes PASS for four products, 71 nodes, 12 requests, 30288 response bytes. No raster or XML bytes retrieved. FSC native roles FSCOG, FSCTOC, FSCOG-QA, FSCTOC-QA, QAFLAGS, CLD, NDSI; GFSC GF, AT, GF-QA, QAFLAGS; SWS WSM and WSM-QA; WDS SSC and SSC-QA. Original receipt identified 6/10 initial roles; revised mapping covers all 15 observed TIFF assets, subject to next execution. No standalone radar geometry mask; native classification and QA must be audited against version-specific PUM (SSC class 200 is geometry masked). SWS MTD.xml 29622 bytes, WDS MTD.xml 29841 bytes; filename indicates S1C only, not orbit or exact parent. No orbit resolved. Node metadata size is not measured transfer size.

If OData node /$value does not support verified HTTP 206, stop before downloading full content. Alternative: CDSE S3-compatible endpoint https://eodata.dataspace.copernicus.eu/ with separately generated read-only S3 credentials (not an OIDC bearer token). Obtain S3Path from exact UUID in OData, resolve exact bucket/key using object listing and Nodes names, verify object size/version (ETag is not necessarily a hash), then issue signed GetObject Range requests. Require 206, matching ContentRange, actual byte count, object identity and identical budget constraints; no fallback to full download without explicit authorization. For tiny WSM/SSC objects, a full bounded individual asset read may be more efficient than ranges and produce a full SHA-256, but is a separate evidence class, not proof of partial read; current strict probe does not enable it. S3 support is documented, specific object availability and COG efficiency are not demonstrated. This is a contingency design, not an implemented S3 adapter.

Credentials: recommended path is local authorized execution on a reviewed/pinned commit with short-lived environment-only credentials, sharing sanitized JSON and its SHA-256 only. A protected GitHub Environment is an alternative if the plan/repository supports required reviewers: restrict deployment branches, require independent approval, use a reviewed workflow on default branch for manual dispatch, no PR-triggered secret jobs, no raw token logs or credentials in artifacts. Creating such an Environment or granting secrets is not done by this PR. No new workflow on main authorized. S3 key management: https://eodata-s3keysmanager.dataspace.copernicus.eu/panel/s3-credentials ; documentation https://documentation.dataspace.copernicus.eu/APIs/S3.html .

The public run is only E1b Nodes subgate. E1b raster transport, actual raw values, lineage and full E2 remain NOT_PROVEN. Preserve the two original ZIPs before artifact expiry; hashes and references alone do not preserve bytes.


### Hybrid transport and semantic validator

The transport module now implements BOUNDED_FULL_ASSET for declared sizes <= 1048576 bytes; larger objects use signed S3 range when CDSE_S3_ACCESS_KEY and CDSE_S3_SECRET_KEY are available, otherwise OData range with OIDC. Small objects prefer OData when a token is available; S3-only sessions also support bounded full assets. No automatic full fallback for a large asset. S3 exact catalogue UUID/name/S3Path, Nodes root and object length must agree, HEAD supplies ETag for IfMatch on each GET (not a SHA-256). S3 and HTTP ranges must prove status 206 and exact Content-Range; full assets require 200 and exact declared length. Range receipts retain per-block hashes, byte count and window-array hashes by domain; full SHA-256 exists only for complete native bytes. Mode is distinct from transport success; a range session which retrieves the whole object does not establish partial transfer. Budget limits remain 8 MiB per ranged asset, 64 MiB total response payload and 180 requests; counters exclude protocol/TLS overhead. No provider quota or real authenticated transfer is inferred. S3Path resolution can fail closed if storage path and Nodes structure differ.

FSC: H10 ground-cover comparison uses FSC_OG (FSCOG) with ground QA; FSC_TOC is separately labelled, never pooled under a generic FSC metric. OG minus TOC is an attenuation diagnostic on jointly valid pixels, not a direct measurement of true canopy attenuation or guaranteed convergence in open terrain. Ground estimate remains derived and uncertain under forest. Use a matched common valid area and separate uncertainty strata before comparing layers.

The flat v0.1.1 record validator enforces area arithmetic, QC coverage, GFSC maximum individual age and temporal spread, explicit SAR orbit/mask, categorical denominators and separate FSC measurement identity. Ledger-pair helper requires issue <= freeze < observation interval start and target, and QC PASS; later observation publication is allowed in retrospective scoring, not online features. Structural JSON Schema validation remains separately required, as does E2 native-pixel validation. No scoring is wired into A1. A semantic PASS cannot prove the original raster, geometry or class interpretation.

```sh
python3 -m unittest discover -s tests -p 'test_geo_obs_transport_semantics.py' -v
python3 scripts/geo_obs_semantic_validator.py record.json
```

All transport tests use synthetic backends (no CDSE tokens, no signed external requests). Real rasterio opener behavior, object paths, full-asset bytes and SAR lineage still need an authorized E1b run. Install rasterio >=1.4 and numpy for the raster probe; boto3 is required only for S3. Do not copy credentials into the repository, PR or chat.


### 2026-12-19: preservation and E2 synthetic isolation

Original E1a and E1b Nodes ZIPs are copied to a private Drive folder under the existing geo archive. Locally computed hashes and sizes match the SHA-256 and size returned by Drive metadata after upload; both files are unshared. The private manifest includes capture time, run/artifact ID, original filename, member names, byte length, hash and remote verification result. Public evidence-manifest-20261219.json follows the ALP evidence convention without publishing private Drive identifiers. No release tag, archive workflow modification, or public raster redistribution. This is a one-off verified archive, not evidence of scheduled persistence.

The previous transport/semantic CI run 50497251142 passed all 19 unit tests and Nodes inventory; authenticated raster status remains NOT_PROVEN.

E2 pilot: scripts/geo_obs_spatial_extractor.py provides exact planar overlap of native affine pixel quadrilaterals and a polygon/multipolygon in the same projected metre CRS, retaining full geometry area including uncovered grid area, raw code areas, mutually exclusive masks and weighted means/quantiles. No resampling, no implicit reprojection. Native UTM planar area is a diagnostic approximation to ground area; production equal-area or geodetic-area treatment still needs audit. GF fixtures provide predecoded age-hours, not native AT; the explicit boolean QA mask is synthetic, not a decoded QAFLAGS bitmask. The current bounded implementation is for small fixtures, not a production-scale exactextract benchmark. Actual GEO-05 geometries and real raster/QA/AT decoding remain pending.

PROVISIONAL_HRWSI_CODES is keyed by native layer. FSC/GF fraction 0–100; 205 cloud/shadow, 210 water, 255 nodata. WSM uses 110 wet, 125 unresolved nonwet/snow-free/patchy; SSC uses 110 wet, 115 dry, 120 snow-free-or-patchy. Code 125 is not assumed valid for SSC; 115 is not assumed valid for WSM. Both can mask 200 radar geometry. Unknown codes are excluded, never mapped to zero. Sources (documentary candidates only): https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/bio-geophysical-parameters/snow/snow-state/clms_wsi_sar-wet-snow_europe_utm_60m_daily_v2.html ; https://custom-scripts.sentinel-hub.com/custom-scripts/copernicus_services/hrsi/hrsi-wds-ssc/ ; https://documentation.dataspace.copernicus.eu/notebook-samples/sentinelhub/use_cases/sentinelhub_clms_hr_water_snow_ice.html . E1b must verify product version, native codes, bit flags, AT units/nodata and actual geometry masking before promotion.

Every emitted synthetic receipt is forced to observation_class=synthetic_test, is_synthetic=true, ledger_eligible=false, qc_flag=UNKNOWN and a distinct receipt_schema. The v0.1.1 observation schema accepts only satellite_derived, and the draft ledger-pair helper now rejects synthetic, missing/unknown class or non-false synthetic flag even if a fixture otherwise satisfies temporal and spatial rules. No production A1 integration is added. The dedicated synthetic E2 workflow emits only geo-obs-e2-synthetic-only, no credentials, no cron and no H10 comparisons. Tests include rasterio MemoryFile, fractional pixels, a polygon hole, explicit masks, no overlap, mismatched CRS, different WSM/SSC denominators, and stale/future/heterogeneous GF ages. CI dependencies install only in the experimental workflow; general test discovery may skip optional spatial dependencies.


### 2026-12-19 authenticated E1b transport and spatial follow-up

Protected run 50501719736 attempt 3 succeeded after the CDSE secret was renewed: preflight READY_FOR_SAMPLE, 20 offline unit tests, nodes PASS, raster SAMPLE_READ_VERIFIED. Receipt ZIP artifact 17315521949, SHA-256 e6bdb5604488288b3a759d3eedc8235a4de85f4f78e09145ed8b66ebec7ec195, 8657 bytes; private Drive metadata SHA-256 and size agree. All 15 TIFF roles read (9 full, 6 partial). Run reported 5146755 response payload bytes including metadata; not total network bandwidth. No original TIFF bytes archived by that job. Both sampled WSM/SSC windows contain only nodata 255; metadata XML downloaded but exact Sentinel-1 parents unresolved. Do not equate transport success with validation.

GFSC AT (uint32 Unix epoch seconds, zero nodata) and QAFLAGS bit 7 (0 optical, 1 radar for eligible pixels) documented by official CDSE: https://documentation.dataspace.copernicus.eu/notebook-samples/geo/odata_download_and_explore_clms_hr-wsi_1_snow.html . At the frozen diagnostic target 2026-12-19T00:00Z, 1003/1024 Alp2500 and 610/1024 Grandvalira AT pixels exceed 48 h. Marginal window histograms are not joint QA-valid coverage or station statistics. GFSC nominal 18-Dec is not acquisition time. The 48 h and 24 h thresholds are provisional conservative diagnostics.

Spatial follow-up freezes ten online products from the original E1a inventory (two most recent SWS and WDS per T31TCH/T31TDH, latest GFSC per tile), selected by catalogue start independently of pixel results. Other tiles are deliberately not sampled. It reads only <=1 MiB native assets, max 40, using verified S3 identity/size/ETag, original full hashes; no raw source publication. Reports exact planar intersections against hash-pinned real resort boundary polygons, raw code area including nodata, forest/geometry masks (SWS code 240 only), quality classes 0–3 and GFSC joint AT/QA eligibility and sensor origin. Outside tile area remains in full resort denominator; tile overlaps and different dates are not summed or mosaicked. Weighted quantiles use positive intersection area. WDS class semantics provisional; no wet-pack metrics or physical inference. Zero valid area gives null snow metric. XML parser exposes only bounded tag names, explicit orbit candidates and exact parent lookup candidates, never infers orbit from sensing hour. Separate protected workflow, no cron. Diagnostic class and ledger_eligible=false; no production A1/H10 changes. Real run pending. Official SWS/WDS code references in prior section.


### 2026-12-19 real-boundary audit, run 50503236948

Run SUCCESS, artifact 17315577369, ZIP SHA-256 ca4a140fbb5a6f2aac42b76b30a24961ac2bbd1ca417991a588c38681a61caf4 (6395 bytes). ZIP CRC, file checksum and canonical receipt verified; private Drive metadata hash and size agree. 10 products, 32 assets, 7016584 response payload bytes, 104 requests. T31TCH intersected full Grandvalira OSM boundary (22.3083815 km²); T31TDH intersected none of three boundaries; Masella and La Molina had no intersection in either tile. Catalogue membership is not proof of actual raster intersection. Do not assign coverage zero to out-of-tile sites. Grandvalira SWS 20261217T174625 S1D: 75.71455% classification coverage using QA 0–3; 62.68489% full boundary code 110, 13.02966% 125, 20.90333% 220, 3.08718% 200, 0.29494% 230, 0% 240/255. Code 110 fraction of eligible surface about 82.79%, not a snowpack liquid-water content or station-wide physical validation. Other intersecting SWS and both WDS samples all nodata. GFSC nominal 18-Dec target 19-Dec 00Z: 100% classified, 62.68489% retained at <=48h, all retained radar-derived and age 30.22639 h; retained FSC mean 100%, 37.31511% stale. GFSC and SWS are not independent observations. Eight XMLs lacked exact parent identifier and explicit orbit; UNKNOWN preserved. WDS coverage does not pass. No conclusion on Alp 2500 forest masks or piste area.

Complement manifest selects the other two tiles T31TCG/T31TDG from the frozen E1a inventory with unchanged time-based rule. Added native extent, QA 0–1 sensitivity and GFSC 24/48/72 h coverage diagnostic; numerical tolerances for areas still apply. Public bounded SAR candidate search matches platform, nominal product time ±10 minutes and regional envelope, reports candidate metadata, never sets authoritative orbit based on timing. No lineage inferred. New protected run 50503981536; no production scoring or release. CLMS references: official SWS V2, WDS V2 and GFSC V1 product documentation, CDSE OData Attributes.


### Complementary spatial campaign — 50503981536, 2026-12-19

SUCCESS, artifact 17316660533, ZIP SHA-256 bd7926d23e4d00319af9bd6f91854d634e16200d3336b3d3671f4b00af435843, 10631 bytes. CRC, both file hashes and canonical receipt hashes verified; private Drive metadata size and SHA agree. 10 products, 32 assets, 4357050 response payload bytes, 104 requests; separate SAR catalogue search 10 requests/55188 bytes. T31TDG covers entire Masella and La Molina resort polygons, T31TCG covers 62.572% of Masella and neither La Molina nor Grandvalira; the overlap must not be added. Future selection must use verified native tile footprints, per domain, not broad catalogue membership.

SWS S1D nominal 2026-12-17T17:46:00Z T31TDG: Masella 59.675% QA0–3 classified coverage (23.189% QA0–1), forest 33.560%, radar geometry 6.478%; La Molina 57.355% (26.905% QA0–1), forest 28.696%, radar geometry 2.256%, nonmountain 10.462%. Percentages relative to full OSM resort boundary. The 18-Dec SWS sample is all nodata on both sites. WDS 10-Dec T31TDG includes codes 110/115/120/205/220 on La Molina; QA0–3 valid area 11.171%, not enough for scoring; Masella 0.261%. Other overlapping WDS samples nodata. WDS wet/dry fractions not promoted.

GFSC nominal 18-Dec, target 19-Dec 00Z, T31TDG: Masella 99.791% classified, 27.408% retained <=48h, 8.719% retained QA0–1, 72.383% stale, <=72h sensitivity 30.888%; La Molina 99.579%, 36.739%, 17.459%, 62.840%, 40.853% respectively. Both retained fractions exclusively radar, mean 100%, p90 age 42.133h, AT spread 11.9h. 24h sensitivity zero at both sites. Cannot compare conditional FSC mean to whole-domain H10. Grandvalira's 62.685% fresh GFSC was audited separately and may reuse the same SWS evidence.

SAR candidate search: 10/16 products return candidate scene pairs (SAFE/COG), five unique scene groups, matching platform and nominal time/footprint query. S1D 17-Dec 17:46 ASC relative orbit 132; S1C 17-Dec 05:52 DESC 37; S1D 10-Dec 17:54 ASC 30; S1C 10-Dec 06:00 DESC 110; S1D 05-Dec 17:46 ASC 132. Six empty results, no definitive parent provenance. No authoritative orbit promoted; original XML parent lookup unresolved. Next: deduplicate physical acquisition and verify lineage or explicit candidate tier, implement tile-footprint manifest and E2 overlap policy, FSC-OG/TOC real polygon audit, joint QA/age validation. All diagnostics remain ledger_eligible=false; no operational validation.


### FSC paired optical diagnostic / contraste óptico emparejado

Tile routing manifest tile-routing-20261219.json records observed GFSC 60m intersections: primary T31TDG for Masella/La Molina, primary T31TCH for Grandvalira; T31TCG covers 62.5715% of Masella. Revalidate native footprint for every product/version. Primary only per date/site; partial alternatives are not summed or filled from other dates. This avoids duplicate area; it is not a general mosaic algorithm.

e1b-fsc-paired-20261219.json freezes four real FSC products, two dates (7 and 15 Dec), two primary tiles, selected before resort-pixel inspection. The paired diagnostic uses exact 20m planar pixel-polygon intersection, CRS EPSG:32631, both OG and TOC validity and their corresponding QA 0–3, sensitivity QA 0–1, signed OG minus TOC weighted mean and quantiles on identical support. Also reports both individual supports, unpaired areas, raw QAFLAGS histogram (no speculative flag decoding), and hashes per sampled array. Zero joint valid area => null paired metrics; low coverage is not snow-free. S3-only protected job matrix by tile, 64 MiB response-payload and 180 requests per job, 8 MiB per ranged asset, no full fallback for large files, no raw raster publication. The 2 dates are separate snapshots, not a time series validation or a before/after causal study. Sources: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/bio-geophysical-parameters/snow/snow-cover-extent/clms_wsi_fractional-snow-cover_europe_utm_20m_daily_v2.html ; https://land.copernicus.eu/en/faq/products/snow/how-is-the-high-resolution-snow-cover-fraction-fsc-estimated-under-trees . OG is derived from TOC using a tree-cover correction; the paired difference is a product-correction diagnostic, not independent forest truth. Future TCD stratification requires its own pinned vintage/quality/support. All receipts ledger_eligible=false; no operational H10 scoring, no release. Authenticated run and new CI pending.


### FSC paired real results — 50504965047 (2026-12-19)

Both protected tile jobs SUCCESS, four FSC products, 20 TIFF assets, six resort-date diagnostics, 7313493 response payload bytes, 92 counted requests. ZIP CRC, file and canonical receipt checksums verified. Private Drive provider-reported SHA-256 and size agree with both original GitHub artifacts. T31TCH artifact 17316034881, 8395 bytes, sha256 42d63fe04cb831001e780ad745041a71a5d1f21765440c8f6364aa2a0be840af; T31TDG artifact 17315949133, 8281 bytes, sha256 27ebdc48160857643d99f37ddcd5a3761398ee776e4f6136b72b1a5186e7202d. Native 20m footprints verified for primary sites. No raw TIFF archive.

Date/site | joint QA0-3 % | joint QA0-1 % | OG minus TOC pp (QA0-3 / QA0-1) | hillshade flag %
---|---:|---:|---:|---:
07-Dec Masella | 99.6804 | 23.8832 | 0.71658 / 0.01460 | 65.032
15-Dec Masella | 99.7385 | 23.140 | 0.0163 / 0 | 66.321
07-Dec La Molina | 99.2471 | 34.5398 | 0.67473 / 0.00154 | 57.870
15-Dec La Molina | 99.4708 | 33.160 | 0.0091 / 0 | 59.798
07-Dec Grandvalira | 98.5369 | 47.6966 | 1.26373 / 0.00045 | 44.911
15-Dec Grandvalira | 100 | 47.5994 | 0.90186 / 0.00166 | 45.962

All strict joint coverages below 50%. All six OG-only and TOC-only QA0-3 fractions zero; marginal strict OG quality lower than strict TOC quality. Strict selection removes almost all mean OG−TOC signal; this is selection sensitivity, not improved ground truth. QAFLAGS values 0,1,3,17 observed. PUM HR-WSI-DT-068-MAG_PUM_SNOW v1.3 Table 4: bit0 hillshade; bit1 TCD>90%; bit2 cloud despite estimation; bit3 TCD unavailable; bit4 shaded snow. Flags overlap. FSC205 cloud/cloud shadow not separable by aggregate alone; CLD mask not in paired campaign. No attribution of QA losses to terrain/forest from marginal histograms. Source: https://land.copernicus.eu/en/technical-library/product-user-manual-high-resolution-snow-products-europe . All results remain ledger-ineligible.

### TCD E1a and support kernel

2024 pan-European annual TCD 10m and TCD confidence layer, fixed reference year chosen as documented available pre-observation vintage; actual publication timestamp/revision to verify in catalogue. Exact dataset IDs in geo_obs_tcd_catalogue.py; two bounded public metadata queries, no raster access. The TCD input used by the FSC processor may differ in vintage/version; TCD used to explain OG−TOC is NOT independent validation of FSCOG. No operational canopy cutoff inferred from two dates. TCD represents horizontal projected crown cover, not transmissivity or actual snow. EEA grid and FSC UTM grids may not align; no assume 2x2 subpixels. geo_obs_tcd_support.py transforms densified FSC pixel polygon to source metric CRS and computes actual overlap weights for 10m native cells, weighted mean/population std, range/min/max, valid fraction, contributor count; insufficient complete valid support returns UNKNOWN and null stats, not zero. Projection boundary approximation from densification; benchmark and area-error sensitivity pending. Provisional disjoint density strata [0,10),[10,40),[40,90),[90,100], range >=40pp is heterogeneous diagnostic, not proof of piste edge. Confidence layer semantics must be checked before applying QA filter. Synthetic tests include equal mean/different range, offset nine-cell case, missing data and cross-CRS. Public CI only; next actual catalogue receipt then native TCD/CLD extraction, joint cross-tabs and terrain aspect. Sources: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/land-cover-and-land-use-mapping/tree-cover-and-forests/tree-cover-density/tree-cover-density/clms_vlcc_tree-cover-density_europe_10m_yearly_v1.html ; https://land.copernicus.eu/en/faq/products/snow/how-is-the-high-resolution-snow-cover-fraction-fsc-estimated-under-trees . No H10/A1 integration.


### TCD native audit — 50506523324

Both jobs succeeded at commit bb637d86ac491cb6569c9034af7ed647d836ecd0. Original ZIP artifacts E36N21 17317565811, 6813 bytes, SHA-256 ce5c9c5da1bb99a131dfdd97fecef46b0038f7325512471fa59c0bf429a6bd47; E36N22 17317485914, 3702 bytes, SHA-256 fd1dc6ba1dddece0b4fc52f4a9cc568c8a0f3e8f20ad9895679f5f2a542a5534. ZIP CRC, file checksums and canonical receipt SHA-256 independently verified; both private Drive readbacks match. Four uint8 GeoTIFFs, EPSG:3035, native 10m, 10000x10000, 1024x1024 blocks; no native nodata metadata, so code semantics explicit. Declared assets 157220294 bytes; 1966080 bytes raster range payload (98.7495% reduction), no full source hashes. Total counted payload incl. metadata 1984980 bytes, 50 counted requests. All resort density-valid coverage 100% within geometric tolerances; E36N21 covers Masella and La Molina fully and Grandvalira 81.95628985%, E36N22 Grandvalira 18.04371015%. Native tile extents share a boundary but no positive-area overlap. Combined Grandvalira TCD mean 16.277193%, Masella 24.679423%, La Molina 22.029599%; area with TCD>=40% 20.964919%, 33.739622%, 28.931214% respectively. Compare aggregate SWS forest exclusion 20.90333%, 33.560%, 28.696% only descriptively: different native supports/CRS and potentially related masks, not independent validation or spatial agreement. Confidence code 253 occurs only on zero density in all audited windows, 255 absent on valid density; retain numeric uncertainty separately from zero-tree special code and do not filter on uncalibrated thresholds. E36N21 positive-tree numeric confidence median/p90: Masella 7/12, La Molina 6/11, Grandvalira partial 6/10; E36N22 Grandvalira partial 5/9. Do not average quantiles across tiles. Original TCD vintage is 2024, published July 2026; no assumption identical to FSC processor auxiliary input.

### Joint FSC/TCD/QAFLAGS/CLD experiment

geo_obs_fsc_tcd_join.py uses the same fixed site/date FSC products as paired audit, and four pinned TCD/TCDCL products. Mosaic only adjacent 10m EEA tiles with exact integer grid placement and explicit overlap rejection; read padded source windows for complete FSC pixel support, not just clipped resort area. Transform densified FSC pixel polygons (2m segments) from EPSG:32631 to EPSG:3035; batch exact planar intersection weights over native 10m cells, no bilinear or nearest-neighbour replacement. Require complete valid TCD support within numerical tolerance; unknown is not open terrain. Report mean/std/range, native confidence conditional on positive-tree support with numeric confidence, no uncertainty cutoff. Station area weighting remains exact native FSC polygon intersection in UTM. Diagnostic strata partition domain by TCD mean [0,10),[10,40),[40,90),[90,100], unknown; range <40 or >=40 pp and unknown; documented FSC bit0 hillshade, no hillshade, or invalid/unknown flag. Retain all CLD native code areas by stratum and all documented bit0..4 areas (no assumption bit categories disjoint). QA03 and QA01 common-support area, survival ratio, strict OG-only/TOC-only and signed OG-TOC conditional means. Empty conditional metrics null. No attribution of shadow to aspect or true cloud without DEM and CLD codebook. Same-source/correction dependence; no causal threshold, no validation of snow beneath forest, no ledger. Source: https://land.copernicus.eu/en/technical-library/product-user-manual-high-resolution-snow-products-europe ; https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/land-cover-and-land-use-mapping/tree-cover-and-forests/tree-cover-density/tree-cover-density/clms_vlcc_tree-cover-density_europe_10m_yearly_v1.html . Protected six-job site/date matrix, each with existing bounded S3 transport (64MiB, 180 counted requests, 8MiB per ranged asset), exact source product IDs/window hashes, no raw raster publication. Tests: two-tile seam, reject overlap, weighted moments, missing support, scalar/vector CRS equivalence, partition conservation. New real results and CI pending; no deployment or A1/H10 changes.


### FSC–TCD–QAFLAGS–CLD audit — run 50511239868, 2026-12-19

Six site-date jobs SUCCESS at commit 5b29d64fc265d413bd1be37eb76b347530cc397f. Six original ZIP SHA-256, CRC, internal file checksum and canonical receipt checksum verified. Strata unique and exhaustive; sum(area), QA03 and QA01 conservation checked in every receipt; QA01 <= QA03 <= stratum area. All 30 repeated FSC native window SHA-256 match original paired run 50504965047 byte for byte; six paired QA areas reproduce. No unknown TCD support in any site/date, within numerical tolerance. 52 asset reads (includes repeated assets), 20429696 counted response payload bytes, 345 counted requests. Archive contains six unmodified ZIPs, derived summary JSON, SHA256SUMS; bundle 40985 bytes, SHA-256 df6c4443739dec57fe4ae5a0c0572590a7bc6e99e0a8c88293a8ef1bca26e09d, verified against private Drive readback. Summary JSON SHA-256 8c060a48a0edebe790207f38f8845ae9424e96fe9b6a50f770debcba4a325fe1. No source raster redistribution.

Original artifacts (site/date, artifact ID, SHA-256):
- Masella 07-Dec: 17319595411, 470dd0ebc1824b7e518208a790860a1eaf4577285d5577ae5d79aede9fcacde3
- Masella 15-Dec: 17319475700, 0ead9c38054c85cc58353bd8ed550850b4e7d2c0b63281dd5203e439c014f146
- La Molina 07-Dec: 17319008765, 9bdcadb2aeede4fc41f903a9d17164c0a4463914268a7af9b72bf47251168ed7
- La Molina 15-Dec: 17319546531, 89f9370f92ac90d07f2a52bbb139ac228f8308e97156b4d9cb4ea4e601677fb6
- Grandvalira 07-Dec: 17319167614, 275fb9bbd51b8383ade2b69a6c30f5399abcc6b9f9e59c5cd6f00f84d7d562ca
- Grandvalira 15-Dec: 17318764128, 7aeaa8dd5c7cfcfaf08c7e2836ec5c0137fdf2ae3d0aa99d6b021d68e34baefa

Survival = 100 * sum(joint QA0–1 area) / sum(joint QA0–3 area). Pooled denominators are area × acquisition (km²·date), not unique area, independent sample counts or equally weighted stations. Domain 68.937369, QA03 68.503324, QA01 28.068126 km²·date, survival 40.973379%, strict full-domain coverage 40.715401%. Grandvalira accounts for 64.720722% of total area×date; report station-specific results as well. No inferential p-values/confidence intervals from spatially dependent pixels or two dates.

TCD stratum | pooled QA03 km²·date | pooled survival % | without hillshade survival %
---|---:|---:|---:
[0,10) | 48.413802 | 56.412900 | 98.208994
[10,40) | 4.038507 | 14.755690 | 43.503514
[40,90) | 15.725415 | 1.021195 | 4.004923
[90,100] | 0.325600 | 0 | absent

All hillshade-flagged strata have zero strict QA area; flagged QA03 35.314078 km²·date, 87.334997% of total QA03-to-QA01 loss 40.435197 km²·date. Not a causal attribution: same-product QA and flag are algorithmically related. Without hillshade, overall survival 84.569945%; Masella 69.014216%, La Molina 82.745601%, Grandvalira 87.912788%. Dense canopy has no unflagged sample, not zero conditional survival.

Heterogeneity range >=40 vs <40 pp: marginal survival 12.153970 vs 46.355551%. Without hillshade and with TCD<10%, survival 70.656652 vs 99.027572% (QA03 denominators 0.802386 vs 27.007317 km²·date). Without hillshade and TCD 40–90%, survival 11.320205 vs 0.488370% (1.301763 vs 2.707982 km²·date). Mixed unflagged range>=40 survival 43.503514% (1.369796 km²·date); low-range unflagged stratum absent. Heterogeneity is not a monotone penalty: high range in a forested mean stratum may indicate open subcells; no piste-edge or causal interpretation without independent terrain/geometry. No dense canopy unflagged support. TCD thresholds are broad preselected bins, not calibrated transition points. CLD native codes 0,11,33 observed; retain raw histograms; no new semantic decoding or cloud causality claimed.

Next: exact FSC acquisition solar geometry + GLO-30 aspect/slope and DEM horizon/self-shadow diagnostic independent of product hillshade bit; distinguish cast shadow from low incidence and validate DEM spatial resolution; keep TCD vintage and mask uncertainty; broaden frozen date/illumination samples and compare to independently observed snow in open versus wooded terrain. Do not equate QA survival with physical accuracy or promote any observation to A1/H10. No main/deployment changes.


### Terrain illumination experiment — 2026-12-19

Reuse two exact Copernicus GLO-30 public DSM source tiles from the existing GEO-01 manifest (Git blob 185e59e671e48820620ee6e0d6e34e3defc667f7), N42 E001 SHA-256 dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad and N42 E002 SHA-256 327c8c5fc6c630a89df61b17e84003b5fda1e169aff83824f1eece1509e0524d. Existing Grandvalira GEO-05 horizon work (#331, #333) samples cannon positions; this experiment samples FSC pixel centres on the same six frozen site/date domains. Public full DSM downloads separately from CDSE credentials, capped at 200 MB each, exactly two per station job reused for two dates. No DSM publication. Native geographic cell sampling, no terrain upsampling or claim of 20m terrain resolution. GLO-30 is a surface model (vegetation/buildings may contribute), not bare earth. Missing origin, slope neighbours or sampled ray points leave the relevant class unknown. Terrain geometric model is independent of FSC QAFLAGS as an input, but may share terrain source lineage with the provider.

Approximate geometric solar ENU vector from NOAA equations, nominal sensing timestamp in pinned FSC product name (not verified per-pixel sensing time). Representative points for Alp (42.34N,1.90E) and Grandvalira (42.55N,1.69E): 7 Dec Alp az/el 166.225/23.932 deg, Grandvalira 165.994/23.683; 15 Dec Alp 167.951/23.509, Grandvalira 167.722/23.264. Actual diagnostic computes position per FSC centre. Native centre-difference slopes use local metric longitude/latitude spacing and true ENU normal. Sun-facing ray at exact computed azimuth with spherical forward geodesy, approximate earth curvature and native nearest-cell heights. Distances 60m to 1km every 30m, 1080m onward every 90m and explicit 5/10km endpoints. Near-field obstructions inside 60m, subcell terrain and beyond 10km unresolved. Distinguish SELF_SHADOW (normal incidence negative beyond 2deg sensitivity), CAST_SHADOW (positive local incidence but horizon exceeds solar elevation by >2deg), ILLUMINATED (both clear by >2deg), MARGINAL, UNKNOWN, NIGHT; the 2deg band is a provisional numerical sensitivity, not calibrated error bounds. Compare flag bit0 only on mutually known terrain-class, valid QAFLAGS and jointly QA0–3 FSC area; report area-weighted confusion and agreement, QA survival by class, marginal/unknown separately. Agreement with a processing flag is not an independent physical accuracy metric. No attribution of snow or cloud error, no TCD-adjusted causal effect yet, no H10/A1 integration. Tests cover solar reference, unit norm, normal incidence, classification, flat horizon, missing far ray and nested radius. Protected run 50513316624 waiting; real diagnostic and CI not yet verified.

Sources: https://gml.noaa.gov/grad/solcalc/solareqns.PDF ; https://registry.opendata.aws/copernicus-dem/ ; GEO-05 existing horizon documentation. Next: audit six results and matching FSC window hashes; compare 5/10km sensitivity and marginal area, then join terrain classes with existing FSC/TCD strata using identical native pixel support and extend independent frozen dates. No operational claims.


### Terrain illumination audit — 50513316624

All three jobs and six site-date receipts succeeded. Verified three ZIP SHA-256, CRC, internal checksums and canonical receipt SHA-256; 36 FSC window hashes equal the previous joint experiment; area partition and confusion sums conserved. 12,227,640 counted CDSE payload bytes, 141 counted requests; excludes public DSM download. Archive 23,295 bytes SHA-256 35509cd8cabf169410961055fbb8cce175ee33a2fbe755e50e254a8c1cf79a7c (private Drive provider readback agrees). Derived JSON SHA-256 b543b3ac6da314950d4a452454ea04dc3df6d48cbf9dec9001d42b2e0915dd88. Original artifacts Masella 17320265685 d5d2513b266dfc6724930bd6481133b74a9c72956fd7eb4a8df776341af36bf7; La Molina 17320570262 ad04fa724e70b50aa6d127b8128766f45960ead80bbd45c4e2216e2ecbadf358; Grandvalira 17319653553 b756532bac27cf975ac0e515d0d060455c0a67738a28235be6e77e01bc804c5a. Area×date, two dates already inspected, not independent samples.

Site | self shadow % | cast shadow % | marginal % | illuminated % | agreement % | sensitivity % | specificity %
---|---:|---:|---:|---:|---:|---:|---:
Masella | 11.746 | 8.219 | 22.841 | 57.193 | 67.044 | 44.036 | 99.872
La Molina | 9.267 | 6.239 | 12.665 | 71.829 | 62.711 | 32.035 | 99.952
Grandvalira | 5.139 | 3.994 | 12.609 | 78.258 | 71.875 | 27.021 | 99.966
Pooled | 7.091 | 5.181 | 14.661 | 73.067 | 69.562 | 32.034 | 99.952

Pooled QA survival conditional on joint QA03: self shadow 0.099%, cast shadow 0.136%, marginal 5.960%, illuminated 54.811%. Common comparison support 84.868% of domain area×date; precision relative to hillshade flag 99.814%. Hillshade flag is not ground truth. Aggregated class areas and agreement identical at 5/10 km; no assertion of pixelwise equivalence from aggregates alone. Geometry misses most product flag exclusions; no operational threshold. No unknown/night area for these dates.

### Observability development experiment

Optional extra_diagnostic hook in the paired FSC/TCD extraction preserves existing default behavior and identical native pixel support. geo_obs_observability.py joins calculated terrain classes with TCD mean/range, independently of FSC outcomes/QAFLAGS as predictor inputs. Candidate masks: all domain, illuminated, illuminated or marginal, illuminated and TCD<10, illuminated and TCD<10 and range<40pp. Report full candidate area, QA03 area, QA01 area, strict QA fraction of candidate, conditional QA survival, QA01 recall and excluded QA01 area; mutually exclusive exhaustive terrain×TCD×heterogeneity strata. Report actual area changing class between 5/10km. Test that changing outcomes/flags does not alter candidate support; missing data not zero. These candidate gates were selected AFTER inspecting both December dates and must be treated as retrospective development, NOT prospective validation or calibrated probabilities. No cloud forecast; no prediction of snow or independent accuracy. Protected workflow 50515855951 queued at ba9c7959262854955ed53e67e5f6ff37bf0cb045; results and new CI pending. Next choose held-out dates with differing solar elevations independently of QA outcomes, freeze candidates before observing results, assess precision/recall and coverage on holdout, add forecast cloud uncertainty separately. No A1/H10/main/deployment changes.


### Observability development audit (partial) — 50515855951

As checked on 2026-12-19, Masella job SUCCESS, La Molina and Grandvalira queued; do not aggregate absent sites. Masella artifact 17320708812, 17406 bytes, SHA-256 a730c12b33f1ad33099377d0e9734f31a50519a6a70deec425e38c1640635516. Independently verified ZIP CRC, both file hashes, canonical receipt hashes, equal prior joint diagnostics and TCD mosaic receipts, all repeated window hashes, and per-radius strata area conservation. Private Drive provider-reported hash and size agree. Both dates show zero area changing terrain class between 5/10 km. Total CDSE payload 6031380 bytes, 89 counted requests.

Pooled Masella only (two dates, area×date, 10km). Candidate purity = QA01 area / full candidate area, survival = QA01 / QA03 within candidate, recall = candidate QA01 / all-domain QA01. These denominators are not interchangeable.

Gate | domain area % | purity % | conditional survival % | recall %
---|---:|---:|---:|---:
O0 all | 100 | 23.512 | 23.580 | 100
O1 illuminated | 57.193 | 38.628 | 38.764 | 93.966
O2 illuminated or marginal | 80.034 | 29.344 | 29.451 | 99.889
O3 illuminated/open | 37.743 | 56.400 | 56.693 | 90.539
O4 O3/low range | 34.835 | 59.055 | 59.376 | 87.495

No winner selected or operational adoption. O3 and O4 trade retained QA01 area against purity; these are already inspected dates, not validation. No extrapolation to other sites.

### Retrospective held-out dates, protocol frozen before raster retrieval

All remaining common online dates from the original E1a inventory selected: 5, 10, 12 December 2026, six distinct primary-tile products, nine site-date experiments. No exclusion using cloud metadata or QA outcome. Dates 7 and 15 remain development only. Manifest observability-holdout-20261219.json Git blob 4279913a0873bc1bf3a6df4ee46b1752b855d32a; unchanged gate source Git blob ec80fcb131f242f92879eb92104fffc0a63d373c. Wrapper verifies both blob IDs and disjoint dates before authenticated extraction; shared kernel change only permits the three frozen holdout dates under exact holdout schema. Same pinned TCD/DSM inputs, geometry, five candidate masks and 2deg sensitivity. Primary horizon 10km, 5km sensitivity, all gates reported (no refitting, no post-hoc threshold selection). Report full candidate area, purity, conditional QA survival, QA01 recall, excluded QA01 area, all-domain denominator; per site/date and pooled area×date, equal-site sensitivity. Report null for empty denominators, preserve failure/unknown and cloudy cases. Do not equate QA with physical snow accuracy. Retrospective date holdout on the same geography and near-identical winter solar geometry; not independent spatial validation or prospective validation. The 5/10/12 dates were in the metadata inventory before gate development; raster outcomes not used in gate construction. Future prospective protocol must freeze candidate masks and a defined acquisition/time window before outcomes are available, extend seasons and sites and distinguish cloud forecast input from observed CLD. Run 50516374940 pending behind development concurrency group; no results yet. No main, A1 or H10 changes.


### Observability development complete and holdout partial — 2026-12-19

Development run 50515855951: all three jobs SUCCESS; six site-date receipts audited against original joint run 50511239868, all 52 repeated native window hashes and joint diagnostic/mosaic receipts identical. ZIP/CRC/internal and canonical receipt checksums verified; area partitions and QA ordering checked. Zero positive area changed terrain class between 5/10 km in all six cases. Total 20,429,696 counted CDSE payload bytes, 345 counted requests; excludes DSM downloads. Artifacts Masella 17320708812 a730c12b33f1ad33099377d0e9734f31a50519a6a70deec425e38c1640635516; La Molina 17320877693 2984b009e7fa40896c1b6c3ded65f69f978a29bf997517b6220a48d005e7e596; Grandvalira 17321158738 31082d397565c4f6998975af0afdfcb9635462e3015eb9109b2cdf7adcb277f5. Audit archive includes three original ZIPs, summary and checksums, 63333 bytes SHA-256 cc9268554dda3516ae98dbe18dbfd13ab2b6f12b93dd46490ad747adfa2e40ed, private Drive provider metadata verified. Summary JSON SHA-256 2143f4a51a9a87a1ec6ea2b1b99eeb97ded82bfbbef690046d013fe741517128.

Development pooled 10km: 68.937369 km²·date total, 28.068126 QA01. All five filters are nondominated when maximizing purity and recall. Coverage is descriptive (purity × coverage = recall × domain QA01 fraction, using consistent fractional units), not an independent third objective. No operational choice or re-fit.

Gate | area % | purity % | recall % | equal-site purity % | equal-site recall %
---|---:|---:|---:|---:|---:
O0 | 100 | 40.7154 | 100 | 35.0031 | 100
O1 | 73.0670 | 54.5214 | 97.8429 | 48.1228 | 96.5214
O2 | 87.7280 | 46.3951 | 99.9658 | 40.6059 | 99.9442
O3 | 57.3126 | 67.6944 | 95.2893 | 61.8024 | 94.0796
O4 | 55.0821 | 69.0322 | 93.3907 | 63.4615 | 91.9785

Holdout run 50516374940: Masella SUCCESS, 3/9 site-dates; La Molina/Grandvalira pending at audit. All three archived receipt hashes and areas verified, exact frozen sample IDs, gate-source blob and separate holdout class confirmed. Source artifact 17321457258, SHA-256 2d6ce6906750d4625ec21087baa514209046373300ffc86240278e6a5a631e14, 25284 bytes, private Drive metadata matches. Partial derived JSON hash 84e5dc82b94a99beb0ce74fd1699bc24280cec31b1da52794d42d5a2d4ffe8dc. Original inventory rechecked: 05/10/12 are indeed all remaining common online dates, no new data-dependent selection. 12,195,467 counted payload bytes, 127 requests, no radius class changes. No other sites imputed.

Masella holdout pooled | area % | purity % | QA03 availability in mask % | QA01 / QA03 % | QA01 recall % | equal-date recall %
---|---:|---:|---:|---:|---:|---:|---:
O0 | 100 | 11.3401 | 48.6169 | 23.3255 | 100 | 100
O1 | 58.3502 | 18.3582 | 50.2407 | 36.5405 | 94.4613 | 63.3912
O2 | 80.8561 | 14.0107 | 48.9622 | 28.6153 | 99.8975 | 99.9448
O3 | 38.3718 | 26.6769 | 46.6571 | 57.1766 | 90.2672 | 60.4687
O4 | 35.3786 | 27.7411 | 45.9448 | 60.3793 | 86.5460 | 57.8785

O3 conditional QA survival remains similar to development (56.6928 -> 57.1766%), whereas full-mask purity falls 56.4004 -> 26.6769%. The 10-Dec domain QA03 coverage is 0.2673%, strict QA01 0.02324%, O1/O3/O4 recall zero and O2 recall 100% on very small strict area. Do not ignore that acquisition: pooled recall weights large valid scenes and hides its failure, hence separate equal-date ratios and denominators. CLD native codes retained; no physical cloud attribution from code histogram alone. Availability forecasting must be separate from geometric conditional quality; no proof of future forecast cloud skill. All five filters remain nondominated for Masella pooled holdout; no definitive selection until all nine and future prospective tests.

New read-only aggregator geo_obs_observability_pareto.py checks pinned ZIP identity and canonical receipts, cohort, duplicate site-date, partition, gate sets, holdout gate pin, valid areas, and reports pooled, per-date/site and equal-available-group ratios with explicit missing/failed dates. CI self-test added to existing public E2 workflow; new CI result not yet verified. Local numerical audit independently computed from actual receipts. No change to frozen gates, main, A1 or H10.


### Complete held-out date audit — 50516374940

All nine site-date diagnostics succeeded, 3 original ZIP SHA-256/CRC, 9 internal and canonical receipt checksums, frozen sample UUIDs, gate blob ec80fcb131f242f92879eb92104fffc0a63d373c and holdout manifest SHA-256 79740ba23f959f9398432c45d0478656d070ca50e79127bcf8c7b37910747f92 verified. All 24 repeated TCD native window hashes and mosaic receipts match development. Area partitions conserve QA01 <= QA03 <= domain; no radius class-change area. 35600593 counted CDSE bytes/497 requests. ZIPs Masella 17321457258 2d6ce6906750d4625ec21087baa514209046373300ffc86240278e6a5a631e14; La Molina 17321995344 9cbb1414f0c8b126c9e7aa33e6b2a8576f8cafbd3efedfa8c4ceb97232eafb43; Grandvalira 17321383321 d2b221733593d993a1a3e37de381a8e4b077e3cbb97ad5a33e86c570ccabeb70. Audit bundle 102531 bytes SHA-256 471696c21b1bef6c8d8ca7e9343b03c6ccfe781c4c1d32b7117486a463c25095, private Drive provider readback verified. Derived JSON SHA-256 da611311d2bcb130692a778ee76695bb47f3080983a46567807b8b8cdee19d30. Pooled domain 103.406054 km²·date, strict 18.689179. All five candidates nondominated for pooled holdout. No filter refit or operational selection.

Gate | area % | purity % | recall % | QA03 availability % | conditional survival %
---|---:|---:|---:|---:|---:
O0 | 100 | 18.0736 | 100 | 46.5387 | 38.8356
O1 | 73.8134 | 23.9188 | 97.6857 | 45.4942 | 52.5756
O2 | 88.2407 | 20.4734 | 99.9572 | 45.8839 | 44.6200
O3 | 57.7353 | 29.6308 | 94.6543 | 44.7833 | 66.1648
O4 | 55.4629 | 30.1293 | 92.4586 | 44.5546 | 67.6233

O3 macro equal-site recall 93.648%, equal-date 95.795%, equal-site-date 82.298% on 8 defined recalls (Grandvalira 10-Dec has zero QA01 and zero QA03; recall null, not zero or perfect). Masella 10-Dec O3 recall zero on small nonzero QA01 support. Domain QA03 by date 38.424%, 3.050%, 98.1422%. No causal attribution to cloud from availability alone. O3 is a descriptive compromise, not a selected operational gate; test atmospheric availability separately. Same geography, two development and three held-out winter dates; no independent prospective or physical snow validation.

### Atmospheric predictor acquisition pilot

New geo_obs_atmosphere.py freezes targets by FSC UUID/nominal sensing time for all 15 site-date pairs, requests ECMWF IFS025, ICON-EU, AROME France HD via documented Open-Meteo Single Runs API, previous day 12 UTC cycle only (lead about 22–23 h), one representative point inside each pinned boundary, nearest provider-returned cell, elevation nan. 15 requests/model, max 256KiB per response, no fallback, no later-cycle substitution, no observed CLD predictor. Preserve exact response bytes, SHA-256, requested cycle, target, request/retrieval timestamps, coordinates, UTC offset and units; linear interpolation of cloud total/low/mid/high between bracketing hourly values only; missing values unknown, not zero. Source https://open-meteo.com/en/docs/single-runs-api . Provider-processed archived forecasts, not native GRIB, historical dissemination timestamp unverified and response does not attest requested initialization independently. Retrospective atmospheric development on already inspected outcomes, not prospective skill; cloud percentage neither clear-sky probability nor expected QA coverage. Do not combine layers additively. Model cell is a representative point, not resort-scale cloud mask. Future: compare common available cases against QA03 availability, retain model disagreements, calibrate only on new split and freeze forecast captures before new acquisitions. Initial standalone push 50518240442 and scoped E2 push 50518354174 failed before job creation; third attempt integrated into existing pull-request research CI, results not yet verified. No native forecast data or atmospheric model validation claimed. No main/A1/H10 changes.


### Atmospheric CI recovery and paired evaluation (19 Dec)

Standalone archive push and modified E2 push failed before job creation; exact root cause not exposed by available run logs. Restored known E1a/E2 workflows, removed duplicate atmosphere workflow, tried separate E1a one-shot job (no corresponding run observed), then added archive step to existing E2 tcd job, conditional on synchronize event predecessor 08d024283c91ba4547f8cfec9a7465e1189c8692. Run 50518935431 at commit 45a413176f4679bcc8d336077ab070a78ed04aaf created tcd and spatial jobs, both queued at last check; atmospheric step not yet verified. No automatic retries or new secrets. Subsequent commits do not satisfy predecessor guard. Offline atmospheric parser and paired evaluator checks added to regular E2 regression; status pending. Source documentation confirms single-run archive endpoint and run parameter but actual 45 responses not yet obtained; direct smoke access unavailable through current web tool.

geo_obs_atmosphere_evaluate.py pins six original observability ZIP digests, verifies receipt hashes, exact site/date/FSC ID and nominal sensing time, previous-day 12Z requested cycle, re-parses successful raw model bytes and checks hash/decoded fields. Separates development and previous geometry holdout (now atmospheric development, not new independent validation), same-case comparisons, missing values null, common three-model support. Compares uncalibrated cloud complement to O3 QA03 availability, reports MAE/bias/RMSE and two no-atmosphere references. Local independent re-audit of 15 actual observational receipts: equal-site-date development mean O3 availability 99.610704%; nine reserved cases MAE always-available 50.708636 pp, development mean 50.381986 pp. On Dec 10 O3 QA03 availability Masella 0%, La Molina 30.824%, Grandvalira 0%. No atmospheric skill metric until real forecast archives obtained. No gate tuning, H10/A1/main modification or production deployment.


### Atmospheric archive audit — 50518935431

E2 tcd job ran atmospheric acquisition (offline test PASS, acquisition failure, upload SUCCESS; spatial job PASS). Original artifact 17321674223, 35643 bytes, SHA-256 bd248ede5552b414da339331a8b19c2d21461bedbaa3166ef0facebbb18891bd. ZIP CRC, 3 canonical receipt digests and 42 raw response hashes/lengths verified, all 45 requested targets and prior-day 12Z cycles matched, hourly bracketing and four interpolated values independently recalculated; 75286 raw response payload bytes. 42/45 transport successes; IFS and ICON 14/15 total/low/mid/high each, AROME 14/15 low/mid/high but 0/15 total (all 14 returned full total-cloud arrays are null). Do not reconstruct total by sum/max or treat null as clear sky. Three URLError cases: IFS Masella 10-Dec, ICON Grandvalira 12-Dec, AROME Masella 12-Dec; no HTTP status established. AROME partial layer data remain usable, workflow failure reflects zero total-cloud READ, not absent model. Source model initialization/dissemination not independently attested; archive retrieval after acquisitions; all cases retrospective atmospheric development. 

Original observation six ZIPs and 15 receipts reverified; pooled comparisons equal weight per site-date, paired complete cases only. Uncalibrated cloud complement vs observed O3 QA03 availability, errors in percentage points:

Total cloud (13 common cases, IFS/ICON only):
- IFS MAE 21.1820, RMSE 29.9759, bias +8.1104.
- ICON MAE 16.2427, RMSE 23.9022, bias -5.7803.
- Always-available reference MAE 27.5851, RMSE 44.4633; development mean MAE 27.3065.
- On 7 common prior geometry holdout cases, MAE IFS 26.9352, ICON 26.9682, always-available 50.8958; this subset no longer constitutes independent atmospheric validation.

High-cloud complement (12 three-model common cases; different variable and support):
- IFS MAE 24.0853, RMSE 33.6791, bias +9.9244.
- ICON MAE 16.8813, RMSE 24.7546, bias -6.9769.
- AROME MAE 18.4147, RMSE 29.7572, bias -6.2546.
- Always-available reference MAE 29.1689, RMSE 46.2126.
- Direct high cloud fraction vs native CLD bit7 flagged full-domain area (not equivalent definitions): MAE IFS 22.5892, ICON 28.7633, AROME 30.2921, common 12. Do not rank universal model skill from these different targets.

CLD bitmask decoded with HR-WSI PUM v1.3 Table 4. 10-Dec full-domain bit1/bit7/cloud-shadow union (bits5|6) %: Masella 99.733/99.733/3.014; La Molina 64.446/53.550/40.127; Grandvalira 100/100/0. On 5-Dec Masella and La Molina bit1 zero, cloud-shadow union 46.049/42.806%. Cloud shadow displacement is a plausible contributor independent of local overhead cloud; CLD is not independent physical truth and bit areas overlap. Dec10 high cloud predicted (IFS/ICON/AROME) Grandvalira 29.9125/64.9875/99.2375%, La Molina 21.8931/47.7569/0%, Masella missing/75.2806/0%; O3 QA03 observed 0/30.8236/0%. IFS reported cell same for Masella and La Molina (42.25N,2.0E); no resolving local contrast. ICON and AROME returned distinct sites; native model grid not independently attested. No inference of actual cloud height from these flag percentages.

Private archive bundle 39314 bytes SHA-256 a2c7610d5b98ad8d89e44a29184993b8ed06acd17dbd603674af5e542f50ffb9, Drive readback agrees; contains original ZIP, independent local audit script, derived JSON (SHA-256 d639d173603d7313f12bb05ab868684288a1da0cd8150737c5d8984a9365b4db) and checksums. No source raw data in repo. geo_obs_atmosphere_retry.py pins three failed rows to original receipt hashes, exact locations, model/date/FSC ID and cycles; one bounded retry per row, no re-fetch of 42 successful responses and no imputation of AROME total. Original one-shot workflow step retired, new E2 guarded predecessor 0bf3a16fab354e0a53ad1cd5ae7265aa00dad5fc; retry commit 04a3ead5926e99a5dcbc6173ef8177d32fdb3b3d; CI and retrieval pending. No thresholds changed; no new H10 or A1 records, no main or deployment changes. Next: verify retry; add field-aware evaluator and prospective frozen acquisition with actual availability timestamps. Retrospective data only; no model calibration or operational weighting.


### Atmospheric transport recovery and fixed-member ensemble — 50519999344

Both E2 jobs SUCCESS, retry step and evidence upload SUCCESS. Retry artifact 17321963870, 3762 bytes, SHA-256 586f8c9b3a384b6055654896ab6db58913ea643edb3bfd967e3a58e83e01d7b7; canonical receipt a58f5468111d41a4f2c3d4cf984120209e808194da63a297f00196c31217e17b. All three raw hashes/lengths and original receipt pins independently checked; exact original URL, coordinates, run, target, cohort and FSC IDs match. Interpolation recalculated from archived hourly raw data. Recovered IFS Masella 10-Dec, ICON Grandvalira 12-Dec and AROME HD Masella 12-Dec, 5391 raw payload bytes. Append only missing transport slots, retain original archive unchanged. All 45/45 responses, 80677 raw bytes. IFS/ICON each 15/15 all four cloud fields; AROME HD 15/15 low/mid/high and 0/15 total. No AROME imputation. IFS Masella 10-Dec total/high 21.8931%, same reported cell and value as La Molina. ICON Grandvalira 12-Dec all four fields zero; AROME HD Masella 12-Dec all three layer fields zero, total null.

Complete common support, equal site-date weight, all 15 cases (MAE/RMSE/bias pp):
- Total: IFS 23.5720/34.4305/+12.2433; ICON 15.7321/23.1490/-3.3544; fixed 50/50 mean 16.6932/23.6601/+4.4445.
- High: IFS 25.0544/36.3186/+13.7258; ICON 15.7321/23.1490/-3.3544; AROME HD 21.9775/37.1479/+2.2421; equal mean 17.6276/26.2175/+4.2045; median 22.3088/32.4117/+0.6358.
- Always-available reference 30.5809/48.7858/+30.5809. Nine previous geometry-holdout cases, now atmospheric development: total IFS MAE 29.6401, ICON 23.7338, mean 21.7555; high mean MAE 24.3269. No fitting.
- Total mean MAE for original partial 13 cases 15.2982; high mean MAE on original partial 12 cases 15.6765. Full support reverses the partial ensemble vs ICON ranking; retain both comparisons explicitly. Spread mean total 24.2370 pp, high 31.8454 pp; observed availability within raw member range only 3/15 and 4/15 respectively. Range is not a prediction interval. All already inspected dates, same sites, no prospective skill, no field interchangeability. 

Audit bundle includes original archive, retry archive, pinned previous audit JSON, derived full-support JSON and independent audit script/checksums. 46368 bytes SHA-256 b1c666f5e166e5931aaca11201ace0ee63985f9ac4af2975c2ff49dc43d0b684; private Drive provider readback verified. Derived JSON SHA-256 9a20e34ae65bb36cab142e1753f64e1ab7775ccd3c26df11c58279097bff1519. geo_obs_atmosphere_ensemble.py accepts original pinned audit, optional exact original and retry ZIP pair, rechecks canonical/raw identities and rejects overwrite or changed request. Fixed group membership, mean/median/min/max/spread, missing is UNKNOWN, no available-member substitution. New offline regression pending. 

### Prospective preregistration and AROME field availability control

Open-Meteo documentation lists native total/low/mid/high cloud fields for Météo-France and notes the reduced variable set of AROME France HD; actual HD total field absent in all 15 archived responses. This establishes archive-field absence, not provider-wide cause. Source https://open-meteo.com/en/docs/meteofrance-api and https://open-meteo.com/en/docs/single-runs-api . geo_obs_arome_cloud_control.py requests separate standard AROME France model for three fixed cases (Masella/Grandvalira Dec10, Masella Dec12) at original coordinates and cycles, not an HD fallback or new ensemble member.

Protocol observability-atmosphere-prospective-20261219.json frozen Git blob 90daad546fc5f073d2e50500dc8a77aa05ff68ff; candidate gate ec80fcb131f242f92879eb92104fffc0a63d373c, ensemble 3dfcbe91529a032208c2a00e653660f9e1f02b01. Period 20 Dec through 10 Jan inclusive, every future target day and both primary tiles; fixed 09–13 UTC nominal sensing window, previous-day 12Z cycle, capture before 00 UTC target day. Preserve days with no FSC/no capture/missing fields; exact UUID and native receipt lineage, compare single models and fixed means on complete group support, same-case reference, equal-date metrics. No refit; provisional minimum 10 distinct acquisition dates and both tiles before discussion of generalization, not a significance threshold. First capture only; no recurring deployment. geo_obs_atmosphere_prospective.py validates protocol/algorithm hashes, rejects late captures, records raw responses plus five hourly values/field, requires independent artifact timestamp before cutoff/sensing to establish pre-observation freeze. O3 deterministic geometry matched to actual nominal sensing time using prior frozen rule, not claim of fully precomputed geometry mask. First target Dec20, nine queries; separate AROME control three queries. One-shot E2 workflow commit 766a06b1ed1d4d2d6e6e88c38839ce74c192ed75, run 50520983527 queued; new tests and capture not yet verified. No changes to main/H10/A1 or operational weights.
