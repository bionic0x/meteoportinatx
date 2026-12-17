# GEO-05 · Ax 3 Domaines / Ariège
17-12-2026 · ES / EN summary below.

## Estado y alcance
Pirineo V2 ya incluye el POI de Ax (42.7008, 1.8139; referencia comercial 1400–2400 m) y DEM hasta 42.80 N. No duplicar el motor. GEO-05 amplía la clasificación OSM a una décima estación. La extracción del 30-11 dejó 141 puntos fuera de los nueve límites, principalmente en Ax; **no equivale a 141 cañones de Ax**. Reprocesar el bruto archivado o consultar Overpass y conservar atribución ODbL, fecha y hash. El límite debe identificarse por nombre y geometría; no usar proximidad ni operador. Si falta, UNKNOWN.

## Inventario candidato (no verificado)
Origen: informe aportado por el usuario, Review exhaustiva de Ax 3 Domaines (2026–2027). No es fuente primaria. Valores no habilitados en simulación:
- Bonascre 1380–2007 m; Saquet 1800–2296 m; Campels 1559–2346 m. Límites y puntos sectoriales por validar.
- 286–300 innivadores, cuatro fábricas, 35 ventiladores desde 2020; 250000–280000 m³ de agua/temporada; balsa Saquet 45000 m³. Caudal simultáneo, curvas fabricante, potencia y otras reservas UNKNOWN.
- Cobertura 42/98 ha y 20/74 km: denominadores distintos. Kilometraje comercial 80 km, auditado 74 km, cartografiado 51 km: no fusionar.
- Desnivel candidato 966 m; verificar itinerario conectado, cotas DEM y sentido de circulación. El telecabina desde el pueblo no es descenso esquiable.
- 420 cm/año de Skiinfo: serie no homogeneizada; no usar como climatología calibrada.
- Plan de remontes futuro: separar anuncio, licitación, adjudicación y puesta en servicio.

Fuentes a recuperar: Chambre régionale des comptes Occitanie (2023), operador Ax/Ariège Grand Air, fichas fabricantes, Météo-France/S2M y OSM. Registrar URL original, página, fecha y unidad antes de elevar evidencia.

## Entregas y aceptación
| Entrega | Criterio |
|---|---|
| AX-E1 inventario | Identidad, fuente y unidad por magnitud; UNKNOWN no convertido en cero |
| AX-E2 OSM/DEM | Reproceso reproducible; comparar las nueve estaciones previas, conservación de puntos, límites y ambigüedades; comprobar cobertura DEM y horizonte 5 km antes de calcular Sx/radiación |
| AX-E3 microclima | Polígonos/puntos sectoriales verificados; Tw horaria por cota, perfil térmico, inversión, viento, radiación; no asumir gradiente fijo |
| AX-E4 simulador | Curvas fabricante verificadas; conservación de masa y energía, caudal simultáneo y almacenamiento; escenarios etiquetados, sin estimar producción real sin datos N2 |
| AX-E5 forense/SEPI | Capturas prospectivas congeladas, validación independiente N1/N2, S2M frente a estaciones; Brier y climatología/persistencia |
| AX-E6 grafo | Conectividad y desnivel de pistas con DEM, sin convertir inventario OSM en apertura oficial |
| AX-E7 operación | Previsión 10–15 días por sector, fracciones de miembros y dispersión; apertura y espesores solo del operador con fecha |

Hipótesis a contrastar: mayor acumulación con N/NW pero mayor vulnerabilidad térmica en base; bosque como abrigo, Campels como terreno de redistribución eólica. No son resultados calibrados.

## English summary
Ax already has a weather point in Pirineo V2. This extension adds controlled OSM resort classification only. Candidate technical figures are unverified and must not feed production estimates. Sector boundaries, DEM coverage, manufacturer curves, water and energy constraints, independent forecast validation and operator-reported openings remain acceptance gates.

## AX-E2b · Frozen replay and native relief (17-12-2026)

Independent archive inspection: 2,063 elements; closed 39-vertex boundary way/860985207; 141 historically unassigned IDs inside Ax; 109 downhill OSM ways selected by the midpoint rule. Gzip CRC32 and uncompressed length verified. These preliminary results are not a live OSM count.

The original nine-resort snapshot remains immutable. `scripts/geo05_ax_replay.py` reproduces the Python classifier from the gzip capture, checks the exact old station summaries and asset IDs, checks the formerly unassigned IDs, and enforces conservation of parsed objects. It records both source hashes and raw-tag IDs excluded by the classifier. Do not equate raw tags with the classifier's parsed asset count.

`scripts/geo05_ax_relieve.py` reuses the established V3 grid, Horn/TPI derivatives and GEO-05 Sx/radiation functions. It verifies the historical GLO-30 tile N42/E001 against the terrain manifest, crops to a 30 m UTM31N window with 6 km padding, and refuses incomplete DEM coverage. The TPI is the existing square-window convention. The source is a DSM, not a bare-earth survey. No sector labels are inferred from elevation alone.

Workflow `geo05-ax-e2.yml` generates replay and relief artifacts separately. Network failure or a source hash change blocks relief, not the offline replay. These are diagnostic results, not an operator inventory or production estimate. The workflow must pass before updating archived inventories or merging.

Local replay:
```bash
python scripts/geo05_ax_replay.py --out-dir /tmp/ax-replay
```

## AX-E4a · Historical hydraulic constraints (17-12-2026)

Source recovered: [CRC Occitanie official audit, 2018–2022](https://www.ccomptes.fr/sites/default/files/2023-12/OCR2023-87.pdf), pp. 13, 33–34. Structured historical facts are in `datos/innivacion/ax-historico-crc-2023.json`; this supersedes the corresponding *unverified* candidate figures above only for the historical period. Current fleet, actual usable storage, instantaneous flow, pump efficiency, water temperature and present authorization remain UNKNOWN. The 100,000 m³ reserve contribution is a seasonal water volume, not reservoir capacity.

The reported EDF lift of 1,030 m implies a static energy floor of approximately 2.806 kWh/m³ of EDF-origin water, excluding losses. The historical 1,800 MWh / 250,000 m³ ratio is 7.2 kWh/m³ for the whole production system, not a pump efficiency estimate. Do not apply the generic E4 pumping assumption of 0.7 kWh/m³ to that lift. The independent E4a helper implements a hypothetical reservoir mass balance and static pumping sensitivity; it does not represent the actual network topology or enable production forecasts. The official PDF text was retrieved; image rendering was unavailable.

```bash
python -m unittest discover -s tests -p test_geo05_ax_hidraulica.py
python scripts/geo05_ax_hidraulica.py --out /tmp/ax-hydraulics.json
```

## AX-E4b · Hourly thermal water-demand coupling

E3 shadow and synthetic inputs feed the existing generic Tw-dependent machine demand curve, with the three inherited parameter sets explicitly marked as assumptions. The mapped sample is not scaled to the historic fleet. Missing Tw is represented by a zero-to-nominal contribution bound; this is a bound on the modelled thermal demand, not on actual production. Wind stops, actual hydraulic topology, machine electricity and retention are not inferred. A hypothetical reservoir trajectory requires a complete explicit scenario; unknown demand invalidates subsequent storage states. The EDF static lift is accounted for only on the EDF-origin refill, not all withdrawals. Current operational delivery, energy and retained snow remain UNKNOWN.

ICON-EU EPS: added per-field/member source availability, timestamp range and paired T/Td coverage diagnostics. No hourly interpolation, substitution or voting with missing evidence. The cause of the prior all-UNKNOWN outcome remains unconfirmed until the new run.

## AX-E4c · Standardized layer retention

A 100 mm SWE hypothetical layer is evaluated per mapped asset and deterministic model using the existing E4 conservation routine at 24/48/72 h. E3 exports paired T, Tw, unadjusted model 10 m wind and precipitation, plus the GLO-30 solstice direct-radiation proxy. Missing paired fields or radiation invalidate subsequent horizons; no weather field is silently replaced by zero. The test excludes new deposition and actual snowpack initialization. It is an empirical retention stress test, not a forecast of measured snow or production retention. A fully coupled deposition/ablation balance still requires explicit hydraulic scenarios and verified operational inputs.

Run #15 confirmed DWD temperature fields populated but all 39 dew-point member fields null (first group: 4,719 finite T samples, zero Td). DWD now requests member RH and permits a Magnus conversion only for valid same-member, same-hour T/RH when native Td is missing. Native and derived coverage are reported separately. The actual availability of RH is not presumed until CI confirms it.

## AX-E4d · Coupled hypothetical snowpack

The full hourly trajectory is now simulated separately for each deterministic model and each inherited machine scenario. Model-consistent Tw and unadjusted 10m wind determine demand; an explicitly fictitious reservoir allocates available water pro rata. The retained pack uses the E4 empirical loss terms and mass-preserving mixed-layer compaction. All shared-network weather inputs must be available; otherwise the trajectory stops and later checkpoints remain UNKNOWN. The CLI requires either an explicit scenario or `--demo`; the latter is NOT Ax infrastructure and must never be used as an operational estimate. No natural snowfall, measured initial pack, total energy or piste coverage is simulated. The equal 1,500 m² non-overlapping area per asset is an assumption, not measured skiable area. Mass conservation is checked hourly.

Run #16: ICON-EU EPS has neither valid Td nor valid member RH from Open-Meteo (39 members); do not infer moisture from another family. The standard 100 mm SWE layer stress test returned central median retained fractions 90.6%, 83.8% and 74.15% at 24/48/72h respectively; these are model results for a hypothetical layer, not observed losses.

## AX-E5a · Forensic evidence, 23 Nov–15 Dec 2026

The frozen analysis period covers 23 complete 17–09 UTC nights. E5a reuses the 13 mapped elevation/location groups and queries Previous Runs day0, D-1 and D-3 at fixed lead offsets. It preserves returned fields in separate hashed artifacts and evaluates uninterrupted four-hour Tw thresholds. Day0 is a retrospective model baseline, not observation; fixed-lead archives are not individual frozen full forecasts. The public evidence ledger distinguishes planned opening dates from verified operations. No instrumental local Tw or timestamped snowmaking operation truth has yet been obtained; skill and actual production remain null. The tourism office lists 300 guns without a dated inventory; do not override the historical CRC record or enable fleet scaling.

Run #17 passed all seven geospatial jobs and both Python regression jobs. The full hypothetical network trajectory completed 240 h for ECMWF only; the other three models lacked complete shared-network weather coverage at hour zero. No claim of multimodel full-network prediction is made.

## AX-E5b · Independent French station observations

Météo-France [hourly climatology](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires), open license 2.0, UTC. Select the unique Ariège 2025–2026 compressed resource by title and archive its URL, ID and SHA-256. Candidate station IDs: Ax Saquet 09032403, Ax-les-Thermes 09032001, Ascou Lavail 09023002. The source rows themselves must establish coordinates, elevation, paired temperature/humidity availability and quality. Quality 0/1 is the strict evaluation policy; quality 9 is provisional and separately reported; 2 and missing flags are excluded. Duplicate station-hours are rejected. Compare archived D-1/D-3 forecasts at the exact measured coordinates and elevation, not at a resort group or via retrospective D0. No validated skill claim from this small sample. No production observations are inferred from weather. Source documentation: https://confluence-meteofrance.atlassian.net/wiki/spaces/OpenDataMeteoFrance/pages/621510657/ and https://confluence-meteofrance.atlassian.net/wiki/spaces/OpenDataMeteoFrance/pages/669188141 .

## AX-E5b follow-up · Department-wide coverage audit

Run #19 completed the four-model forensic reconstruction: at Tw <= -2 C, 4 consecutive hours, out of 299 group-nights per model and lead, ECMWF D0/D1/D3 = 262/264/271; Météo-France = 236/234/221; GFS = 202/195/201; ICON = 190/176/160. No unknowns in these counts; no observation-based skill inferred. Evidence: https://github.com/bionic0x/meteoportinatx/actions/runs/50010168276/artifacts/17094994201 .

The initial three-station download returned no rows at Saquet or Ax-les-Thermes and 544 rows at Ascou Lavail (1090 m), but no accepted paired Tw. The archive job explicitly reported failure despite the non-blocking CI step. Evidence: https://github.com/bionic0x/meteoportinatx/actions/runs/50010168276/artifacts/17094709917 .

Audit all department 09 stations for raw T/RH availability and quality flags before selecting additional observation sites. The predeclared selection rule is nearest station within 35 km of the Ax POI per altitude band (0–999, 1000–1699, 1700–2999 m), with at least 75% strict paired coverage over the requested period. Candidate sites remain distinct from Ax pistes; all forecasts must be queried at the station's own coordinates/elevation. No model error is used to select stations and quality filters are unchanged. The department inventory and selection are saved separately.

## AX-E5c · Common-support verification

Run #20 selected Aston (09024004, 1781 m, 10.37 km) and Léran (09161003, 391 m, 33.33 km), each with 511/544 strict paired T/RH hours. Ascou Lavail has 512 validated T hours and zero raw RH hours. Saquet and Ax-les-Thermes had no rows. Artifact: https://github.com/bionic0x/meteoportinatx/actions/runs/50014043865/artifacts/17097525838 .

At Aston, descriptive D-1 accuracy for Tw <= -2 C was GFS 14/15, ICON 12/15, Météo-France and ECMWF 9/15. At -4 C ECMWF had six false positives in ten evaluated nights at both leads. These are small-sample results, not calibration or validated skill. No operational weights are changed.

E5c evaluates models on identical observed nights, reports confusion matrices, balanced accuracy (undefined without both classes), frequency bias and critical success index. Persistence is deliberately conservative: observed night two calendar days earlier for D1, four for D3, to avoid using a night that may still be ongoing at forecast issuance. Compare models and persistence on their common subset only. This is a fixed-lead benchmark, not a reconstruction of exact issuance times. A separate Aston–Ascou paired temperature contrast is computed without RH imputation; distinct valley locations preclude proving a local vertical inversion from the contrast alone.

## AX-E6a · Ski network graph

Run #21: Aston–Ascou paired temperatures show 257/512 hours with Aston warmer (maximum +8.5 C). At Aston, D1 Tw <= -2 C on seven persistence-matched nights: GFS/ICON 6/7, ECMWF/Météo-France 3/7, persistence 2/7. At -4 C only one positive among ten common nights; ICON detects it without false alarms, GFS misses it, ECMWF generates six false positives. No weight calibration. The two unused imports blocking general CI are removed.

E6a extracts a frozen piste-only graph from the November archive, with distinct shared-node and exact-coordinate candidate graphs. The original query excluded lifts; a separate new bounded Overpass query requests pistes and lifts with node IDs. Do not mix snapshot dates. No inferred proximity connections, downhill direction, skiable vertical, official inventory or operational opening. ODbL attribution retained. DEM along-track and directed graph validation remain separate tasks.

## AX-E6a · Frozen downhill topology

The graph uses the 109 classified OSM downhill ways, connecting exactly equal coordinates only. The original extraction lacks lift ways and OSM node IDs, so coordinate equality is a geometric proxy rather than proof of navigable junctions. No snapping or intersection inference is applied. GLO-30 samples provide endpoint elevation and a diagnostic direction hint only when the elevation difference is at least 10 m (uncalibrated design threshold). No directed ski routing, commercial length, official piste count, open status or lift connectivity is claimed. Connected components are geometric; elevation range is not connected vertical descent. ODbL attribution retained. The next stage requires independently archived lift geometry and OSM node identities.

## AX-E6b · Independent lift capture and CI repair

Run #23 exposed an obsolete duplicate ski-graph job invoking the new frozen graph CLI with old arguments. The frozen topology remains in the relief job; the separate ski-graph job now archives a new Overpass capture with original OSM node IDs, restricted to the Ax boundary by midpoint. Lift endpoint sharing is tested by node identity, not proximity. This is diagnostic only; valley access outside the boundary, transfers, operating status and official lift totals remain unverified. Separate artifact names and directory creation prevent the earlier collision and status-file error.

## AX-E6c · Connected elevation envelopes (not routes)

Run #24: frozen downhill graph 109 ways, 1,989 vertices, 2,073 edges, nine geometric components, 72.546 km accumulated length and 1376.54–2342.53 m DSM range. Independent lift capture: 23 ways and 33 shared piste endpoint records out of 46. Neither lift ways nor accumulated lengths are official inventory figures. Component-wise elevation envelopes now prevent combining isolated high and low points into a claimed connected vertical. They remain undirected and do not establish skiable descent or sector identities. The 1,564 UNKNOWN direction hints prevent an operational directed route claim. Fixed unused import causing general CI F401.

## AX-E6e · Piste overlay

Join frozen GeoJSON, graph, E3 model-specific hourly Tw and optional E4c standardized-layer retention by exact OSM IDs. Source hashes are checked before joining. Only controlled geometric associations contribute to summaries; ambiguous candidates are retained separately, never counted as assigned machines. Per-model hourly coverage is explicit. No associated cannon means unknown weather coverage, not zero snowmaking. Official opening and snowmaking coverage remain null. This is a segment-level diagnostic of associated cannon locations, not a meteorological forecast for the entire piste. Sector identities and directed descent remain unverified.

## AX-E6f · Longitudinal profiles and strict descent

PR #204 merged into main on 17 Dec 2026 at 09:38 UTC. The final run #26 produced 109 piste ways, 1989 DEM-valid vertices, 2073 edges and nine geometric components. The main component spans 1376.54–2342.53 m (965.98 m elevation envelope, NOT skiable descent). Independent lift capture recovered 23 candidate lift ways and 33/46 shared piste endpoint records. Piste overlay mapped 53 controlled assets to 14 ways; 86 ambiguous and two unassociated assets remain. These results are not official infrastructure or open terrain.

E6f adds a longitudinal distance/elevation sequence per frozen way, endpoint drop, signed mean grade and gross ascent/descent. Strict descending paths are evaluated on a DAG of DEM-decreasing edges at 0, 2 and 10 m minimum edge drop sensitivity. The largest reachable endpoint difference is a diagnostic only; flat/uphill traversals may be skiable, and noisy DSM, short edges, geometric junctions and unverified directions can fragment or misrepresent routes. Neither graph envelope nor strict descent is presented as operational skiable vertical. The new capture of lifts stays separate.

## AX-E7a · Bilingual standalone piste explorer

Run #27 relief job: 109/109 longitudinal profiles; strict descending DEM sensitivity 562.84 / 488.88 / 381.50 m for edge thresholds 0 / 2 / 10 m. These are geometric diagnostics, not operational skiable vertical.

The explorer builds self-contained Spanish/English HTML review artifacts from the same hashed graph, profiles and piste overlay. Select a piste on the schematic north-up OSM network or by keyboard-accessible list, inspect its longitudinal profile and select model/hour. The display preserves UNKNOWN, shows controlled/ambiguous association counts and standardized 72 h retention. Synthetic and shadow outputs are separate and conspicuously labelled. No third-party maps or runtime network requests. No official opening or routing, no production deployment, and no integration with public Pages until review. The console's existing language preference is read when available.

## AX-E7b · Browser QA and difficulty filters

Adds a bilingual difficulty filter and legend, visible segment counts, retained language preference shared with Pirineo Nowcast, a distinct valid-asset label for Tw vs retention, larger select targets and accessible slider UTC value. Chromium regressions exercise map/list synchronization, missing Tw, language reload, keyboard slider and no horizontal overflow at 1440/390/320 px. Generated synthetic and shadow pages are tested separately, with screenshots retained in the explorer artifact. Tests also reject runtime errors and external requests. This is automated browser QA, not a complete manual WCAG audit. Lift and cannon point overlays remain separate pending a provenance-compatible spatial data contract. No public deployment.

## AX-E7c · Infrastructure layers and console integration

Run #29 generated six real Chromium screenshots and both HTML pages. Manual inspection of shadow at 1440/390/320 px identified duplicated unnamed OSM IDs, compressed map, absent axis labels and overlong issue timestamp. Updated map aspect, compact UTC date, altitude/distance references and independent toggles for frozen snow-gun points and separately captured lift ways. Geography and lift capture hashes are checked; no cross-snapshot topology is inferred. Missing lifts remain UNKNOWN. Public build is optional and non-blocking; only a fresh SHADOW page may be staged, never synthetic. The console laboratory link is hidden if the published explorer is absent. No merge/deployment in this change.
