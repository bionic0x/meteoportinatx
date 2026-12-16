# Resumen fiel de «METEOREGIONAL v2.0 — Scientific & Operational Foundation» (segundo documento pegado por el usuario, 16-12-2026)
Autor externo (citas tipo «turnNNNsearchN», de un asistente con búsqueda web). Declara: NO inspeccionó ningún repositorio; nada es capacidad implementada; no ejecutó backtests.

## Afirmaciones factuales externas (verificables en la web)
F1 ECMWF IFS/ENS ~9 km, ENS 50+1 miembros, 4 ciclos/día; AIFS Single y AIFS ENS operacionales (Single desde feb-2025, ENS desde jul-2025), ambos v2 desde 12-may-2026, rejilla N320 ~31 km, diseminación 0,25°, datos CC BY 4.0; IFS y AIFS cambiaron de versión a la vez el 12-may-2026; AIFS v2 inicializa con el control IFS reinterpolado a N320.
F2 DANA Alice: AEMET la nombró el 7-oct-2025; episodio 8–13/14 oct 2025; 70,2 mm en Sant Joan de Labritja el 12-oct.
F3 20-ago-2026 Ibiza: el Govern balear avisó de turbonada con viento como amenaza principal, rachas 70–90 km/h y puntualmente ~100; la lluvia no era la amenaza principal; después se difundió racha de 91 km/h en el aeropuerto de Ibiza atribuida a AEMET.
F4 DANA Adam: informe AEMET, lluvias torrenciales 17–19 oct 2026 en Mediterráneo peninsular y Baleares; Govern documentó actuaciones en Pitiusas el 20-oct.
F5 HARMONIE-AROME AEMET 2,5 km, Península y Baleares, 4 ciclos, contorno IFS. AROME Météo-France 1,3 km. GEFS v12 31 miembros ~25 km.
F6 OPERA CIRRUS 5 min/1 km, NIMBUS 15 min/2 km, MeteoGate CC BY 4.0.
F7 Meteocat XRAD 4 radares, producto radar–rayos cada 6 min; radar de La Panadella fuera de servicio desde 14-sep-2026 unos 5 meses por renovación. XEMA datos abiertos desde 2009, actualización 30 min.
F8 SOCIB HF radar Ibiza: corrientes, ~3 km horario, ~85 km, CC BY 4.0.
F9 Puertos del Estado (PORTUS): descargas gratuitas pero uso condicionado al propósito solicitado, exige atribución y NO permite transferir los datos a terceros → revisar antes de redistribuir o cachear en producto público.
F10 Copernicus Marine MEDSEA_ANALYSISFORECAST_WAV_006_017 1/24° (~4,6 km), horario, 2 ciclos, 10 días. EMODnet DTM 2024 1/16 arcmin, referencia LAT.
F11 PNOA/IDEIB LiDAR; MDT tercera cobertura hasta 0,5 m en Baleares; licencias compatibles CC BY 4.0.
F12 Stull ajustada a 101,325 kPa con dominio de validez; DCAPE no predice racha (mezcla/entrainment).

## Propuestas normativas
- Cuatro ejes de salida: impact_probability, conditional_severity, confidence, data_quality (+ exposición/vulnerabilidad solo para riesgo sobre receptor); avisos oficiales como canal independiente.
- Etiquetas epistémicas: OBSERVADO, FUENTE_OFICIAL, MODELO, INFERENCIA, HIPÓTESIS, EJEMPLO_SINTÉTICO, RESULTADO_MEDIDO, PROPUESTA.
- probability_type: raw_ensemble_frequency / calibrated_probability / diagnostic_probability / official_probability. Vecindad con radio y definición del evento (punto suavizado vs «en algún lugar del vecindario»).
- Grafo de procedencia: model_family, initial_conditions, boundary_model, data_assimilation, postprocessing, delivery_provider.
- Contrato de datos: source_id/provider_id, product_id, version, run_time, valid_time_start/end, ingest_time, lead_time, geometry, vertical_coordinate, variable/units, aggregation, quality_state (VALID/PARTIAL/DEGRADED/STALE/UNKNOWN), quality_flags, lineage, license, raw_checksum, transform_version.
- TTL = intervalo esperado + latencia tolerada (aprendida si no hay SLA).
- Archivo append-only; validación cronológica walk-forward, bootstrap por episodio; incluir no-eventos; umbrales de aceptación fijados después de medir variabilidad.
- Rama convective_wind independiente de lluvia en Portinatx; hidro-meteo-marino solo como investigación.
- Pirineo: sector × cota × orientación × exposición; enmascarar niveles bajo terreno; SWE conserva masa; psicrometría con presión; aludes: boletín oficial manda.
- Configuración técnica versionada fuera del prompt (source_id, cadence, latency, license, dependency_family, vertical_coordinate, accumulation_period…).
- Roadmap: P0 verdad operacional (contrato, catálogo, validez temporal, grafo de dependencias, archivo forense, 4 ejes, modo degradado); P1 probabilidades y nowcast (Brier/BSS/CRPS/FSS/fiabilidad, objetos, convective_wind; 20-ago-2026 como caso forense); P2 dominios físicos y SEPI como priors; P3 producto y multiagente solo con A/B.

## 21 pruebas de regresión propuestas
R01 radar principal ausente → DEGRADED/PARTIAL sin rebajar peligro · R02 mismo IFS por dos proveedores = una evidencia · R03 IFS control + AIFS: dependencia de inicialización · R04 HARMONIE + IFS: dependencia de contorno · R05 850/925 bajo superficie enmascarado · R06 ensemble 0/N no implica imposibilidad · R07 vecindario 25 km etiquetado como no puntual · R08 CAPE/DCAPE alto sin tormenta observada no es impacto · R09 núcleo de lluvia desplazado con gust front a costa mantiene rama de viento · R10 cambio de viento sin precipitación evalúa outflow · R11 oleaje offshore no implica run-up de cala · R12 flow accumulation no es caudal · R13 compactación conserva SWE · R14 Stull en alta montaña marcado o psicrometría · R15 cañón sin ficha no da producción certificada · R16 boletín oficial de aludes visible y separado · R17 observación extrema no corroborada se conserva con flag · R18 fuente crítica caducada → STALE · R19 desescalada exige evidencia positiva o expiración documentada · R20 pronóstico pasado no editable · R21 cambio de calibrador exige versión nueva y validación fuera de muestra.
