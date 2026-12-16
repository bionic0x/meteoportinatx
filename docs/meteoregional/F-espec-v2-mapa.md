# F · Especificación «METEOREGIONAL v2.0» frente a la auditoría 1 y al repositorio

**Agente:** Software Architect (perfil `/tmp/ante/engineering/engineering-software-architect.md`), solo lectura, sin red.
**Fecha:** 16-12-2026. **Repo:** `/home/user/meteoportinatx`.
**Punto de partida:** `docs/meteoregional/00-contraste-consolidado.md` y anexos A–D. No repito lo que ya está ahí; lo cito por ID (H-xx, 01-a, 4.4a…).
**Fuente de la v2.0:** solo el resumen [`espec-v2-resumen.md`](espec-v2-resumen.md), no el texto original.

**Tests ejecutados (OBSERVADO):** `python -m unittest` sobre `test_coverage_freshness`, `test_h1_coverage`, `test_pirineo_meta`, `test_spatial_pairing`, `test_wet_bulb_reference`, `test_pirineo_physics`, `test_forecast_ledger`, `test_sepi_f04_core` y `test_marine_freshness`: **136 tests, OK**. No ejecuté el selftest completo ni los tests de navegador. Los checks del selftest que cito (`check("…")` en `src/portinatx_degen.py` a partir de `:4976`) los he leído, no ejecutado.

**Leyenda:** OBSERVADO = lo he visto en el archivo o al ejecutar. SUPUESTO = inferencia que no he verificado. UNKNOWN = no comprobable sin red o sin datos.
**Severidad:** mide la carencia que queda en el repo, no el valor de la propuesta. **Esfuerzo:** S/M/L es una estimación (SUPUESTO).

---

## 1. Contrato de datos, campo a campo

Hay cuatro estructuras que la v2.0 trata como si fueran una sola:

- **(a)** contrato en vivo de Portinatx: `SourceResult` y `Channel` (`src/portinatx_degen.py:456-481`);
- **(b)** `Claim` (`:2504-2519`);
- **(c)** ledger verificable: `FORECAST_FIELDS` y `OBSERVATION_FIELDS` (`src/forecast_ledger.py:40-50`), más la envoltura `{schema, kind, id, status, captured_at, data}` (`:298-299`);
- **(d)** captura NWP congelada (`scripts/nwp_capture.py:270-291`).

El catálogo de fuentes con licencia (`src/knowledge_base.py` `SOURCE_CATALOG`, `:125` y siguientes) solo cubre los sidecars de contexto.

| Campo v2.0 | Existe (archivo:línea) | Falta |
|---|---|---|
| `source_id` / `provider_id` | (c) `source_id` obligatorio (`forecast_ledger.py:56`); `provider` en pronósticos (`:150`). (a) solo `SourceResult.name` (`portinatx_degen.py:457`). (d) `modelo` y `familia` (`nwp_capture.py:271`) | En vivo no se separa proveedor de producto. Por ejemplo, `openmeteo_det` lleva varios modelos dentro de un solo `SourceResult` |
| `product_id` | (c) `model` (`forecast_ledger.py:150`). `SOURCE_CATALOG.product` (`knowledge_base.py:128`) | No existe en (a) |
| `version` (del producto o del modelo del proveedor) | — | **AUSENTE** en todo el repo. Nadie registra la versión del modelo del proveedor; por ejemplo, el cambio de IFS y AIFS del 12-5-2026 (F1 de la v2.0) no quedaría registrado. `VERSION = "nwp-captura/0.1"` (`nwp_capture.py:48`) es la versión del capturador, no la del modelo |
| `run_time` | (d) `inicializacion_utc` con estado OK/UNVERIFIED/INCOHERENTE/MIXTO (`nwp_capture.py:273-278`). (c) `provider_run_at` (`forecast_ledger.py:152`) | En (c) es la hora de descarga (anexo A, 01-e); `ledger_shadow.py:97` usa `provider_run_at = issued`. En (a) no existe |
| `valid_time_start` / `valid_time_end` | (c) `valid_from`/`valid_to` y `observed_from`/`observed_to` (`forecast_ledger.py:151`, `:191`). (d) `primera_valida_utc`/`ultima_valida_utc` | (a) solo tiene `data_time`, un instante, no una ventana (`portinatx_degen.py:461`, `:478`) |
| `ingest_time` | (a) `fetched_at` (`:460`, sellado en `:499`). (c) `captured_at` (`forecast_ledger.py:299`). (d) `captura_utc` y `descarga_utc` | Cubierto |
| `lead_time` | (c) se deriva al puntuar: `lead_hours` (`forecast_ledger.py:610`) | No se almacena. Es derivable si `run_time` fuera fiable, y hoy no lo es en (c) |
| `geometry` | (c) `lat`/`lon` puntuales (`forecast_ledger.py:56`). (d) coordenadas pedidas frente a devueltas (`nwp_capture.py:266-268`) | No hay área, celda ni radio. La vecindad (`CFG["neighborhood"]`, `portinatx_degen.py:217-220`) no viaja con el dato |
| `vertical_coordinate` | (d) solo en perfiles: `niveles_hpa`, `reduccion_a_cota` y `superficie_modelo_m` (`nwp_capture.py:282-286`); `cota_pedida_m` frente a `cota_proveedor_m` | **AUSENTE** en (a) y (c). Una racha a 10 m y la cota de un punto de Pirineo no llevan su referencia vertical |
| `variable` / `units` | (c) diccionario cerrado `VARIABLES` con unidad canónica obligatoria (`forecast_ledger.py:27-39`, `:129-131`). (d) `unidades` del proveedor | En (a) no hay unidades: van implícitas en el nombre del campo (`Point.U` en km/h, `:489`) |
| `aggregation` | Implícita en el nombre de la variable (`tw_run_le_m2_h`, `forecast_ledger.py:36`) y en la ventana `valid_*` | **AUSENTE** como campo (max/sum/mean/instantáneo). Es justo lo que pedía T05 de la auditoría 1 (racha de periodo frente a instantánea), que sigue sin test |
| `quality_state` (VALID/PARTIAL/DEGRADED/STALE/UNKNOWN) | Siete vocabularios (anexo A, 02-c). Ledger: `qc` ∈ INSTRUMENT_QC_PASS/UNKNOWN/REJECTED (`forecast_ledger.py:197`) | Nada nuevo respecto a 02-c, salvo que la v2.0 trae el enum ya cerrado. STALE se colapsa en UNKNOWN (ver R18) |
| `quality_flags` | `obs_qc` (B0–B3 con motivos, `obs_qc.py:184-187`). `Channel.evidence` en texto libre | No hay lista de flags estructurada en (a) ni en (c). El backend rechaza «arbitrary flags» en la proyección pública (`nowcast_backend.py:146`) |
| `lineage` | (c) `family` (`forecast_ledger.py:150`) y `provenance` (token libre, `:134-135`, usado en `ledger_pirineo.py:133`). (a) `channel_root()` (`portinatx_degen.py:2499`) | Solo hay un nivel (familia o raíz). Ver §4 |
| `license` | (c) `source_license` obligatorio (`forecast_ledger.py:56`). `SOURCE_CATALOG.licence` y `licence_status` | **AUSENTE** en (a) y en (d): la captura NWP no declara licencia (grep sin resultados en `nwp_capture.py`) |
| `raw_checksum` | (d) `original.sha256` y `bytes` (`nwp_capture.py:288`). (c) `dataset_sha256` opcional (`forecast_ledger.py:133`) | En (a) no hay checksum de la respuesta bruta |
| `transform_version` | (c) `code_sha256` y `config_sha256`, opcionales y solo en pronósticos (`forecast_ledger.py:153-154`). (d) `derivados.tw_metodo` | No es obligatorio, no existe en observaciones y **no forma parte de la identidad** del registro (`identity_fields`, `forecast_ledger.py:186-187`) |

**Lectura de arquitectura:** el ledger (c) ya es el contrato más próximo a la v2.0, con 11 de 17 campos completos o parciales. La v2.0 añade cuatro campos que no existen en ningún sitio: `version` del modelo del proveedor, `vertical_coordinate`, `aggregation` y `quality_flags` estructurados. El contrato en vivo (a) es el más pobre, y la v2.0 no dice dónde aplicar el suyo. Recomiendo no tocar (a) y ampliar (c) y (d), que es donde se puntúa.

---

## 2. Cuatro ejes frente a tres

| Eje v2.0 | Repo | Evidencia | Estado |
|---|---|---|---|
| Aviso oficial como canal independiente | Eje 1 | `portinatx_degen.py:3038-3047`. Suelo en la desescalada (`:2683-2684`, FATAL_DEFECT sin override) | EXISTE (OBSERVADO) |
| `impact_probability` | Ninguno. Los ejes 2 (peligro local, `:3049-3051`) y 3 (precaución, `:3052-3054`) usan un nivel ordinal `LEVELS = quiet/watch/alert/alarm` (`:352`) | `ch_ensemble` sube el nivel según la fracción de miembros que superan un umbral (`:2043-2060`); `ch_models`, según la intensidad. **Probabilidad e intensidad acaban en la misma escala** | AUSENTE (OBSERVADO) |
| `conditional_severity` | **Solo en el prompt del chat LLM**: «Separa siempre la probabilidad de impacto … y la severidad condicional» (`src/portinatx_app.html:1715`, `:1721`; `src/pirineo_app.html:1881`; `src/pirineo_clasica.html:1153`). El motor no la calcula | grep `severidad\|severity\|condicional` en `src/*.py`: solo aparece la `severity` CAP de los avisos (`zone_sources.py:155`, `zone_report.py:135`) | AUSENTE en el motor (OBSERVADO) |
| `confidence` | `Channel.confidence` con valores «alta/media/baja» | **Fijado a mano en el constructor** de cada canal (`:1612`, `:1662`, `:1772`, `:1811`… `:2210`); nunca se reasigna (grep `\.confidence\s*=` sin resultados). Se publica (`:4502`) y se pinta (`portinatx_app.html:1216`). La «confianza» del aprendizaje (`:4257`, `:4271`) es un factor de contracción, otra cosa | NOMINAL: es una etiqueta de tipo de canal, no una confianza medida (OBSERVADO) |
| `data_quality` | `insufficient` y `rain_coverage` en el nowcast y la precaución (`nowcast_backend.py:205-207`); `coverage` | Anexo A (02-c, 04-e) y H-01 ya lo cubren | PARCIAL, sin novedad |

---

## 3. `probability_type` y vecindad

Ya cubierto en el anexo B (4.4a y 4.4b): fracciones rotuladas «sin calibrar» en texto libre, y una vecindad de 7 puntos dispersos (13–30 km) que funciona como «algún punto». Lo que añade la v2.0:

- **Tipo como enum.** Hoy el tipo viaja como prosa en tres dialectos:
  - `basis: "raw-member-fraction; uncalibrated; not forecast probability"` (`pirineo_meta.py:270`);
  - `probability_raw` renombrado a `probability_raw_uncalibrated` al puntuar (`forecast_ledger.py:617-618`);
  - nota del superensemble (`portinatx_degen.py:3319-3320`).

  No hay ningún campo que distinga `raw_ensemble_frequency`, `calibrated`, `diagnostic` u `official` (OBSERVADO).
- **Definición del evento de vecindad.** El repo implementa solo el tipo «en algún lugar del vecindario»: máximo por miembro entre puntos (`:2048-2049`, `:4599-4604`). Lo rotula en la evidencia («no equivale a probabilidad en Portinatx», `:2051-2052`) y en la UI («algún punto de la vecindad», `portinatx_app.html:1346`). **No existe el tipo «punto suavizado».** El radio está en la evidencia (`neighborhood_km()`, probado en `test_spatial_pairing.py:23-37`), pero no en el JSON `p24_neigh` (`:4602`) (OBSERVADO).
- **0/N.** La UI imprime `0 %` sin decir de cuántos miembros (`portinatx_app.html:1345`, `fmtp`). Ver R06.

---

## 4. Grafo de procedencia

El repo tiene un solo nivel de dependencia por dominio, y no siempre el mismo:

- **Portinatx, fusión:** `channel_root()` (`portinatx_degen.py:2483-2500`) agrupa todos los `modelo_*`, `ensemble_ecmwf`, `trayectoria_nucleo` y `mar_bahia` en la raíz `nwp`. Para confirmar en `fuse`, eso es **más estricto** que la v2.0: ningún modelo confirma a otro (OBSERVADO).
- **Portinatx, superensemble:** `SUPER_ENS` (`:3627-3633`) solo tiene «física/IA»; el promedio es por sistema (`:3722-3724`). Esto ya figura como H-02.
- **Pirineo:** familia institucional (`pirineo_meta.py:39-55`). El comentario de `:47` menciona «mismo análisis inicial», pero solo como justificación en prosa.
- **Ledger:** `family` es un token libre.

Campos del grafo v2.0 y lo que hay de cada uno:

| Campo | Qué hay |
|---|---|
| `model_family` | Lo de arriba |
| `initial_conditions` | Solo prosa (`pirineo_meta.py:47`) |
| `boundary_model` | AUSENTE: no hay HARMONIE (grep `harmonie` sin resultados en `src/` y `tests/`); AROME HD no declara su contorno |
| `data_assimilation` | AUSENTE |
| `postprocessing` | (c) `provenance` |
| `delivery_provider` | Implícito: todo pasa por Open-Meteo, y no está separado de `model_family` |

---

## 5. Pruebas R01–R21

| R | Propuesta | Test o check existente | Estado | Equivale a |
|---|---|---|---|---|
| R01 | Radar ausente → DEGRADED/PARTIAL sin rebajar el peligro | `test_old_radar_source_status_ok_is_unknown`, `test_future_radar_is_unknown` (`tests/test_h1_coverage.py:55`, `:62`); `test_frozen_radar_…` (`tests/test_coverage_freshness.py:116`); checks «radar sin datos → UNKNOWN» (`portinatx_degen.py:5154`) y F7 (`:5280-5283`) | EXISTE en el motor; la UI lo contradice (H-01) | T01 |
| R02 | Mismo IFS por dos proveedores = una evidencia | `test_same_family_but_same_root_does_not_confirm` (`tests/test_fusion_alarm.py:71`); `test_url_families_and_reject_unknown` (`tests/test_pirineo_meta.py:90`); raíz única `nwp` | PARCIAL: no hay ningún caso con el **mismo modelo por dos proveedores**, porque hoy todo llega por Open-Meteo (SUPUESTO: no hay segundo proveedor del IFS) | T02 |
| R03 | IFS control + AIFS: dependencia de inicialización | `test_aifs_shadow_never_changes_operational_result` (`tests/test_pirineo_meta.py:199`) | PARCIAL en Pirineo; AUSENTE en el superensemble de Portinatx (H-02) | T02 |
| R04 | HARMONIE + IFS: dependencia de contorno | — | **AUSENTE**. No hay concepto de contorno | nueva |
| R05 | 850/925 bajo la superficie enmascarados | `test_pressure_levels_below_terrain_are_discarded` (`tests/test_pirineo_physics.py:52`) y otros 5 (anexo C) | EXISTE | T07 |
| R06 | 0/N miembros no implica imposibilidad | `test_partial_snow_is_unknown_but_complete_zero_is_zero` (`tests/test_pirineo_meta.py:33`) prueba lo contrario a propósito: un 0 completo es 0. Check de <10 miembros (`:5070`) | **AUSENTE**: ningún test exige un límite de resolución 1/N ni el texto «0 de N». La UI pinta `0 %` (`portinatx_app.html:1345`) | distinta de T12 (T12 = 0 miembros; R06 = 0 de N) |
| R07 | Vecindad de 25 km rotulada como no puntual | Check «50 % en la vecindad no se confunde con 0 % en el punto» (`portinatx_degen.py:5066-5067`); `test_evidence_shows_the_real_radius` (`tests/test_spatial_pairing.py:30`) | PARCIAL: probado en la evidencia de texto, no en el JSON `p24_neigh` ni en la UI | (4.4b) |
| R08 | CAPE/DCAPE alto sin tormenta observada no es impacto | Se cumple por construcción (`:1968-1980`); no hay DCAPE (H-06) | SIN TEST | T03 |
| R09 | Núcleo de lluvia desplazado con frente de racha en la costa: se mantiene la rama de viento | F9 solo prueba el techo del frente lejano (`:5296-5300`) | **AUSENTE**. Además, el eje de **peligro local no incluye `frente_racha`** (`:3050-3051`; ver V2-05) | T04 |
| R10 | Cambio de viento sin precipitación: evaluar outflow | `gust_front()` usa ΔT, ΔP, ΔU y ΔTd, sin lluvia (`portinatx_degen.py`, `def gust_front`); check de racha homogénea (`:5081-5082`) | Por construcción; SIN TEST explícito «sin lluvia» | T04 (parte) |
| R11 | Oleaje mar adentro no implica run-up en la cala | Solo una etiqueta: «es una cota, no la ola en la cala» (`INDEX_STATUS["oleaje_costa"]`, `:3310`) | **AUSENTE** (grep `runup\|asomer\|oleaje_costa` en `tests/` sin resultados) | nueva |
| R12 | Acumulación de flujo no es caudal | — | No aplica hoy: no se calcula acumulación de flujo (grep sin resultados) | nueva (paquete 10, aplazado) |
| R13 | La compactación conserva el SWE | `test_dswe_equals_gains_minus_losses`, `test_missing_extreme_makes_dswe_unknown_not_zero` (`tests/test_sepi_f04_core.py:33`, `:47`) | PARCIAL: balance de masa del análisis SEPI; no hay modelo de compactación | nueva (paquete 11, aplazado) |
| R14 | Stull en alta montaña marcado, o psicrometría | `test_psychrometric_matches_engine_and_differs_from_stull_at_altitude` (`tests/test_pirineo_physics.py:66`); `test_without_elevation_falls_back_to_stull_and_says_so` (`tests/test_wet_bulb_reference.py:53`) | EXISTE | (7.3) |
| R15 | Cañón sin ficha no da producción certificada | `test_resort_without_assets_is_unknown`, `test_every_assumption_has_reason` (anexo C) | PARCIAL (H-08) | T10 |
| R16 | Boletín oficial de aludes visible y separado | Validador: solo organismos oficiales y `null` más allá de D+2 (`src/pirineo_esqui.py:161-162`, `:180-181`). Test de navegador: `#off-aludes` contiene «boletín oficial» (`tests/test_pirineo_v2_browser.py:150`) | EXISTE, pero el validador no tiene test unitario propio (SUPUESTO: no lo encontré con grep) | (7.4) |
| R17 | Observación extrema no corroborada: se conserva con flag | `test_any_single_channel_at_three_is_capped` (`tests/test_fusion_alarm.py:40`); `obs_qc` marca y no corrige | EXISTE | T11 |
| R18 | Fuente crítica caducada → STALE | `test_every_channel_has_an_age_limit`, `test_stale_and_empty_inputs_never_count_as_observation` (`tests/test_coverage_freshness.py:72`, `:88`) | EXISTE, pero **el estado se colapsa**: `apply_freshness` deja `available=False, level=0` y solo escribe «STALE → UNKNOWN» en la evidencia (`portinatx_degen.py`, `def apply_freshness`). STALE no se distingue de UNKNOWN como estado | (02-a/b) |
| R19 | La desescalada exige evidencia positiva o una expiración documentada | `deescalation_decision` (`:2670-2720`); checks `:5019`, `:5089`, `:5237-5247`, `:5150-5152` (la escorrentía manual caduca a las 6 h); `test_no_descent_with_missing_rain` (`tests/test_h1_coverage.py:30`); `test_hysteresis_holds_while_rain_family_unknown` | EXISTE. Matiz: el retador solo acepta como evidencia positiva un **pluviómetro** (`:2696-2705`), no una medida de viento | (9, histéresis) |
| R20 | Un pronóstico pasado no se puede editar | `test_duplicate_identity_replays_unchanged_and_rejects_revisions` (`tests/test_forecast_ledger.py:124`); `test_tampered_local_record_blocks_scoring` (`:172`) | EXISTE (en local) | T14 |
| R21 | Cambiar el calibrador exige versión nueva y validación fuera de muestra | `test_future_information_rejected_and_weight_gate` (`tests/test_pirineo_meta.py:135`); `test_validacion_dejando_una_estacion_fuera` (`tests/test_experimento_recalibracion.py:36`) | PARCIAL: `config_sha256` y `code_sha256` son opcionales y no entran en la identidad, así que ningún test exige versión nueva | T15 |

**Balance (OBSERVADO):**

| Estado | N.º | Pruebas |
|---|---|---|
| EXISTE | 7 | R01 (solo motor), R05, R14, R16, R17, R19, R20 |
| EXISTE con matiz | 1 | R18 |
| PARCIAL | 6 | R02, R03, R07, R13, R15, R21 |
| Por construcción, sin test | 2 | R08, R10 |
| AUSENTE | 4 | R04, R06, R09, R11 |
| No aplica hoy | 1 | R12 |

Son nuevas respecto a T01–T16: R04, R06 (como algo distinto de T12), R07, R09 (más precisa que T04), R11, R12, R13, R18 (estado separado), R19 y R21-versión.

---

## 6. Etiquetas epistémicas

| v2.0 | Repo (código) | Repo (documentos) |
|---|---|---|
| OBSERVADO | `EVIDENCE` (`portinatx_degen.py:2478`); el ledger da `status: "OBSERVED"` | OBSERVADO / [O] |
| FUENTE_OFICIAL | `Claim.label = "OFFICIAL"` (`:2511`); `ORGANISMOS_ALUDES` | — |
| MODELO | `label = "MODEL_ESTIMATE"`; `kind = "model"`; prohibido como EVIDENCE (`:2516-2519`) | — |
| INFERENCIA | `HYPOTHESIS` / `RADAR_ESTIMATE` / `PROXY` | SUPUESTO |
| HIPÓTESIS | `HYPOTHESIS`; `knowledge_base` `HYPOTHESIS`, `OWN_HYPOTHESIS_N2` (`knowledge_base.py:37`, `:110`); `INDEX_STATUS` EXPERIMENTAL | — |
| EJEMPLO_SINTÉTICO | «SINTÉTICO» en fixtures (`pirineo_esqui.py:242`, `tests/test_pirineo_v2_browser.py:189`) | — |
| RESULTADO_MEDIDO | — (el ledger lo marca como `EXPLORATORY_UNCALIBRATED`, `forecast_ledger.py:693`) | — |
| PROPUESTA | — | — |
| (no existe en la v2.0) | `ASSUMPTION`, `UNKNOWN` | UNKNOWN |

**Diferencia de fondo:**

- **UNKNOWN.** La v2.0 no tiene categoría para lo desconocido, que es la regla central del proyecto (CLAUDE.md §6: «UNKNOWN no es cero»). Adoptarla tal cual sería un retroceso (OBSERVADO en el resumen).
- **Etiquetas útiles.** RESULTADO_MEDIDO, PROPUESTA y EJEMPLO_SINTÉTICO sirven para documentos, no para el motor.
- **Publicación.** La proyección pública vacía `claims` (`nowcast_backend.py:211`), así que hoy ninguna etiqueta epistémica llega al público (OBSERVADO; ya visto en 01-b).

---

## 7. Hallazgos

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. | Estado |
|---|---|---|---|---|---|---|
| V2-01 | **P1** | El nivel ordinal mezcla probabilidad y severidad. «Severidad condicional» existe solo como instrucción al chat LLM; el motor no la calcula ni la publica | `portinatx_app.html:1715`, `:1721`; `pirineo_app.html:1881`; `portinatx_degen.py:352`, `:2043-2060` | Sin cambiar `LEVELS`, publicar junto al nivel del ensemble dos campos: la fracción (con tipo) y la intensidad condicionada a que ocurra (p. ej. la mediana de los miembros que superan el umbral). Así se separa la propuesta 4.3 de la auditoría 1 de los ejes | M | OBSERVADO |
| V2-02 | P2 | `Channel.confidence` es una constante por tipo de canal y se publica como si fuera confianza | `:472`, `:1612`…`:2210`, `:4502`; grep `\.confidence\s*=` sin resultados | Renombrarla en la UI («tipo de fuente») o calcularla (edad, número de estaciones, acuerdo entre raíces). No llamarla confianza mientras sea fija | S | OBSERVADO |
| V2-03 | P2 | `probability_type` va en prosa y en tres dialectos; no hay enum | `pirineo_meta.py:270`; `forecast_ledger.py:617-618`; `portinatx_degen.py:3319-3320` | Un enum de 4 valores en el ledger (campo revisado) y en el JSON del ensemble, con el radio y la definición del evento (`any_point`) junto a `p24_neigh` | S | OBSERVADO |
| V2-04 | P2 | 0/N se pinta como `0 %` sin denominador | `portinatx_app.html:1345` | Mostrar «0 de N miembros (<1/N)». Test R06 | S | OBSERVADO |
| V2-05 | **P1** | El eje de **peligro local** no incluye `frente_racha`: solo lluvia, radar, rayos, viento de estaciones y mar. Un frente de racha local entra en la precaución (`observed`, `:3033`), pero no en la tarjeta de peligro | `portinatx_degen.py:3050-3051` frente a `:3033` | Añadir `frente_racha` al eje 2 (rama de viento convectivo independiente de la lluvia, como pide la v2.0). Tests R09 y R10 | S | OBSERVADO; impacto en la UI SUPUESTO (no he abierto la tarjeta) |
| V2-06 | P1 | Desescalada: el retador solo acepta un pluviómetro como evidencia positiva. En un episodio de viento sin lluvia (tipo 20-8-2026, F3 de la v2.0), la bajada desde `alert` queda en HOLD indefinido salvo override. Es conservador, pero la condición de salida no tiene que ver con el peligro dominante | `:2696-2705` | Que la evidencia positiva sea de la familia del peligro que sostiene el nivel (`HAZARD_FAMILY`, `:2494`). Test R19-viento | M | OBSERVADO el código; el escenario es SUPUESTO |
| V2-07 | P2 | STALE colapsa en UNKNOWN: se pierde que había un dato y su valor deja de verse | `apply_freshness` (`portinatx_degen.py`, tras `:2330`) | Un estado `STALE` distinto en `Channel` y en la proyección, con la última medida visible como incertidumbre (CLAUDE.md §6: «un dato viejo sigue visible») | S–M | OBSERVADO |
| V2-08 | P1 | **Licencia PORTUS.** La v2.0 afirma que no permite transferir los datos a terceros (F9). El ledger escribe valores PORTUS (persistencia `hm0` y observaciones) con `source_license: "PORTUS-PUERTOS-DEL-ESTADO"`, y el titular decidió el 15-12-2026 versionar los `.jsonl` en el repo público. La propia doc deja la licencia «abierta» | `src/ledger_shadow.py:87-110`; `docs/FORECAST-LEDGER-P0.md:136`; PORTUS no figura en `SOURCE_CATALOG` | Que el titular verifique los términos de PORTUS antes de que haya `.jsonl` públicos con PORTUS. Mientras tanto, añadir PORTUS al catálogo con `licence_status` UNKNOWN. **Decide el titular** | S (verificar) | OBSERVADO el flujo; la licencia es UNKNOWN (sin red) |
| V2-09 | P2 | No se registra la **versión** del modelo del proveedor. Un cambio de IFS o AIFS (F1: 12-5-2026) mezclaría regímenes en la verificación sin que se note | Grep sin resultados; `nwp_capture.py:48` es la versión del capturador | Campo `provider_model_version` (UNKNOWN si no se publica) y una fecha de corte por cambio conocido | S | OBSERVADO que falta; las fechas de F1 son UNKNOWN |
| V2-10 | P2 | La identidad del ledger no incluye `config_sha256`/`code_sha256`, y son opcionales. Ningún test exige versión nueva al recalibrar (R21) | `forecast_ledger.py:153-154`, `:186-187` | Obligatorios en `mode=threshold` con `probability_raw`; test R21 | S | OBSERVADO |
| V2-11 | P2 | No hay `aggregation`, `vertical_coordinate` ni `quality_flags` estructurados en el ledger ni en la captura | §1 | Añadirlos como campos revisados del ledger. Cierra T05 | S–M | OBSERVADO |
| V2-12 | P2 | Grafo de procedencia: falta `boundary_model` (R04) e `initial_conditions` como dato | §4 | Una tabla estática por modelo (familia, IC, contorno, proveedor) en `pirineo_meta`/`portinatx_degen`, con test. Útil sobre todo para AROME HD y ARPEGE, y si entra HARMONIE | S | OBSERVADO |
| V2-13 | P2 | Sin tests para R11 (oleaje mar adentro frente a cala) ni R06 | §5 | Tests de propiedad sobre `INDEX_STATUS["oleaje_costa"]` y el canal de mar | S | OBSERVADO |

**Contradicciones con la auditoría 1 (no las promedio):**

- La v2.0 propone `quality_state` con STALE como estado propio; el repo lo convierte en UNKNOWN a propósito. No es un error del repo, sino una decisión distinta (V2-07).
- Las etiquetas de la v2.0 no incluyen UNKNOWN; el repo y CLAUDE.md lo exigen (§6).

---

## 8. Qué es realmente nuevo en la v2.0 (no estaba en la auditoría 1 ni en el repo)

1. **Severidad condicional como eje calculado.** La auditoría 1 mencionaba P(S∩I) en 4.3, pero el contraste no lo trató como eje. El repo solo la pide al LLM (V2-01).
2. **Rama de viento convectivo separada de la lluvia en Portinatx.** Concretada en R09 y R10. Destapa V2-05 (el frente de racha no está en el peligro local) y V2-06 (la desescalada depende solo del pluviómetro).
3. **`probability_type` como enum y vecindad con el evento definido.** Incluye «punto suavizado» frente a «algún lugar», y el caso 0/N (V2-03, V2-04). La auditoría 1 solo pedía distinguir los tipos.
4. **Contrato con `version` del modelo del proveedor, `vertical_coordinate`, `aggregation` y `quality_flags`** (V2-09, V2-11). Nada de esto estaba en la auditoría 1 ni en el repo.
5. **Grafo de procedencia con `boundary_model`** y la prueba HARMONIE+IFS (R04). La auditoría 1 nombraba el contorno en 4.2 sin test; el repo no lo modela.
6. **Hechos externos verificables** que la auditoría 1 no daba: versiones de IFS y AIFS del 12-5-2026, licencia restrictiva de PORTUS (V2-08), radar de La Panadella fuera de servicio desde el 14-9-2026, OPERA en MeteoGate, aviso de turbonada del Govern el 20-8-2026 con racha de 91 km/h en LEIB. **Todos son UNKNOWN** hasta verificarlos con red. El de agosto, si se confirma, sería el primer registro con fuente del episodio que el contraste daba por UNKNOWN (§3 del 00).
7. **Disciplina de validación:** walk-forward, bootstrap por episodio, incluir no-eventos y fijar los umbrales después de medir la variabilidad. El ledger ya puntúa por bloque de episodio (`forecast_ledger.py:224-244`) pero no tiene bootstrap (grep: solo en `scripts/sepi/`). Es nuevo como regla, no como bloqueo: sin pares puntuables no se puede aplicar (00 §1.2).
8. **Pruebas nuevas:** R04, R06, R07, R09, R11, R12, R13, R18 (como estado), R19 (por familia) y R21 (con versión).

**Lo que la v2.0 repite o ya existe:** aviso como canal independiente, archivo append-only, enmascarar niveles bajo el terreno, psicrometría con presión, aludes solo del boletín oficial, TTL como cadencia más latencia (anexo A §5.4), T01/T07/T11/T13/T14 y el roadmap P0 (que sigue bloqueado por lo operativo, no por diseño).

## 9. Límites

- Trabajé sobre un resumen de la v2.0, no sobre el original.
- No tengo red, así que los hechos F1–F12 no están verificados. En concreto, la licencia de PORTUS (V2-08) es UNKNOWN.
- No ejecuté el selftest completo ni los tests de navegador.
- No abrí la tarjeta de peligro en el navegador para confirmar el efecto visible de V2-05.
- Un grep vacío prueba que falta una palabra, no que falte el concepto.
- Este informe y los anexos salen del mismo modelo: no es una verificación independiente.
