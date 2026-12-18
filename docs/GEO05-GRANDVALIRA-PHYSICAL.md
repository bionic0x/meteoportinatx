# GEO-05 Grandvalira · physical replay / replay físico

ES: reconcilia los cuatro blobs de #301 y reutiliza los núcleos de Ax para perfiles longitudinales y sensibilidad del descenso estricto (0, 2 y 10 m por arista). Muestreo de celda nativa GLO-30 DSM, EGM2008, con tesela N42 E001 fijada al SHA-256 del inventario de terreno. Sin inventar cotas para huecos. Comparar métodos antes de equiparar al V3 reproyectado de Ax. Perfil, pendiente media y descenso estricto son diagnósticos geométricos, no rutas o desnivel esquiable homologado. La consulta Overpass se ejecuta en un job independiente, conserva respuesta cruda y recibo y no clasifica remontes por sector ni confirma su estado. Los remontes proyectados no son operativos. Datos sin credenciales, artefactos temporales, sin publicación.

EN: reuses existing AX graph/profile algorithms and pins both OSM snapshot and DEM tile. Native DSM cell sampling, no extrapolation or operational descent. Separate OSM capture is a buffered unclassified candidate set; no lift routing or capacity inferred. Workflow results and coverage pending. Copernicus DEM attribution: © DLR e.V. 2010–2014, © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by EU/ESA; OSM © OpenStreetMap contributors, ODbL. No production, H10, Pages or Render changes.

## Real replay evidence · 18 Dec 2026

Run [50310197415](https://github.com/bionic0x/meteoportinatx/actions/runs/50310197415), head `b22ea1a76047eb0b97876318a36dab4d2f8739de`. Physical job 155186222656: success, 9 offline regressions passed, GLO-30 tile SHA-256 verified. Artifact [17233147508](https://github.com/bionic0x/meteoportinatx/actions/runs/50310197415/artifacts/17233147508), ZIP digest `b6274aa1785e049ee5ce2b55ad0903aae0bfdca668d2c69c38b808e95e3a82e6`, expires 2027-01-17. These numbers come from the job log; artifact bytes not independently rehashed here.

| Metric / métrica | Result |
|---|---:|
| DEM-valid vertices | 11120 / 11120 |
| Complete profiles | 514 / 514 |
| Minimum DSM elevation (m) | 1673.822 |
| Maximum DSM elevation (m) | 2623.786 |
| Main component elevation envelope (m) | 949.964 |
| Strict descent threshold 0 m (m) | 520.017 |
| Strict descent threshold 2 m (m) | 470.002 |
| Strict descent threshold 10 m (m) | 350.266 |
| DEM edge direction hints known | 3088 / 12370 |
| DEM edge direction hints UNKNOWN | 9282 / 12370 |

The 950 m envelope is not a continuous descent; the strict-descending results are algorithmic diagnostics, sensitive to vertex density and DSM resolution, not measured skiable vertical. The direction threshold is per edge, not a physical minimum slope.

Independent OSM job 155186222045 failed with HTTP 406, so no lift counts or verified connections are available. The next revision uses explicit JSON Accept and the same identifying User-Agent as the existing project client, preserves error body evidence, and retains a failed job status if rejected. No bypass or substitute provider. Do not treat a failed capture as zero assets. Revalidate on next CI; no deployment.

## Independent artifact audit
ZIP downloaded and independently verified: SHA-256 b6274aa1785e049ee5ce2b55ad0903aae0bfdca668d2c69c38b808e95e3a82e6, CRC pass, graph hash matches profiles source hash, DEM hashes agree. Named way diagnostics (length m, signed endpoint drop m, rounded): Àliga way/52172909 (2860,769); Avet way/48928233 (1444,447); Gall de Bosc way/759038522 (6425,770); Esquirol way/52163745 (5032,766). These are raw OSM way diagnostics, not official piste dimensions. Gall de Bosc has five named ways, Esquirol two. Endpoint drop and strictly monotone graph descent differ; do not identify either as certified skiable vertical. Drive upload rejected connector handoff; durable Drive copy not verified.

## Second replay and profile sensitivity

Run 50315146031: physical job 155203156533 passed all 9 tests and reproduced the same graph/profile summary. Unified regression 50315146568 passed. Separate OSM job 155203155783 failed twice with HTTP 502; downloaded failure ZIP 17234524612 verified SHA-256 e9921f93cf966162b19f8edef1548aacdea12c1bb8678229e1844b644e2912c6 and CRC. Server response explicitly reports workers busy and queue full. Do not retry on every PR. Acquisition is now a separate manually dispatched research workflow, with bounded retry/backoff, failure evidence retained and failure still visible. No new lifts validated.

Distance sensitivity calculated locally on the original verified profile artifact. All 514 complete profiles processed; three synthetic regression tests passed locally. Higher endpoint orientation; approximately 30 m uniform distance resampling, then centred 60/120 m windows with endpoints preserved. 197 ways have an original point gap >90 m; interpolation does not recover missing terrain detail. Windows and thresholds are diagnostic design choices, not calibrated skiability thresholds.

| Way | Raw cumulative uphill (m) | 60 m smooth (m) | 120 m smooth (m) |
|---|---:|---:|---:|
| Àliga 52172909 | 0.88 | 0.00 | 0.00 |
| Avet 48928233 | 0.22 | 0.00 | 0.00 |
| Gall de Bosc 759038522 | 43.52 | 3.95 | 1.62 |
| Esquirol 52163745 | 15.00 | 0.60 | 0.05 |
| Median across 514 ways | 12.05 | 5.22 | 4.08 |

Smoothing reduces apparent climbs but can erase genuine counter-slopes; do not treat as validation or modify the original DSM. Preserve raw/resampled/smoothed values and missing data. No graph-level route inference. New CI pending. Physical artifact generation now includes profile-sensitivity.json; live OSM is not a PR gate because it is a separate acquisition, not part of reproducible physical evidence.
