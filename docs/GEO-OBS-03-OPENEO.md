# GEO-OBS-03 / P2 — openEO and Grandvalira forensic pilot
# GEO-OBS-03 / P2 — openEO y piloto forense Grandvalira

Research only, target 0.8.0. Stacked on GEO-OBS-01 (#386); marine context remains GEO-OBS-02 (#432). No 0.7.0 dependency, no merge to main, no scheduler, no production weights, no scoring, no paid jobs or Plaza publication.
Investigación exclusivamente, objetivo 0.8.0. Dependencia #386; rama marina #432. Sin dependencia de 0.7.0, cron, pesos, scoring, trabajos de pago ni publicación en Plaza.

## Existing work / Trabajo reutilizado

- Keep HR-WSI on existing bounded S3/OData transport, exact tile routing and spatial extractor. No parallel EO adapter. / Conservar transporte híbrido, teselas y extractor existentes.
- Keep v0.1.1 snow records immutable. It currently permits only FSC/GFSC/SWS/WDS, 20/60 m, and percentage values. Proposed v0.2 is a versioned compatible reader/contract family, not a silent change to v0.1.1; product-specific units, bounds and support. / Mantener los registros v0.1.1 intactos; evolución versionada con validadores específicos.
- S2 NDSI native HR-WSI asset first for existing FSC diagnostics; openEO S2 L2A only for spectral work not covered by native assets. / Reutilizar NDSI nativo antes de calcularlo de nuevo.
- CMEMS and MTG take precedence over coastal morphology; no PORTUS reactivation. / Priorizar CMEMS y MTG.

## E0 / E1a metadata discovery

Official candidates: SENTINEL2_L2A; SENTINEL3_SLSTR_L2_LST (not generic SLSTR radiance). Public S2 collection endpoint was accessible during review on 2026-12-19, exposing B03, B11, SCL, CLD, SNW and solar/view geometry bands. LST exact endpoint could not be inspected with the review browser; no assertion of availability, units or QA. No authenticated session or credit balance measured.

Candidatos oficiales; el endpoint público S2 mostró bandas y geometrías solares/de observación. LST no pudo verificarse en el navegador; no se presume disponibilidad, unidad, calidad ni cuota.

```sh
python3 scripts/geo_obs_catalogue_probe.py --self-test
python3 scripts/geo_obs_catalogue_probe.py --openeo-p2-metadata --output geo-obs-p2-metadata.json
```

The existing probe gains a separate exact-ID public mode: at most two GETs, 2 MiB per response, 20 s timeout, no redirects, stop on HTTP 429, response SHA-256 and canonical receipt SHA-256 (exclude the receipt hash field; sorted keys, compact UTF-8 JSON). Exclusive output, no secrets. A metadata identity is not evidence of usable bands, retrieval, credit balance or science. / Modo público acotado con recibo, sin secretos ni trabajos. Una identidad de catálogo no demuestra acceso a datos ni calidad.

## Contract extension / Extensión del contrato (design; implementation status below)

Common provenance: source collection and processing baseline, original asset identity/hash when actually read, geometry and hash, effective acquisition interval, availability/ingest, native versus working resolution, validity and masks, licence, processing backend/version, canonical process_graph_sha256, remote job ID, output hash and actual usage if exposed. Remote output hash must never stand in for original native source hash. Keep separate diagnostic receipts until E2. Tests must preserve v0.1.1 behavior and reject mixed units, impossible values, unknown time, insufficient coverage and synthetic ledger entry.

NDSI: [-1,1], explicit reflectance scaling/offset, denominator zero -> missing, 20 m support of SWIR; no artificial independence after resampling. Albedo: estimated broadband [0,1], methodology and uncertainty, not raw reflectance. LST: K, native footprint, day/night, cloud/quality/emissivity audit; not air or wet-bulb temperature, no piste-scale downscaling. Same concept of GEO-OBS provenance, not another ingestion stack.

## Scientific pilot / Piloto científico

Anchor: run 50503236948, artifact 17315577369, ZIP SHA-256 ca4a140fbb5a6f2aac42b76b30a24961ac2bbd1ca417991a588c38681a61caf4. Grandvalira T31TCH SWS S1D nominal 2026-12-17T17:46:25Z. Code 110 = 62.68489% of 22.3083815 km² whole resort polygon; eligible classification 75.71455%, wet/eligible ~82.79%. Not liquid water content, not fraction of detected snowpack; exact SAR parent and orbit unresolved. GFSC reused radar evidence; not independent. Existing controls: Masella, La Molina T31TDG; compare on matched masks, not entire boundaries.

Window: 2026-12-07 to 2026-12-22 (inclusive; future dates after 19-Dec are pending, not evidence). Freeze historical manifest before viewing new values; separately append later observations with acquisition/availability. S2: nearest usable pre/post scenes selected by predeclared coverage/quality/temporal rules, not by signal. S3: native regional LST footprint, day/night and clear-sky selection. CAMS: dust transport and deposition distinct. Stations: audit actual station identity, time, height, radiation, precipitation, wind and humidity; no invented missing observations. H10/ALP: frozen forecasts, retrospective analysis explicitly separate.

Competing hypotheses: warm advection, net radiation, rain-on-snow, turbulent fluxes, mineral dust, SAR geometry/QA bias. Report evidence for/against each and uncertainty; do not infer causation from two images or a wet-class fraction.

Theia Snow / LIS: candidate comparison on French domains Font-Romeu and Porté-Puymorens; shared optical sensor/algorithm ancestry with CLMS, not independent ground truth. Verify actual coverage, version, terms, exact sensing and mask semantics. Independent validation uses in-situ observations/georeferenced imagery where available.

Topography: prefer accessible audited bare-earth DTM (French IGN RGE ALTI; ICGC and Andorra national candidates). EEA-10 is a DSM with restricted access; verify entitlement, version, co-registration and coverage. Keep GLO-30 as common reference; compare slope/aspect/shadows at native support, not assume finer resolution guarantees accuracy. S2 L2A reflectance is not broadband albedo; audit terrain illumination, shadows, BRDF, spectral conversion and uncertainty before energy integration.

## Gates / Puertas

| Gate | Acceptance |
|---|---|
| E0/E1a | Exact provider collection IDs, metadata receipts, product terms, bands, units, process capabilities. |
| E1b | Authorized small remote job, actual valid result, process graph and output hashes, usage if reported, bounded AOI and dates. |
| E2 | Native QA, actual spatial support, physical units, source lineage, terrain/BRDF sensitivity, reproduce v0.1.1 regression. |
| E3 | Retrospective frozen event comparison, transparent selection and confounding. |
| E4/E5 | Prospectively frozen out-of-sample evaluation, independent reference, predeclared skill and uncertainty. Only then consider Plaza. |

No automatic expenditure. Verify authenticated entitlement and available credits, propose per-job cap before submission; do not promise a hard provider limit unless supported. First job single AOI/short interval; no multiyear runs before cost and data quality measured. Persist sanitized receipts in existing private evidence archive; no raw redistribution without terms review.

References: https://documentation.dataspace.copernicus.eu/APIs/openEO/Collections.html ; https://documentation.dataspace.copernicus.eu/APIs/openEO/federation/backends/collections.html ; https://documentation.dataspace.copernicus.eu/notebook-samples/openeo/openEO%20Introduction/Introduction%20to%20openEO.html ; https://documentation.dataspace.copernicus.eu/APIs/openEO/credit_usage.html ; https://essd.copernicus.org/articles/11/493/2019/ .


## Verified public receipt / Recibo público verificado — 2026-12-19

Run 50507274560, job 155843524477 SUCCESS, artifact 17317336869, 1017-byte ZIP, SHA-256 8173215e037616fcf9ad1c91c9dedca97931dec5b87807cf6cac3d0c74b1a308. Downloaded ZIP CRC and SHA-256 independently checked; internal receipt hash recomputed: 4bd354399c55744c92da0bfe59ef78c28e73bd5293e0ad6912ecdecf403ab6b2. The regression run 50507274622 passed Python 3.10, 3.11 and macOS. This is the original metadata-only run, not the later v0.2 tests.

Both exact collections returned HTTP 200: S2 (12461 bytes, 899 ms, 24 bands) and S3 LST (5345 bytes, 554 ms, 8 bands). LST bands: LST, LST_uncertainty, exception, confidence_in, sunAzimuthAngles, sunZenithAngles, viewAzimuthAngles, viewZenithAngles. S2 catalogue licence 'other', LST 'proprietary'; verify actual collection terms before any result redistribution. Collection versions null; physical units, quality, entitlement, credits, and actual jobs not demonstrated. Response hashes in the receipt are hashes of raw metadata bytes, not source raster hashes. No authentication or jobs; no quota verified. Original transfer attempt failed; subsequently the original ZIP was archived in private Drive folder geo. Provider metadata returned 1017 bytes and SHA-256 8173215e037616fcf9ad1c91c9dedca97931dec5b87807cf6cac3d0c74b1a308, shared=false. One-off archive VERIFIED; recurrent persistence not established.

## v0.2.0 diagnostic contract / Contrato diagnóstico

Implemented as schemas/geo_obs_record_v0.2.schema.json, sibling version of the existing snow schema; v0.1.1 remains byte-identical. The common semantic validator dispatches by schema_version; no second ingestion/transport stack. v0.2 is limited to NDSI, estimated broadband albedo and LST, all diagnostic-only. It requires geometry hash, actual sensing interval for nonempty support, native/working support and QA method, explicit units, result/process graph SHA-256, remote job ID and nullable credits; original source hashes remain null unless independently supported. LST working resolution cannot be finer than native support. Nonzero valid area requires numeric mean and median; zero valid area requires null metrics. No QA promotion, no PASS, no ledger admission. Structural validation is mandatory in addition to shared semantic checks; no processing implementation in this change.

Existing readers which accept only 0.1.1 continue to consume old records unchanged; they must opt in to 0.2.0 diagnostics explicitly. The current CLI semantic checks are not a replacement for full JSON Schema validation. Unit tests use in-memory fixtures only; dedicated CI installs jsonschema and runs both existing and new contract regressions. Real units, source support, QA, baseline and source lineage remain E2 questions, not established by passing synthetic tests.

ES: el catálogo de ambas colecciones está verificado por un recibo real. El nuevo contrato es aditivo y exclusivamente diagnóstico; no altera el esquema nival ni permite asimilación o scoring. La persistencia de este ZIP original en Drive está verificada; no la persistencia recurrente. Sin jobs openEO, sin coste medido ni licencia aprobada.


## E1b readiness: bounded S2 pilot / Preparación E1b

Dedicated v0.2 contract CI run 50511422390 succeeded. Unified regression 50511422314 was still queued at the status check. GEO-OBS-02 #432 is merged; this does not demonstrate marine E1b. #386 remains draft, not currently mergeable to main; do not promote the stack.

The pilot is a geometry-only 200 x 200 m square (4 ha) fully contained in the existing SHA-pinned Grandvalira resort polygon, UTM 31N. Select representative point of the 180 m inward buffer, snap down to 20 m grid, verify containment. No selection based on spectral or snow values. Frozen pre-event interval 15-Dec 00Z to 16-Dec 00Z, matching the date previously selected in GEO-OBS-01; exact S2 source granules and acquisition not yet established. Request B03/B11/SCL via load_collection and save_result NetCDF, no temporal aggregation, no custom resampling, no NDSI/albedo yet. Nominal counts 400 cells at 10 m or 100 at 20 m, not proof of actual returned support. Fail closed if geometry unsuitable or provider validation rejects the graph. Use existing GEO-OBS provenance and SHA conventions.

```sh
python3 -m pip install shapely==2.0.7 pyproj==3.7.1
python3 scripts/geo_obs_openeo_s2_pilot.py --self-test
python3 scripts/geo_obs_openeo_s2_pilot.py --out geo-obs-s2-pilot-plan.json --graph-out geo-obs-s2-process-graph.json
# Local authorized environment only; install official openEO client in a venv.
python3 scripts/geo_obs_openeo_s2_pilot.py --validate --out geo-obs-s2-pilot-validation.json
```

CI only builds the plan offline; optional manual validation uses OIDC and graph validation, never creates/starts a job. No credits or account fields logged. The 10-credit planning budget is an internal proposal, not a measured cost or guarantee of backend enforcement. Confirm entitlement, current balance and enforceability before a separately authorized first processing job. Do not equate graph validation with E1b. Next: review exact returned metadata and native support, scale/offset, SCL class/nodata, time and output hash; then build a v0.2 diagnostic record with QA unaudited and ledger ineligible. No output published before license review.

ES: piloto preevento de 4 ha dentro del perímetro auditado, sin seleccionar por señal. No calcula albedo ni NDSI, no mezcla resoluciones como si fueran observaciones independientes, no ejecuta trabajos ni demuestra E1b. Validación OIDC local opcional. Presupuesto propuesto 10 créditos, no límite garantizado. #432 fusionado, #386 pendiente de reconciliación.

Sources: https://documentation.dataspace.copernicus.eu/APIs/openEO/Python_Client/Python.html ; https://documentation.dataspace.copernicus.eu/APIs/openEO/authentication.html ; https://documentation.dataspace.copernicus.eu/APIs/openEO/credit_usage.html ; https://api.openeo.org/1.2.0/ .


### Pilot CI correction and manual handoff (2026-12-19)

Run 50511941221 failed while installing spatial dependencies: no compatible binary selected by the runner default Python, attempted pyproj source build without PROJ. Pin experimental job to Python 3.11 via setup-python and require binary wheels. Unified run 50511941235 reported Ruff F401 for two unused test imports; removed imports without disabling lint. No pilot graph or real observation from the failed run. Corrected CI pending.

The offline plan now optionally emits the exact canonical flat process graph as a separate JSON file, with byte SHA-256 equal to process_graph_sha256 in the plan. CI uploads both. Review with the official openEO Web Editor (https://editor.openeo.org/) using the CDSE backend; validate first, do not start a batch job until the account entitlement, available credits, estimated cost and product terms are checked. Batch budget is a request, not guaranteed enforcement on all backends (https://open-eo.github.io/openeo-python-client/api.html). Unknown estimate is not zero cost. The API can omit cost estimates or return an expiry (https://api.openeo.org/1.2.0/). Do not automatically retry, launch a job or publish returned data. No credentials in Git, chat or CI.

ES: grafo canónico separado, listo para revisión manual una vez generado por CI; las ejecuciones anteriores fallaron antes del procesamiento por dependencias y lint. No son pruebas físicas ni E1b.


## First real openEO output audit / Primera extracción real — 2026-12-19

Operator authenticated in CDSE Web Editor, imported the wrapper object containing the canonical graph (not the bare graph), created job j-2612191702004dcbafa2ba75cfb5b10e at 17:02:00Z, queued 17:02:50Z; screenshot shows 10-credit budget limit. Operator reported finished and supplied original openEO.nc. The returned NetCDF4/HDF5 is readable (h5py), CF-1.9, 27554 bytes, SHA-256 f1fd37c96c8ebae9c8afb3e6eba4e8735369f39e6d45139a8c9492a401dd624a. Archived privately in Drive geo folder; provider size and SHA-256 match, shared=false. Raw output not committed to Git. Audit receipt: docs/datos/geo-obs/openeo-s2-grandvalira-output-audit-20261219.json.

One time coordinate (15-Dec, daily precision), exact requested extent 390840–391040 E / 4711460–4711660 N, EPSG:32631, three int16 arrays 1x20x20, no -32768 fill values. B11 and SCL constant in all 100 aligned 2x2 blocks, consistent with 20m native support in a 10m output grid. SCL 4/5/11 = 44/22/34 cells on that support; class 11 is snow/ice classification on this 4ha sample, not resort FSC. Raw B03/B11 ranges 174–4053 and 428–2559. Exploratory normalized difference of 2x2 B03 means versus B11 (before independently verified radiometric scaling/offset): mean -0.3499335461, median -0.5540540902; only 3 cells >=0.4, all SCL11. The disagreement is a diagnostic requiring radiometry, terrain, and lineage audit, not a basis for replacing SCL or inferring melt. No validated NDSI/albedo record; no ledger admission. Exact acquisition, granule IDs, STAC metadata, final job details, credits, and terms review remain open. Local imported graph hash matches frozen plan but not independently retrieved from backend job.

ES: extracción autenticada real y archivo legible con persistencia privada comprobada. E1b acceso y lectura demostrados; cierre integral de procedencia pendiente. No E2 ni validación física de nieve. No inferir fusión comparando 34% de SCL en 4 ha con SWS del perímetro total el 17-Dec. No nuevos trabajos hasta revisar la evidencia.


### Final job metadata and billing / Metadatos finales y coste — 2026-12-19

The operator supplied the authenticated editor's finished job details: job j-2612191702004dcbafa2ba75cfb5b10e, status finished, progress 100%, last updated 17:03:37Z, 5 credits incurred against requested 10. Wall time 46s; CPU 1800 cpu-seconds; utilization 0.138; input 0.047 megapixel; memory 5529600 MB-seconds; network received 266 B; peak execution memory 265680 B; stage/task failures both zero. Metrics transcribed as reported, not independently recomputed. max-executors=2, soft-errors=0, credit-plans empty. Budget respected on this run, not proof of enforcement under all conditions. One observed cost is not a scaling law.

Reported derived_from product S2C_MSIL2A_20261215T105451_N0513_R051_T31TCH_20261215T123544. Sentinel-2C MSI L2A, baseline 05.13, relative orbit 051, tile T31TCH. Datatake sensing start 10:54:51Z from product naming, not exact AOI acquisition time. The later identifier timestamp is the product discriminator. Provider VITO, result license proprietary. Output CRS, extent, 20x20 dimensions, int16, fill -32768 and B03/B11 min/max/mean and valid percentages match the local file audit. No original STAC JSON, source XML, final backend graph readback or logs obtained; evidence source is operator-supplied editor transcription, not direct authenticated API access. Signed URLs and credentials excluded. Receipt updated in place; raw NetCDF remains in private Drive only.

E1b extraction/read and reported billing/lineage demonstrated. Radiometry E2 remains open: native SAFE BOA reflectance = (DN + BOA_ADD_OFFSET)/QUANTIFICATION_VALUE (see SentiWiki S2 Products), whereas CDSE openEO examples use DN x 0.0001. Sentinel Hub harmonization documentation is not proof of VITO openEO transformation. Do not subtract 1000 from returned output by assumption or publish the provisional raw ratio as validated NDSI. Obtain exact source product metadata (MTD_MSIL2A.xml, tile metadata and native B03/B11/SCL windows) and compare aligned pixels against archived output; test native versus harmonized scaling, verify resampling and AOI sensing time. No additional paid processing needed for this comparison if bounded native reads are available. No raw-data redistribution or ledger admission; result license review still pending.

ES: trabajo terminado, 5 créditos consumidos, 46 segundos, cero fallos de tareas/etapas. Identificado producto padre y baseline. Cierre de acceso E1b; calibración, hora local exacta de observación, grafo devuelto por servidor y licencia aún pendientes. No extrapolar coste ni inferir fusión.

References: https://sentiwiki.copernicus.eu/web/s2-products ; https://sentiwiki.copernicus.eu/web/s2-processing ; https://documentation.dataspace.copernicus.eu/APIs/openEO/Python_Client/Python.html ; https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html .


### Exact native S2 contrast / Contraste nativo E2 — 2026-12-19

Added scripts/geo_obs_s2_native_contrast.py and protected push workflow geo-obs-s2-native-contrast.yml (run 50516165934 pending at submission). Reuses geo_obs_transport.Asset/S3Asset and existing HTTP/s3_client; no openEO jobs and no new secrets. Fixed exact OData parent, one bounded S3 prefix listing, unique product XML and tile XML, exact B03 10m / B11 20m / SCL 20m JP2 paths, strict EPSG:32631 alignment to existing 200m AOI. Read-only under cdse-research approval, existing 8 MiB per asset/64 MiB total/180 request caps; no implicit full raster fallback. JP2 decoder may exceed bounded range budget or lack driver support, in which case return a partial/error receipt, not a claim of calibration. Original XML bytes read and hashed if available; only extracted metadata and hashes in CI artifact. No raw raster or signed links.

Comparison anchor: independently re-read private openEO.nc with verified original SHA-256. Three expected band SHA-256 values refer to 20x20 signed int32 little-endian arrays in row-major order (north to south, west to east), not native asset hashes. Compare B03 directly and B11/SCL via exact 2x2 nearest replication; candidates are native DN, (DN + XML offset) * (10000 / XML quantification), and clipped-to-zero version. No inference from ambiguous or unmatched candidates. SCL compared only as categorical codes. Exact match for this AOI is not proof of global backend behavior; do not claim independent snow ground truth. If no exact match, inspect resampling or source processing; never choose a correction to maximize apparent snow coverage. Product metadata timestamp is not assumed to be exact AOI acquisition. E2 remains open until actual receipt reviewed; output licence proprietary and ledger remains ineligible.

ES: sonda nativa acotada, comparación por huellas y XML real, sin nuevo gasto openEO. El workflow requiere el entorno de aprobación ya existente; la ejecución está pendiente. #386 ahora fusionable con main, #441 no fusionable con su base en la última comprobación. No modificar main ni resolver conflictos a ciegas.


### Native transport ownership / Titularidad del transporte nativo — 2026-12-19

The protected GEO-OBS-03 branch runs failed before executable steps (50518795377: no logs, no pending approval visible; root cause not independently established). Exact public parent discovery succeeded (50518637529 and 50518797308). Native S2 SAFE reading now belongs to GEO-OBS-01 (#386), the existing native transport research branch. Commit 9450b8d08f84c95fc75e46ffe33681d186c37e87 adds the byte-identical contrast script and protected workflow bound to geo-obs-01-contract-probe, preserving cdse-research, existing credentials and byte/request caps. The downstream merge f8c0b8cf48620ba725af567abfeae2fb35cd04ea adopts the single owner workflow without dropping other evidence. Run 50519621394 started, dependencies and offline checks passed; authenticated native read in progress at verification. No permission modifications, no openEO jobs, no claim of E2 completion. Do not retry the superseded protected branch.

ES: el transporte nativo queda en #386 y el análisis en #441. El nuevo trabajo ha iniciado pasos reales. La causa administrativa exacta de los fallos anteriores no se ha verificado; no se han modificado reglas de protección. El resultado científico sigue condicionado a los recibos de XML y píxeles.
