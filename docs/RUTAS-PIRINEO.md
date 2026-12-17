# Planificador de rutas del Pirineo (`/pirineo/ruta/`)

**Idioma / Language:** Español · [English](RUTAS-PIRINEO.en.md)

Superpone el pronóstico sobre la **posición estimada** de un track GPS según la hora de salida y el ritmo. Estado: **MVP, solo Pirineo oriental, probado con datos sintéticos y una rejilla publicada real**.

## Qué hace

1. El usuario sube un **GPX** (o usa la ruta de demostración sintética) y elige la hora de salida y el ritmo.
2. El track se remuestrea cada ~200 m. Cada punto recibe una **hora estimada** (Tobler × factor + pausas, o los tiempos grabados del track) y una **ventana** ±15 % del tiempo transcurrido.
3. En cada punto y hora se interpola la rejilla de pronóstico (espacio: bilineal; tiempo: lineal; acumulados por bloques de 3 h).
4. Se evalúa **cada peligro por separado**: lluvia, viento (racha), nieve y frío (sensación térmica). El resultado se muestra en un resumen, un mapa con relieve, un perfil con franjas por peligro y una tabla de tramos.

## Privacidad (requisito de diseño)

- El GPX se lee y se calcula **en el navegador**; no se sube ni se guarda (ni `localStorage`).
- La página no usa fuentes ni teselas de terceros: las únicas peticiones son los JSON públicos del propio sitio (`core`, `dem`, `grid`).
- `tests/test_route_page_browser.py` lo comprueba en Chrome real: cero peticiones externas, ninguna petición tras subir un track, nada del track en URL o cuerpo, solo `GET`.

## Principios del proyecto aplicados

- **Fallo cerrado.** Fuera de la rejilla, fuera del horizonte (48 h), con datos faltantes o con rejilla inválida el resultado es *sin datos*, nunca «sin riesgo». La página lo dice y el color es gris rayado.
- **Un indicador por peligro**, sin nota global.
- **Ventanas horarias**, no horas exactas.
- **Contexto ≠ observación.** Esta herramienta no emite avisos ni modifica niveles del motor.
- **Umbrales sin procedencia oficial** declarados como `UNVERIFIED` u `ORIENTATIVE` en `THRESHOLDS` (`src/route_engine.js`).

## Datos que consume

`grid.json` del Pirineo (modelo `OM_MODELS[0]`, 0,05°, paso 3 h, 48 h), ampliado en esta versión con `dew_point_2m` y `wind_speed_10m`, y con `paso_h` y `acumulado` que declaran la semántica de los acumulados: el bloque con marca `t_k` suma las horas `k..k+2` y cubre `(t_k − 1 h, t_k + 2 h]`. También `dem.json` (relieve de ~440 m) y `core.avisos` (se listan sin geolocalizar sobre la ruta).

## Física (y su paridad con Python)

- **Temperatura a la cota del track:** con la altitud de la celda y la isocero del modelo se obtiene un gradiente; si cae en 3–9 K/km se usa, si no 6,5 K/km y se marca el perfil como incierto (posible inversión).
- **Fase:** misma regla que `pirineo.snow_frac` (rampa sobre el bulbo húmedo centrada en 0,7 °C, ancho ±1 °C; HIPÓTESIS sin calibrar), con el punto de rocío a la cota del track suponiendo depresión constante. Tests de paridad numérica JS↔Python en `tests/test_route_engine.py` (solid fraction, bulbo húmedo y DEM).
- **Nieve:** en mm de agua equivalente; no se convierte a cm (la relación nieve/agua es variable).
- **Racha:** máximo de las dos salidas contiguas. En crestas y collados (DEM, anillo de 1,5 km, ≥150 m sobre el entorno) se avisa de que la racha real puede superar la del modelo; no se aplica ningún factor inventado.
- **Frío:** sensación térmica por viento (JAG/TI, T ≤ 10 °C y viento > 4,8 km/h).

## No evaluado (se declara en la propia página)

Tormentas y rayos, niebla y visibilidad, **crecidas y cruces de cauces**, aludes y estado de la nieve en suelo. Faltan fuentes (CAPE, hidrología) y no se inventan indicadores.

## Límites conocidos

- Un solo modelo determinista, sin probabilidades; 3 h de resolución temporal: los chubascos breves se diluyen.
- Dominio de la rejilla: AROME HD a 0,05°.
  - Latitud: 42,30–42,80 (42,65 si falla el bloque norte).
  - Longitud: 0,45–2,20, de Cerler al Capcir, desde el 17/12/2026 (1,45–2,20 si falla el bloque oeste).
  - Al oeste de Cerler, fuera del dominio: se marca como sin datos.
- Los factores de actividad (1,0 / 0,75 / 1,7 / 0,6) son orientativos, sin calibrar.
- Los cortes de nivel de lluvia y nieve se recuerdan de convenciones usuales, no se han contrastado con el glosario oficial.
- **Rejilla real comprobada (2026-12-08)** con el `grid.json` publicado (fixture en `tests/fixtures/`): 128 celdas en orden latitud-mayor, 7 variables, 16 bloques de 3 h (48 h), tiempos UTC. Pero en el modelo real **`freezing_level_height` llega vacío** en todas las celdas, y `snowfall` también sale vacío (es una suma de 3 h que vale null si falta una hora; sin la respuesta cruda no se sabe si el modelo no lo da o si falta una hora): el motor usa siempre 6,5 K/km (perfil «estándar», no isocero), y el último bloque de lluvia queda incompleto (UNKNOWN, no cero). La respuesta cruda de Open-Meteo no se pudo guardar: la única petición de prueba devolvió 429.
- Comprobar condiciones de uso de Open-Meteo si el sitio pasa a uso público intensivo (límite observado: 10 000 peticiones/día por IP).
- Solo GPX en el MVP.

## Rejilla real, cuota, cambio de hora y rendimiento (issue #32)

- **Cuota (429):** si Open-Meteo responde 429, `src_grid_om` lanza la excepción y `build()` publica `{"status": "error: …"}`, que el motor rechaza («Rejilla inválida») y la página muestra como error: **falla cerrado**, nunca se publica el cuerpo del error como rejilla. Con caché local de menos de 6 h se sirve la rejilla anterior marcada; en el despliegue de Pages no hay caché de la rejilla, si no hay respaldo válido, el planificador queda sin datos hasta el siguiente ciclo. Tests: `tests/test_route_grid_contract.py` (`QuotaExhausted`, con la respuesta 429 real).
- **Cambio de hora:** la rejilla se pide con `timezone=UTC` y el motor trabaja en milisegundos UTC; la hora local (`Europe/Madrid`) solo se aplica al mostrar. Tests en marzo y octubre de 2026: bloques de 3 h reales, sin horas locales duplicadas ni perdidas, y una rejilla con la hora local repetida se rechaza.
- **Tamaño de `grid.json` (2026-12-08):** 69 303 B sin comprimir; 13 638 B transferidos con gzip (GitHub Pages lo sirve comprimido).
- **Tiempo del motor (Node 22, contenedor de 4 núcleos, 30 repeticiones, mediana / p95):** `JSON.parse` + `createGrid` 0,4 / 0,7 ms; leer y preparar un GPX de 2500 puntos (~170 km, 859 muestras) 3,0 / 7,7 ms; `evaluateRoute` + `summarize` 6,1 / 15,3 ms.
- **No medido:** rendimiento en un móvil real (CPU, red móvil y navegador). Las cifras de Node son una cota inferior orientativa, no una medida en móvil.

## Siguientes fases

1. TCX/FIT y probabilidades por ensemble a lo largo de la ruta; ampliar la rejilla al Pirineo central/oscense.
2. Hidrología: cauces desde el DEM, cruces de cauces del track e indicador de lluvia acumulada aguas arriba (no es un aviso hidrológico).
3. Cuentas, rutas guardadas y enlaces compartidos (la fase con más implicaciones de privacidad).

## Verificación

`node tests/test_route_engine.cjs` (22 pruebas) · `python3 -m unittest tests.test_route_engine tests.test_route_grid_contract tests.test_route_page_browser`. El de navegador se omite sin Node, Playwright y Chrome.

**Endurecimiento del contrato de rejilla:** se exigen 48 horas UTC consecutivas. Las series ausentes, cortas o inválidas quedan en null, incluida la isocero y los acumulados incompletos. El cliente HTTP compartido no reintenta un 429. No se añade otra petición de modelo para rellenar la isocero; se conserva el gradiente estándar como estimación de incertidumbre.
## Verificación de la malla en Pages

AROME HD se descarga por bloques contiguos de 64, 64 y 48 puntos para el núcleo oriental y el norte. El oeste
(0,45–1,40 E, 20 columnas) va en bloques de hasta 4 filas, con la misma hora de inicio. Los bloques opcionales:
- si falla el del norte, o no coincide con las 48 horas UTC de la base, se conservan las 128 celdas originales;
- si falla el del oeste (también con un 429 por cuota), se publica la malla anterior intacta, con la nota «oeste»
  en `grid.json`.

La cobertura completa alcanza 396 celdas (11 × 36). Comprobado con Open-Meteo real el 17/12/2026: 396 celdas, ninguna
temperatura nula y `grid.json` de unos 202 kB sin comprimir. Coste: unas 220 celdas más por ciclo. Cada celda cuenta
como una llamada (7 variables y 48 h), así que son unas 880 llamadas más al día con el despliegue cada 6 h. Equivale
a un 9 % de la cuota diaria de 10 000, que ya se agotó el 08/12/2026. El consumo total del proyecto no está medido
(UNKNOWN). Si falla la base, Pages puede usar la malla horaria ICON-EU de ASI a 0,08° del
mismo ciclo sin pedir datos adicionales. La interfaz identifica el respaldo y su límite geográfico.
El motor no mezcla proveedores. La falta de una hora de lluvia deja el bloque sin acumulado.
Se comprueban la forma, la secuencia temporal y las muestras utilizables. Una rejilla sin datos de temperatura,
precipitación o rachas no se acepta. El número de celdas no acredita que estén disponibles todas las variables.
