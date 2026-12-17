# FORECAST-LEDGER-P0-A1 — Station-Aligned Prospective Verification

Especificación v1.0, 17-12-2026. A1.1: contrato estructural optativo; **no campaña, no habilidad demostrada**. Base: main 4c4895f (PR #201 integrado). G0 sigue pendiente de despliegue, permisos y recuperación real. Véase [FORECAST-LEDGER-P0](FORECAST-LEDGER-P0.md) y [RELIEVE-PREVISION](RELIEVE-PREVISION.md).

## Alcance e invariantes

Extender el ledger, no sustituirlo. Mantener hashes e identidades v1 byte a byte; v2 solo con `Ledger.add(..., schema=2)` o CLI `add-forecast --schema 2` / `add-observation --schema 2`. Importación sigue sin atestación; export v1 sin v2, bundle v2 si contiene ambos. La campaña/scoring históricos no cuentan registros A1; la presencia de registros A1 locales bloquea el contador antiguo. Usar raíz privada separada para burn-in; no publicar observaciones. A1.1 no modifica adaptadores ni activa captura. PORTUS excluido.

No confundir hora de descarga con run, coordenada solicitada con centro de malla, altura del sensor con orografía NWP, dato ausente con cero, medida derivada con observación directa, día con episodio independiente, ni CI con habilidad. No reconstruir pronósticos prospectivos a posteriori.

## Contrato de registro v2 (A1.1)

Se conservan los campos de v1 y se añaden los siguientes. Los timestamps con offset se normalizan a UTC. En A1 inicial solo Pirineo, T/precipitación/racha. Campos desconocidos rechazados.

| Campos | Regla |
|---|---|
| campaign_id, station_id, site_id, station_version, station_manifest_sha256 | Identidad de estación; site_id = station_id; catálogo versionado. |
| station_alt_m, lat, lon | Metadatos instrumentales; el adaptador no copiará coordenadas de POI. |
| aggregation, sample_at, source_window_spec_id | INSTANT T, SUM RR, MAX racha; intervalo UTC de 1h. sample_at = inicio para INSTANT, null para SUM/MAX. |
| acquired_at, dataset_sha256, episode_policy_id | Adquisición real, hash de evidencia, política de bloques. |
| forecast_group_id, prediction_variant | Agrupación de etapas: NATIVE_RAW, RAW_PROVIDER_GRID, PROVIDER_DOWNSCALED, SYSTEM_OPERATIONAL, BASELINE_PERSISTENCE, BASELINE_CLIMATOLOGY. |
| provider_run_at, provider_run_id, run_provenance, provider_available_at | Run VERIFIED con identidad y fecha; UNKNOWN con ambos null; NOT_APPLICABLE para referencias no NWP. No inventar timestamps. |
| model_orography_m, model_grid_lat/lon, grid_distance_km, delta_z_m, vertical_reference | Metadatos completos y coherentes o todos null y UNKNOWN. dz=estación−malla; distancia geodésica. No presentar salida interpolada como nativa. |
| correction_id, parent_forecast_id, config_sha256, code_sha256 | Corrección operativa exige versión y padre; hashes requeridos. |
| reference_id, reference_cutoff_at, baseline | Persistencia/climatología congeladas antes o al emitir; raw se compara por variante, no como baseline no NWP. |
| source_qc_code, qc_policy_id, source_published_at, source_timestamp, measurement_type | Observación: código QC original; DIRECT para QC PASS; MF 0/1 aceptados, 2/9/ausente no. |

Orden: run (si conocido) ≤ disponibilidad (si conocida) ≤ adquisición ≤ emisión ≤ captura < inicio de ventana para prospectividad. Una captura tardía queda HINDCAST. Metadatos y referencias estructuralmente válidos no equivalen a su verificación externa. En A1.3/A1.4 deberán resolverse hashes/manifiestos, run común, padre real, evidencia de referencia y coincidencia de ventana. Sin run verificado o malla acreditada no se atribuirá mejora a corrección de relieve.

## A1.2 — Manifiesto de estaciones

Fijar `docs/datos/ledger-a1/stations.v1.json` con station_id/version, proveedor/producto oficial, nombre, país, lat/lon WGS84, altitud y datum, tipo de terreno y estrato, altura instrumental por variable, semántica temporal, política QC, autorización, hash de metadatos y vigencia. No rellenar huecos inventando. Objetivo tentativo: 6–10 MF Cerdagne/Capcir/Haute-Ariège y 2–3 XEMA/AEMET Cerdanya sur/Masella–La Molina si QC y permisos lo permiten. Si no, limitar explícitamente alcance francés.

## A1.3 — Captura prospectiva

Conservar tres etapas para el mismo run y punto: producto proveedor sin downscaling altitudinal (Open-Meteo elevation=nan cuando esté soportado), proveedor ajustado al sensor, valor operativo propio. NATIVE_RAW solo si acreditado. Capturar metadatos efectivos por modelo, no inferir centro de malla o run del ciclo; si no existen, UNKNOWN. El adaptador actual `ledger_pirineo` usa issued como provider_run_at y copia lat/lon del POI a observación: corregir antes de A1. No mezclar fuentes ni productos en las diferencias.

## A1.4 — Ventanas, QC, referencias

T/QT: instantánea t, contenedor [t,t+1h); RR1/QRR1: suma hora previa [t−1h,t), conservar convención original de extremos; racha: FXI3s/QC correspondiente, comprobar diccionario y equivalencia con máximo NWP, no equiparar FXI histórico ni máximo 3h con 1h. Verificar campos, unidades, alturas, disponibilidad y fecha de revisión. No convertir negativos a cero. No desagregar máximos. Desacumular RR desde el mismo run, rechazar resets/ausencias. UTC estricto, DST y cambio de año. MF climatológico es diario y revisable: no fingir persistencia fresca; almacenar hora de disponibilidad real. Baselines: modelo bruto, persistencia con QC conocido antes del corte, climatología de datos anteriores a la campaña con hash. Verificar los IDs reales de referencias y padres antes de puntuación.

## A1.5 — Puntuación

Ampliar el scoring existente, no crear otro. Separar campaña/manifiesto, variable/ventana, variante, modelo, estación/estrato, horizonte y umbral. BSS solo con referencia probabilística sobre pares idénticos, indefinido si BS_ref=0. Fiabilidad con denominadores; nulo es observación QC PASS bajo umbral, no dato faltante. Registro continuo sin seleccionar temporales. Umbrales de estudio propuestos RR≥1/5 mm/h y racha≥15 m/s; ≥10 jornadas nulas completas para exploración, no prueba de suficiencia estadística. Bloques meteorológicos en manifiesto enlazado, política congelada, no alterar emisiones: separación propuesta ≥48h sin señal, con revisión de continuidad sinóptica. Bootstrap por bloques si muestra suficiente. No pesos dinámicos.

## A1.6 — Inicio de campaña

G0: #201 desplegado y retirada verificada; almacenamiento autorizado, escritura y restauración desde copia externa, hashes iguales. Borrar solo copia de prueba prescindible, nunca original. G1: manifiesto, QC/licencias, ventanas y representación física verificadas. G2: variantes del mismo run, corte temporal, referencias, hashes e inmutabilidad comprobados. G3: 72h captura continua, ≥80% slots por estación/variable primaria, sin errores temporales/unidades, primeros pares reales y nulos si ocurren, exclusiones y restauración. Esperar maduración de observaciones diarias (hasta 7 días propuestos, revisar latencia). Burn-in no cuenta para 90 días. Acta inmutable G0–G3, hora inicio, campaña, hashes, política, cadencia y referencias; nueva versión si cambian contrato o población. Reutilizar criterios operativos 90 días/2160h, ≥80% cobertura, hueco≤48h, ≥20 observaciones distintas y ≥10 días con pares, restauración; no son umbrales de habilidad.

## Regresiones y entregables

A1.1: pruebas sintéticas identidad/variantes/dz, run desconocido, cronología, agregación/unidad, QC, referencias futuras, inmutabilidad, export/import, v1, no campaña/scoring antiguo. A1.2–6: catálogo/datum/licencia, sensores vs POI, mismo run, UTC/DST, RR desacumulado/reset, FXI/FXI3s y ventanas, QC revisión, nulos, baseline caducado o entrenado con datos futuros, bloques y denominadores, G0–G3, restauración, BSS cero y cobertura real. CI no demuestra habilidad. No cambios de alertas ni outflows en A1.

Referencias a verificar por producto: https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires ; https://open-meteo.com/en/docs . La documentación de proveedor no sustituye pruebas de procedencia en datos reales.
