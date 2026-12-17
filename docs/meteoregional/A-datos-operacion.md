# A — Datos y operación: auditoría externa «METEOREGIONAL 2.0» frente al repositorio

**Agente:** Backend Architect (perfil `/tmp/ante/engineering/engineering-backend-architect.md`), solo lectura.
**Fecha:** 16-12-2026. **Repo:** `/home/user/meteoportinatx` (copia local; no es un checkout git en esta sesión).
**Alcance:** paquetes 01, 02, 03, 04, 13 y 16; tests T01, T05, T06, T11, T13, T14 y T16; sección 5.4.
**Método:** lectura de código y documentación con grep, y ejecución local de 13 módulos de test (`python -m unittest`, sin red): **188 tests, OK** (OBSERVADO).

Leyenda: **OBSERVADO** = visto en el archivo o al ejecutar. **SUPUESTO** = inferencia razonable que no he verificado. **UNKNOWN** = no lo he podido comprobar.
Severidad = cuánto importa la carencia que queda, no la propuesta de la auditoría. Esfuerzo S/M/L = estimación para cerrar esa carencia (SUPUESTO).

---

## Paquete 01 — Contrato común de datos y trazabilidad

| ID | Estado | Evidencia | Qué falta respecto a la propuesta | Sev. | Esf. |
|---|---|---|---|---|---|
| 01-a Metadatos por fuente | PARCIAL | `SourceResult` con `name, status, kind, fetched_at, data_time`, en `src/portinatx_degen.py:457-464` (OBSERVADO). `Channel.data_time` = hora del dato más reciente usado, `:478` (OBSERVADO). | No hay licencia, unidad, versión de código, hora del run del modelo ni estado de QC en el contrato de fuente de Portinatx. Pirineo usa sus propias estructuras (`_cached` en `src/pirineo.py:1285`), así que no es un contrato común entre dominios (OBSERVADO). | P1 | M |
| 01-b Afirmaciones tipadas | EXISTE | `Claim` con `epistemic` (EVIDENCE/HYPOTHESIS/ASSUMPTION/UNKNOWN), `source_root`, `scope`, `expires` y `label`, en `portinatx_degen.py:2504-2519`. Un modelo no puede ser EVIDENCE: lo impide `__post_init__` (OBSERVADO). | Solo en Portinatx; la proyección pública vacía `claims` (`src/nowcast_backend.py:211`, OBSERVADO). | P2 | S |
| 01-c Contrato de registro verificable | EXISTE (en el ledger) | Esquema cerrado con `source_id`, `source_license`, `config_sha256`, `code_sha256` e `issued_at/provider_run_at/valid_*/captured_at`. Campos no previstos rechazados en `src/forecast_ledger.py:136-141`; test `test_new_unreviewed_private_field_rejected` (OBSERVADO). | No se aplica a los datos en vivo, solo al ledger. | P2 | — |
| 01-d Trazabilidad de publicación | EXISTE | Manifiesto SHA-256 encadenado al anterior, con partes ausentes marcadas `AUSENTE` y nunca a cero: `scripts/archive_snapshot.py:61-66`. Proyección inmutable con manifiesto: `nowcast_backend.py:415-424`. `SHA256SUMS.txt` + `scripts/integrity.py` (OBSERVADO). | La cadena no es antimanipulación (lo dice el propio `archive_snapshot.py:9-10`). `archive.yml` sigue saltándose (RELEASE_STATUS.json, `notes`). | P1 | M (operativo) |
| 01-e Cuatro tiempos del modelo | PARCIAL | `docs/NWP-METADATOS.md` §1: `ciclo_utc`, `publicacion_utc`, `descargado_utc`, `ciclo_inferido_utc`, con estados OK/UNVERIFIED/INCOHERENTE, solo en sombra (`pirineo_meta.model_metadata`) (OBSERVADO). | Portinatx sella `data_time=now_utc()` en las fuentes de modelo (`portinatx_degen.py:907, 927, 978, 1173…`), y `provider_run_at` es la hora de descarga (`docs/FORECAST-LEDGER-P0.md` §7) (OBSERVADO). | P1 | M |

## Paquete 02 — Calidad y caducidad de fuentes

| ID | Estado | Evidencia | Qué falta | Sev. | Esf. |
|---|---|---|---|---|---|
| 02-a Hora de observación frente a hora de descarga | EXISTE (con excepciones) | `observation_recency`: «Judge an actual measurement UTC instant, never fetched_at or cache TTL», `portinatx_degen.py:1019-1035`. Hora sin zona → UNKNOWN. `apply_freshness` pasa a UNKNOWN lo caducado, lo que no tiene hora o lo fechado en el futuro, `:2341-2364`. Lo documenta `docs/H2-MARINE-FRESHNESS.md` y lo prueban `test_marine_freshness.py` (`test_stale_cache_is_never_misrepresented_as_fresh_measurement`), `test_coverage_freshness.py` y `test_h1_coverage.py` (OBSERVADO). | **Excepción 1:** rayos MTG-LI ponen `data_time=end` = `now_utc()` de la consulta (`:1530, :1552`). Si EUMETSAT no devuelve productos, el canal sale fresco con 0 descargas (OBSERVADO; hoy sin clave, RELEASE_STATUS). **Excepción 2:** WU `current` usa `parse_time(obsTimeUtc) or now_utc()` (`:827`) (OBSERVADO). | P1 | S |
| 02-b Edad máxima por canal | EXISTE | `CFG["channel_max_age_min"]` en `:309-312`. Test `test_every_channel_has_an_age_limit`. Un canal sin límite pasa a UNKNOWN (`:2351-2352`) (OBSERVADO). | Los límites son provisionales y sin calibrar (comentario en `:306-307`). | P2 | M |
| 02-c Cinco estados de calidad (validado/parcial/degradado/caducado/desconocido) | PARCIAL | Hay varias taxonomías sin unificar (OBSERVADO): frescura FRESH/STALE/UNKNOWN (`:1034`); QC B0–B3 con PASA/DUDOSO/FALLA (`src/obs_qc.py:17`); QC del ledger INSTRUMENT_QC_PASS/UNKNOWN/REJECTED (`forecast_ledger.py:193`); ciclo OK/NO_DATA/DEGRADED/ERROR (`scripts/forensic_cycle.py`, doc §8); sidecars `caducado/sin_datos/invalido` (`src/knowledge_base.py:224-264`); Pirineo OK/PARCIAL/UNKNOWN (`src/pirineo.py:1270`); zonas PRESENT_UNVERIFIED/UNKNOWN (`src/zone_evidence.py:56-104`). | Falta un vocabulario común publicado por dato y por fuente. «Parcial» y «degradado» por fuente no existen como estado en Portinatx; solo hay `insufficient` por familia o ciclo. | P1 | M |
| 02-d Ausencia ≠ calma | EXISTE | `fuse`: cobertura insuficiente si hay menos de 2 canales observados o la familia lluvia no tiene medida directa; en ese caso la histéresis no desescala (`:2410-2440`, `:2453-2454`). Tests: `test_only_wind_and_sea_alive_is_insufficient_and_rain_unknown`, `test_hysteresis_holds_while_rain_family_unknown`, `test_wind_and_sea_cannot_certify_dry_weather`, `test_model_with_all_none_is_unknown_not_zero` (OBSERVADO). | Ver 04-e: la interfaz no muestra el indicador `insufficient`. | P1 | S |
| 02-e QC instrumental | PARCIAL | `src/obs_qc.py` (B0–B3: marca, nunca corrige ni rellena, `:1-8`); criterio QC de PORTUS en `docs/DECISION-FORENSE-QC-Y-ALMACEN.md` §2 (OBSERVADO). | PORTUS entra como `UNKNOWN`; nadie ha cerrado el criterio (doc §5.6, bloqueante A1). `obs_qc` está cableado para Davis, no para el motor costero (SUPUESTO por los nombres; no he trazado las llamadas). | P1 | M |

## Sección 5.4 — Umbrales de caducidad: auditoría frente al código

| Fuente | Auditoría | Código real (OBSERVADO) | Comentario |
|---|---|---|---|
| Radar | ≤10 min | `radar`: 30 min (`portinatx_degen.py:310`); `radar_motion.MAX_AGE_MIN=30` (`src/radar_motion.py:30`); `zone_evidence` radar 30 (`src/zone_evidence.py:15`). Radar HF de corrientes: 90 (`:1009`) | El código es 3× más laxo. El radar AEMET tiene cadencia de 10 min (SUPUESTO); un límite de 10 min sin margen de latencia daría UNKNOWN casi siempre. Propuesta razonable: 15–20 min tras medir la latencia real. |
| Rayos | ≤10 | `rayos`: 20 (`:310`) | Más laxo, y además la «edad» es la de la consulta, no la del producto (02-a). |
| Estaciones | ≤15 | pluviómetros 45 (`:267, :309`); PWS 30 (`:304`); viento de estaciones 60; `lluvia_observada` (METAR/AEMET) 90; `obs_qc.MAX_AGE` 90 (`src/obs_qc.py:22`); Météo-France 120 (`src/meteo_france_obs.py:23`); zonas, estación 120 | Bastante más laxo. AEMET y Météo-France publican cada hora con retraso (SUPUESTO), así que ≤15 min dejaría esas redes siempre caducadas. |
| Satélite | ≤20 | **Sin límite de edad de dato.** Solo caché de 10 min (`:2997`). El satélite no es canal de decisión (no está en `channel_max_age_min`) (OBSERVADO) | Falta la caducidad si se muestra como «actual». P2. |
| Boyas | ≤30 | `mar_boyas` 120; PORTUS: oleaje 120, viento 60, nivel 120 (`:1009-1010`); persistencia de Hs en el ledger 120 (`src/ledger_shadow.py:31`) | Más laxo. PORTUS es horario (SUPUESTO); `docs/H2-MARINE-FRESHNESS.md` pide calibrarlo con la cadencia real. |
| METAR | ≤60 | `lluvia_observada` 90 (incluye METAR); test `test_stale_metar_not_alive` (4 h → no vivo) | Algo más laxo. |
| Presentación | — | `docs/DECISION-P0.md` §Contrato 3: 60 min Portinatx y 360 min Pirineo, «umbrales de presentación»; `build_site.py` rechaza `core.json` de más de 24 h (`scripts/build_site.py:39-40`) | — |

**Conclusión 5.4:** el principio (hora de observación, no de descarga) **ya está implementado y probado**. Las cifras de la auditoría son más estrictas pero no están justificadas por cadencia ni latencia. El repo declara las suyas «provisionales, no un SLA» (`:1007-1008`). Ninguna de las dos está calibrada. Lo que falta es **medir la latencia real por producto** y fijar el límite como cadencia + latencia p95 (P2, M).

## Paquete 03 — Archivo inmutable de predicciones

| ID | Estado | Evidencia | Qué falta | Sev. | Esf. |
|---|---|---|---|---|---|
| 03-a Congelación antes de la ventana | EXISTE | PROSPECTIVE solo si `now < valid_from` e `issued < valid_from`; si no, HINDCAST, sin opción de forzarlo (`src/forecast_ledger.py:180`; doc §2). Tests `test_forecast_frozen_before_validity_can_pair_with_later_obs` y `test_hindcast_excluded_even_if_claimed_issued_before_window` (OBSERVADO). | — | — | — |
| 03-b Escritura que nunca sustituye | EXISTE | `_link_immutable`: fsync + `os.link` atómico, y `ConflictError` si la misma identidad trae otros datos (`:265-284`, `:286-301`). Test `test_duplicate_identity_replays_unchanged_and_rejects_revisions` (OBSERVADO). | — | — | — |
| 03-c Diario encadenado y verificación | EXISTE | `append_journal`, `verify` con integridad VERIFICADA/ROTA/UNKNOWN (`:355-505`; doc §5.1). Tests `test_tampered_local_record_blocks_scoring` y `test_broken_bundle_checksum_is_rejected_prewrite` (OBSERVADO). | Sin firma ni sello externo: quien controla el disco puede reescribirlo todo (doc §1, §6). | P1 | M |
| 03-d Durabilidad real | AUSENTE (operativo) | `RELEASE_STATUS.json`: `forensic_state_durable: false`; almacén privado no provisionado; `archive.yml` se salta; 0 pares puntuables (OBSERVADO). | Almacén remoto, copia externa y simulacro de restauración con 20 pares (D-021 §1). Depende del titular. | **P0** | M |
| 03-e Instantáneas publicadas | EXISTE | `archive_snapshot.py` (manifiesto encadenado; `test_existing_snapshot_is_never_overwritten`) y `archive_verify.py` (`test_missing_snapshot_breaks_chain`) (OBSERVADO). | Inerte sin `ARCHIVE_REPO` ni `ARCHIVE_TOKEN`. | P1 | S (titular) |

## Paquete 04 — Motor de alertas, modo degradado e histéresis

| ID | Estado | Evidencia | Qué falta | Sev. | Esf. |
|---|---|---|---|---|---|
| 04-a Ejes separados | EXISTE (3 de 4) | EJE 1 aviso oficial (sin histéresis, caduca con el CAP), EJE 2 peligro local observado, EJE 3 precaución (`portinatx_degen.py:3038-3053`); salida `official_warning / observed_local_hazard / operational_precaution` (`:3108-3114`). Tarjetas `ax-off/ax-haz/ax-pre` en `src/portinatx_app.html:188-200` (OBSERVADO). | El **cuarto eje «calidad observacional»** no existe como eje visible: solo hay `insufficient`, `rain_coverage` y `coverage` en `core`, y la tabla de fuentes. | P1 | M |
| 04-b Histéresis | EXISTE (parcial en vocabulario) | `apply_hysteresis`: ESCALADA inmediata, «estable», retención por cobertura insuficiente o condición abierta, desescalada tras `deescalate_cycles=3` (`:2443-2465`, `:289`). Bajar es una decisión con condiciones y retador (`deescalation_decision`, `:2671-2720`). Fases de episodio ACTIVE/CESSATION/TRANSITION/CLOSURE_PROPOSED/CLOSED, con el cierre aceptado por el propietario (`:2480`, `:2944-2962`). Tests G4 y F2 del selftest (OBSERVADO). | «Cancelación» y «reactivación» no son estados con nombre. Equivalen a las fases de episodio y a la reaparición de un aviso tras caducar su firma (`:2871-2882`). Falta mapearlas, no implementarlas (SUPUESTO). | P2 | S |
| 04-c Desconocido ≠ bajo | EXISTE en el motor | `local_hazard_state` → `UNKNOWN` si el canal no está disponible (`:2289-2301`); selftest «radar sin datos → UNKNOWN en peligro local, nunca 'quiet'» (`:5154`) (OBSERVADO). | Ver 04-e: la interfaz agrega mal. | P1 | S |
| 04-d Suelo oficial | EXISTE | Bajar por debajo del aviso oficial es `FATAL_DEFECT` sin override (selftest F4, `:5260-5269`); `test_official_red_floor_is_unchanged` (OBSERVADO). | — | — | — |
| 04-e Modo degradado visible | PARCIAL | En la interfaz, `LV=["quiet","watch","alert","alarm"]` (`portinatx_app.html:726`). El eje de peligro toma el máximo de `LV.indexOf(lv)`, y como `unknown` vale −1 (`:955-963`), **con radar UNKNOWN y otro canal «quiet» la tarjeta agregada dice «quiet»**: solo la pastilla del radar dice «unknown» (OBSERVADO). La interfaz no lee `precaution.insufficient` ni `rain_coverage` (grep sin coincidencias, OBSERVADO). El aviso de cobertura insuficiente solo aparece dentro de `decision.open_conditions` cuando hay propuesta de bajada (`:967-971`), y la proyección pública del backend vacía `decision` y `exit_conditions` (`src/nowcast_backend.py:205-206`) (OBSERVADO). | Mostrar un estado «degradado / cobertura insuficiente» en la cabecera, usando `insufficient` y `families`, y no dejar que `unknown` se agregue como `quiet`. Es la carencia más concreta y barata de este bloque. | **P1** | S |
| 04-f Pirineo | PARCIAL | Pirineo es diagnóstico con avisos MeteoAlarm por país (`src/pirineo.py:748-753`, `:1356-1368`); no tiene motor de histéresis (grep sin coincidencias, OBSERVADO). | Si el producto promete alertas en el Pirineo, falta un motor equivalente. Por diseño hoy no lo promete (SUPUESTO por la cabecera `pirineo.py:14`). | P2 | L |

## Paquete 13 — Reconstrucción forense

| ID | Estado | Evidencia | Qué falta | Sev. | Esf. |
|---|---|---|---|---|---|
| 13-a Forense con Previous Runs | EXISTE | Pestaña forense D0/D1/D2 contra lecturas archivadas en ventanas locales de 23/25 h (`portinatx_degen.py:3327`, `:3868-3878`); `docs/FORENSE-PUBLICO.md` (DANA 17–20/10/2026); `docs/ARQUITECTURA-UNIFICADA.md` punto 3 corrige la hipótesis de oleaje ×2 (OBSERVADO). | Un solo episodio con impacto (n=2 días intensos), lo declara la propia arquitectura. | P2 | — |
| 13-b Pronóstico congelado frente a medida revisada | EXISTE | `src/zone_forensics.py` (exige `review_status=VERIFIED`; sin entrenamiento); tests `test_frozen_forecast_errors_baseline_brier_and_duplicates_both_zones` y `test_no_hindsight_spatial_mismatch_or_incomplete_day` (OBSERVADO). | — | — | — |
| 13-c Evidencia comunitaria | EXISTE | `src/episode_evidence.py`: sin red, con hosts permitidos, nunca promovida a verdad; `test_no_network_or_automatic_scraping` (OBSERVADO). | — | — | — |
| 13-d Forense de innivación | EXISTE (sin datos) | `docs/GEO05-FORENSE-NOV2026.md`: no hay periodos de producción observados con fecha y hora (OBSERVADO). | Datos de producción reales. | P2 | — |
| 13-e Episodio Portinatx de agosto de 2026 | UNKNOWN | grep de «agosto 2026 / 2026-08 / downburst / reventón» en `docs/` y `src/`: ninguna referencia al episodio (OBSERVADO). | La auditoría lo cita, pero el repo no contiene ese caso; no puedo confirmar el diagnóstico previo que la auditoría atribuye. | P1 | M |
| 13-f Laboratorio de episodios reproducible | PARCIAL | Hay piezas (ledger, `zone_forensics`, `geo05_forense`) pero no un catálogo de episodios con impacto y sin impacto que se reejecute (SUPUESTO: no he encontrado ese registro). | Un registro de episodios con caso negativo incluido. | P2 | M |

## Paquete 16 — Paridad ES/EN

| ID | Estado | Evidencia | Qué falta | Sev. | Esf. |
|---|---|---|---|---|---|
| 16-a Interfaz | PARCIAL (declarada) | Selector «English (partial)» y nota de traducción incompleta (`src/portinatx_app.html:165-166`); el texto de avisos y fuentes no se traduce a propósito (`:548`, `:690`). Tests de navegador: `test_portinatx_language_browser`, `test_pirineo_language_browser`, `test_hub_language_browser`, `test_decision_language_browser`, `test_device_language_browser`, `test_zone_report_i18n` (OBSERVADO). | No hay test de cobertura del diccionario: los tests comprueban cadenas concretas, no que todo texto tenga traducción. | P2 | M |
| 16-b Documentación | PARCIAL | 86 `.md` en español frente a 26 `.en.md` en `docs/` (recuento OBSERVADO). Faltan, por ejemplo, `AVISOS-VIGENCIA-AMBITO.en.md`, `DATA-PERSIST.en.md` y `ROADMAP.en.md`. Sin test de paridad: grep `.en.md` en `scripts/integrity.py` y `tests/` sin coincidencias (OBSERVADO). | Una lista de documentos que deben tener versión EN y una comprobación en CI. | P2 | S |

---

## Tests propuestos por la auditoría

| Test | Estado | Evidencia (OBSERVADO salvo que se indique) | Qué falta | Sev. | Esf. |
|---|---|---|---|---|---|
| **T01** Radar caído → degradado, nunca falso despejado | EXISTE en el motor / PARCIAL en la interfaz | Selftest `:5154`; F7 «radar sin eco con pluviómetro a 12 mm/h → UNKNOWN (hueco)» `:5280-5283`; `test_old_radar_source_status_ok_is_unknown`, `test_future_radar_is_unknown`, `test_frozen_radar_with_echoes_is_unknown_but_empty_identical_frames_are_not` | Con radar caído y pluviómetro vivo la cobertura se da por suficiente (diseño: `COVERAGE_RAIN`, `:2422-2424`), así que el nivel puede bajar a «quiet», y la tarjeta de peligro lo muestra como «quiet» (04-e). Falta un test de navegador de esa agregación. | P1 | S |
| **T05** Racha máxima acumulada ≠ instantánea | PARCIAL | `test_mean_only_does_not_substitute_for_gust`, `test_measured_zero_gust_is_not_missing`; la evidencia dice «racha máx 1 h» (`test_marine_freshness.py:110-127`) | No hay test que distinga una racha máxima diaria o acumulada de una instantánea. WU `windgustHigh` (`portinatx_degen.py:821`) es un máximo de periodo y entra en el mismo campo `G` que `windGust` (`:828`); el detector de frente de racha los usa igual (SUPUESTO sobre la semántica de WU; WU además requiere clave, hoy `sin_clave`). | P2 | S |
| **T06** CET/CEST sin desplazar ventanas | EXISTE (cobertura parcial) | `EuropeanMadrid` con `fold` (`:147-193`); días de 23/25 h (`:3873-3878`); `test_utc_offset_and_dst_are_compared_as_instants`; `test_blocks_stay_three_real_hours_across_both_changes` (`tests/test_route_grid_contract.py:182-199`); F14 reinicio a 00 UTC (`:5491`) | No he encontrado test directo de `_ledger_end_utc` ni `_midnight_local` en un día de cambio de hora (grep sin coincidencias en `tests/`). | P2 | S |
| **T11** Observación extrema no corroborada → preservar y etiquetar | EXISTE | #17: ninguna observación aislada da `alarm`, techo `alert` con motivo explícito (`:2376-2385`); `test_any_single_channel_at_three_is_capped`; `test_same_family_but_same_root_does_not_confirm`; `obs_qc` marca y no corrige (`test_range_and_thermal_coherence_mark_not_correct`); D-021: un `UNKNOWN` original no se altera retroactivamente | Etiqueta «extremo no corroborado» por dato en la salida pública: hoy queda en `reasons`, y la proyección pública de `outlook` la vacía (`nowcast_backend.py:208`). | P2 | S |
| **T13** Aviso oficial activo siempre visible | EXISTE | `test_avisos_portinatx_browser.test_vigencia_y_no_verificado` (fuente caída → «No verificado», nunca «Sin avisos»; aviso rojo con hora dudosa → nunca «Sin aviso vigente»); `test_posible_visible_sin_ser_hecho_ni_alarm`; `test_avisos_pirineo_browser.test_cobertura_por_fuente`; avisos excluidos de la traducción (`portinatx_app.html:690`) | — | — | — |
| **T14** Predicción histórica no modificable | EXISTE (a nivel local) | `test_duplicate_identity_replays_unchanged_and_rejects_revisions`, `test_tampered_local_record_blocks_scoring`, `test_existing_snapshot_is_never_overwritten`, `test_corrupted_file_is_an_error` | Inmutabilidad frente a quien controla el disco (sin firma ni sello externo) y almacén duradero (03-d). | P1 | M |
| **T16** Paridad ES/EN | PARCIAL | Tests de cambio de idioma en 6 superficies (16-a) | Test de cobertura del diccionario y de paridad documental (16-b). | P2 | S–M |

---

## Dónde la auditoría se equivoca o queda superada por el repo

1. **«Ausencia de datos ≠ ausencia de peligro» (5.3) se presenta como carencia, pero está implementado y probado:** `apply_freshness`, cobertura por familia, histéresis bloqueada y `UNKNOWN` por canal, con decenas de tests (`test_coverage_freshness`, `test_h1_coverage`, `test_marine_freshness`) (OBSERVADO).
2. **«Hora de observación, no de descarga» (5.4) ya es un contrato explícito** (`observation_recency`, `docs/H2-MARINE-FRESHNESS.md`), salvo las dos excepciones de 02-a (OBSERVADO).
3. **Archivo forense inmutable (8.1 / paquete 03):** el software existe y va bastante más allá de la propuesta: PROSPECTIVE/HINDCAST no forzable, enlace atómico sin sustitución, diario encadenado, simulacro de restauración con detección de overlay/tmpfs/bind mount, campaña de 90 días con estados calculados, CRPS de conjunto y bloques por episodio (`src/forecast_ledger.py`, `src/ledger_campaign.py`, `scripts/ledger_restore_drill.py`) (OBSERVADO). Lo que falta es operativo, no de diseño.
4. **Ejes y histéresis (sección 9):** tres de los cuatro ejes, la escalada inmediata, la desescalada gobernada con retador y el suelo oficial no anulable ya existen (OBSERVADO).
5. **Las cifras de caducidad de 5.4 no son mejores por ser más estrictas:** sin medir cadencia ni latencia, ≤15 min para estaciones horarias o ≤30 min para PORTUS dejarían los canales siempre en UNKNOWN (SUPUESTO sobre las cadencias). El repo ya declara sus límites provisionales y pide calibrarlos.
6. **«Open-Meteo es proveedor, no modelo» y los tiempos de ciclo** ya están tratados en `docs/NWP-METADATOS.md` (cuatro tiempos, estados OK/UNVERIFIED/INCOHERENTE) (OBSERVADO), aunque solo en sombra.
7. **Métricas (8.2):** MAE, sesgo, Brier (raw), POD, FAR, CSI y CRPS ya están en el ledger (`forecast_ledger.py:622-697`; doc «Actualización 16-12-2026») (OBSERVADO). Fuera de mi alcance detallar el resto.

## Dónde la auditoría acierta

1. **Trazabilidad y durabilidad reales (puntuación 4):** el almacén duradero no está provisionado, `archive.yml` se salta, `forensic_state_durable: false` y hay **0 pares puntuables** (RELEASE_STATUS.json; FORECAST-LEDGER-P0 §5.6). La verificación prospectiva no ha empezado (OBSERVADO). **P0.**
2. **Hacen falta cinco estados de calidad comunes:** hoy hay siete vocabularios distintos (02-c) (OBSERVADO).
3. **Cuarto eje «calidad observacional» y modo degradado visible:** el motor calcula `insufficient` y `families`, pero la interfaz no los muestra, y el eje de peligro agrega `unknown` como si no existiera (04-e) (OBSERVADO). Es el hallazgo de mayor relación impacto/esfuerzo.
4. **Hora de descarga usada como hora de dato** en rayos MTG-LI, en la lectura actual de WU y en `provider_run_at` de los modelos (02-a, 01-e) (OBSERVADO).
5. **Paridad ES/EN incompleta:** 26 de 86 documentos y una interfaz «parcial», sin test de cobertura (OBSERVADO).
6. **T05 y T06 merecen tests dedicados:** racha de periodo frente a instantánea, y ventanas locales del ledger en un día de cambio de hora (OBSERVADO que no existen; el código CET/CEST sí existe).

## Lo no cubierto

- No he trazado cada canal de Pirineo ni `decision_cards.js`. No he ejecutado los tests de navegador ni el selftest completo (`nowcast.py selftest`).
- No he verificado cadencias ni latencias reales de los proveedores (no se permitía red).
- Paquetes 05–12, 14 y 15 y tests T02–T04, T07–T10, T12 y T15 quedan fuera de mi alcance.
