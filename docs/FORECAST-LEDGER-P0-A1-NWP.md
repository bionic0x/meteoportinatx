# A1.3a — Captura NWP alineada (experimental)

17-12-2026. **G0–G3 pendientes. Sin manifiesto activo, sin ledger oficial ni scoring.** Ampliación acotada de NWP-05, reutiliza sus constantes de componentes y metadatos, no cambia el capturador vigente ni los modelos de producción.

Cinco estaciones MF con cobertura Q1 72/72 T y RR1 y ubicación coincidente en el recibo #213: Aston, Cos, Formiguères, Targasonne, Serralongue. No son estaciones admitidas; alturas instrumentales ausentes. Puigmal excluido por conflicto. Solo T instantánea y precipitación horaria; racha y nieve fuera.

## Identidad de run

La [Single Runs API](https://open-meteo.com/en/docs/single-runs-api) permite solicitar una inicialización explícita; la API Forecast ordinaria mezcla pasadas. Los [metadatos](https://open-meteo.com/en/docs/model-updates) advierten consistencia eventual. El probe toma el run actualmente declarado en meta.json de cada componente no-seamless (IFS025, ICON-EU, AROME HD); rechaza inicialización desconocida, futura o anterior a 36 h. No hay CLI para elegir fecha. Solicita el mismo run para ambas variantes, únicamente ventanas estrictamente futuras después de recibir las dos respuestas. La procedencia se declara EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED; no convertir la hora de descarga en run ni afirmar atestación del proveedor. Si el servicio no ofrece el run, UNKNOWN, sin recurrir a forecast vigente.

## Comparación

Misma coordenada instrumental candidata, mismo modelo, run y cell_selection=nearest. Dos consultas: elevation=nan (sin downscaling altitudinal; RAW_PROVIDER_GRID, no NATIVE_RAW) y elevation=altitud estación (PROVIDER_DOWNSCALED). Verificar coordenadas horizontales devueltas coincidentes (≤1 m propuesto), distancia a estación ≤30 km (control grueso no criterio de representatividad), altitud solicitada en variante corregida, unidades, UTC, etiquetas únicas. Guardar metadatos y SHA-256 de ambas respuestas; los valores no se publican en logs. El delta z usa la altitud devuelta por proveedor con elevation=nan, no se declara orografía nativa. T: [t,t+1h) contenedor de instantánea; RR: [t−1h,t), suma hora previa; excluir negativos y nulls, no completar con cero. Solo comparar ventanas comunes posteriores al corte efectivo de captura. SYSTEM_OPERATIONAL queda UNKNOWN: falta relieve residual y corrección por estación/modelo/run; no aplicar corrección de un POI o un gradiente arbitrario.

`python scripts/nwp_station_probe.py`: prueba única con resumen agregado en CI y originales efímeros. `--private-dir /ruta/privada/nueva`: originales, metadatos, pares de variantes y recibo, directorio nuevo fuera del repositorio. No equivale a persistencia externa ni genera pares pronóstico-observación. Fuente: Open-Meteo y centros productores, CC BY 4.0; uso de API no comercial de investigación. No publicar datos ni activar cron. Los datos pueden ser parciales o el endpoint puede rechazar peticiones; registrar UNKNOWN. La CI del probe falla si ningún modelo produce ventanas comunes.

Siguiente: conservar bytes externamente, comprobar metadatos nativos de malla y run, añadir corrección física en puntos instrumentales sin reutilizar coeficientes de pista; después matching con observaciones posteriores, baselines y scoring en estrato experimental aislado. No se altera campaña oficial ni pesos.
