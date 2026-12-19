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

Both exact collections returned HTTP 200: S2 (12461 bytes, 899 ms, 24 bands) and S3 LST (5345 bytes, 554 ms, 8 bands). LST bands: LST, LST_uncertainty, exception, confidence_in, sunAzimuthAngles, sunZenithAngles, viewAzimuthAngles, viewZenithAngles. S2 catalogue licence 'other', LST 'proprietary'; verify actual collection terms before any result redistribution. Collection versions null; physical units, quality, entitlement, credits, and actual jobs not demonstrated. Response hashes in the receipt are hashes of raw metadata bytes, not source raster hashes. No authentication or jobs; no quota verified. Private Drive transfer was attempted and rejected by the connector; original ZIP available from GitHub artifact until expiry and downloaded locally, durable Drive archive NOT_VERIFIED.

## v0.2.0 diagnostic contract / Contrato diagnóstico

Implemented as schemas/geo_obs_record_v0.2.schema.json, sibling version of the existing snow schema; v0.1.1 remains byte-identical. The common semantic validator dispatches by schema_version; no second ingestion/transport stack. v0.2 is limited to NDSI, estimated broadband albedo and LST, all diagnostic-only. It requires geometry hash, actual sensing interval for nonempty support, native/working support and QA method, explicit units, result/process graph SHA-256, remote job ID and nullable credits; original source hashes remain null unless independently supported. LST working resolution cannot be finer than native support. Nonzero valid area requires numeric mean and median; zero valid area requires null metrics. No QA promotion, no PASS, no ledger admission. Structural validation is mandatory in addition to shared semantic checks; no processing implementation in this change.

Existing readers which accept only 0.1.1 continue to consume old records unchanged; they must opt in to 0.2.0 diagnostics explicitly. The current CLI semantic checks are not a replacement for full JSON Schema validation. Unit tests use in-memory fixtures only; dedicated CI installs jsonschema and runs both existing and new contract regressions. Real units, source support, QA, baseline and source lineage remain E2 questions, not established by passing synthetic tests.

ES: el catálogo de ambas colecciones está verificado por un recibo real. El nuevo contrato es aditivo y exclusivamente diagnóstico; no altera el esquema nival ni permite asimilación o scoring. La persistencia en Drive no está verificada. Sin jobs openEO, sin coste medido ni licencia aprobada.
