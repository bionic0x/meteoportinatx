# 0.8.0-alpha — Acceptance / Aceptación

Status / Estado: research-only, NO GO for public release or operational promotion. Tracking #501; 0.7.0 #500 remains independent.

## Technical gate / Puerta técnica

- Isolated branch release/0.8.0-dev; #505 and #506 consolidated in ec5fdecf. Preserve original #386 and #441 histories, original 51 blobs and explicitly reviewed 10-path stack; four replacements must match the pinned reconciliation record.
- Require green full regression on PR and the dedicated scientific gate on the exact isolated branch HEAD after merge. Investigate legacy E1a run 50530978141: failure with zero executable jobs; root cause unverified. Do not waive a failed required check.
- Verify frozen STAC, crosswalk, SAR and radiometry ZIP sizes, byte SHA-256, CRC and canonical internal receipts without re-querying providers. Artifacts expire; archive verified originals privately before expiry, no synthetic replacement. Preserve separate masks and native support. The targeted STAC catalogue being complete does not imply nonempty product coverage.

## Evidence at cut / Evidencia al corte

| Requirement | Evidence | Gate |
|---|---|---|
| OData/STAC beta identity | 24/24 each; legacy 0/24, 50526431081 | metadata cohort only |
| SAR lineage | 16 exact CLMS products, 10 unique candidate acquisitions, 0 explicit parents, 50526431151 | blocked, never promote candidate to lineage |
| S2 native radiometry | EXACT_CONTRAST 50520100322; original SAFE read; ZIP 17323050605 | exact pilot only, independent byte audit pending |
| NDSI 20 m | code and synthetic checks; original private NetCDF + exact contrast receipt required | pending actual replay |
| TCD/CLD/SCL | offline tests and prior partial diagnostics | native QA / coverage audit pending |
| CMEMS SST/anomaly | metadata 50498846210; existing bounded authenticated local probe | no actual subset witnessed |
| Archive | existing private originals / metadata receipts | exact new ZIP archive and recurring restore pending |

## Corte del 26-12-2026: pilotos de superficie (vigente)

Datos en [`alpha-evidence-full-scope-20261226.json`](datos/geo-obs/alpha-evidence-full-scope-20261226.json).
**La puerta sigue en NO_GO: ninguna línea está completa.** Cambian diez criterios, ocho de temperatura del suelo y dos de albedo.

| Corte | Superados | Parciales | Bloqueados | No aplicables |
|---|---:|---:|---:|---:|
| 24-12-2026 | 33 | 36 | 26 | 4 |
| 26-12-2026 | 37 | 41 | 17 | 4 |

| Línea | Qué se sabe ahora | Lo que falta |
|---|---|---|
| Temperatura del suelo | Originales adquiridos, archivados y releídos. Buen contraste con la superficie medida en Weissfluhjoch, en pocos casos; **sin confirmar en el Pirineo desde 1500 m**, y con más calor en bosque. Ninguna de las 20 fechas alcanza la cobertura exigida | Regla de nube confirmada en el Pirineo, cobertura, hora por píxel, soporte efectivo, guía original de los bits de calidad y licencia |
| Albedo | Originales de ocho fechas releídos. **El producto elegido no sirve aquí** con la calidad exigida | Elegir otra fuente o aceptar menos calidad; hora, soporte, error por píxel y licencia |

Las otras siete líneas siguen como en el corte anterior. Bajar un bloqueo a «parcial» no lo resuelve: solo dice que ya hay evidencia que mirar.

## Corte del 24-12-2026: alcance completo

El titular mantiene las nueve líneas (23-12-2026). La tabla anterior es la del primer corte y se conserva. Datos en
[`alpha-evidence-full-scope-20261224.json`](datos/geo-obs/alpha-evidence-full-scope-20261224.json).
**La puerta sigue en NO_GO: ninguna línea está completa.**

| | Superados | Parciales | Bloqueados | No aplicables |
|---|---:|---:|---:|---:|
| 20-12-2026 | 26 | 31 | 38 | 4 |
| 24-12-2026 | 33 | 36 | 26 | 4 |

| Línea | Lo que falta |
|---|---|
| Temperatura del mar | Resolución efectiva, qué celdas se observaron, incertidumbre local y licencia. Es un solo día histórico |
| Catálogo STAC | Comparar huellas, licencia y decidir los cuatro criterios «no aplicable» |
| Nieve FSC | Reproducción de originales, referencia independiente, máscaras, horas y licencia |
| SCL y NDSI | Referencia independiente, máscaras fuera del piloto, hora del píxel y licencia; en NDSI, además, el error por banda |
| Radar SAR | Filiación (0 de 16), incertidumbre y reproducción |
| Albedo | Píxeles de calidad, error por píxel, restauración separada y licencia |
| Temperatura del suelo | Autorizar y ejecutar el piloto |
| Modelos H10/H11 | Observación distribuida y episodios prospectivos |

`exact_head_ci` es parcial en todas: un archivo no puede certificar la CI del commit que lo contiene. Se comprueba por
API sobre el SHA que se quiera promover.

## Promotion criteria / Criterios de promoción

**Alpha:** exact source identity, timestamp, geometry, native vs working resolution, units, masks, coverage/uncertainty, hashes and licence/attribution for each included diagnostic. Successful isolated exact-HEAD CI and reproducible real acquisition for each advertised stream, plus readback of original data or permitted private evidence. Exclude unsupported streams explicitly; never turn missing into zero. Exact SAR lineage may remain UNKNOWN only if the dependent claims and products are explicitly excluded. No operational scoring or forecast weights. An alpha label still requires owner approval.

**Beta:** preregister independent sites/dates and observation operators, match spatial/temporal support, quantify QC and missingness, evaluate calibration and error against independent reference; no extrapolation from one 4 ha pilot. Albedo and LST require separate radiometry and physical validation.

**RC1:** shadow-only integration with H10/H11 and marine context, reproducible releases, uncertainty and failure handling, prospective freeze and independent availability witness; do not convert FSC/SWS directly to SWE, or use L4 SST as cove in-situ truth.

ES: el catálogo beta y el contraste de un piloto no validan por sí mismos la nieve real. La falta de filiación SAR, cobertura instrumental, máscaras completas, SST real y licencias impide la promoción general. No se toca main, despliegues, permisos ni pesos. Ninguna etiqueta, adquisición autenticada adicional o gasto se ejecuta por este documento.
