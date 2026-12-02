# SEPI-GEO-05: producción de nieve (protocolo borrador v0.1, **sin congelar**)

**Objetivo:** medir si las ventanas previstas de innivación (panel «Snowmaking Potential», NWP experimental a 10 días)
anticipan las **condiciones observadas** de producción y, con datos de las estaciones, la **producción real**.

## 1. Dos niveles de verdad (no se mezclan)
| Nivel | Verdad | Disponibilidad |
|---|---|---|
| N1, meteorológico | Horas seguidas de Tw observada ≤ −2, −4 y −6 °C en estaciones A (y B3) a la cota de la estación de esquí | Disponible (XEMA y Météo-France), sujeto a QC |
| N2, operativo | Horas de producción declaradas por la estación (por sector y noche), con caudal o volumen si existe | **Requiere la cooperación de cada estación** (`INNIVACION-INVENTARIO.md`) |

## 2. Predicción evaluada
Fracción cruda de miembros, por familia y conjunto, de ≥ 4 h seguidas de Tw ≤ umbral en la noche (17–09 UTC),
con antelación D+1 a D+9. Se toma siempre de la **captura prospectiva congelada** (NWP-05), nunca recalculada
después.

## 3. Métricas (pre-registradas)
- **Puntuación de Brier** y su descomposición (fiabilidad, resolución e incertidumbre) por umbral y antelación.
- **Skill score** frente a la climatología de la misma noche (2015–2025) y frente a la persistencia.
- **Diagrama de fiabilidad**, con al menos 30 noches por intervalo; si no se llega, no se publica.
- **Separación por familia:** no se pondera ninguna familia por estos resultados hasta la verificación
  independiente.

## 4. Requisitos previos
- Captura prospectiva activa (NWP_CAPTURE), con al menos una temporada.
- QC de las estaciones B (OBS-03) si se usan.
- Cuando haya acuerdo con las estaciones, datos de producción con permiso y atribución.

## 5. Límites declarados
Las ventanas usan un gradiente fijo y no ven las inversiones. Una ventana fallida en el fondo de la cubeta puede
ser un acierto en la ladera. Por eso el análisis se estratifica por posición topográfica (GEO-01b).

## Capa geográfica OSM por estación (E2, 30-nov-2026)

Ejecución: workflow `osm-snow-cannons.yml`, run 46498302675, rama `claude/geo05-osm-estaciones`. La respuesta cruda de Overpass está versionada en `docs/datos/innivacion/osm/overpass-20261130.json.gz` (SHA-256 del JSON sin comprimir `f3990f29…4eadf1`), y el reproceso es reproducible con `--desde` (VI-D6, D6-04). Los datos están en `docs/datos/innivacion/osm/`, con un GeoJSON y dos CSV (cañones y pistas) por estación. Son clase C, ODbL, © OpenStreetMap contributors.

| Estación | Límite OSM | Cañones OSM | Pistas OSM | Asociación cañón→pista |
|---|---|---|---|---|
| Masella | way/738140305 | 51 | 105 | 33 controladas · 16 ambiguas (dos pistas con nombre) · 2 ambiguas (tramo sin nombre) |
| La Molina | way/738132226 | **0** | 65 | — (OSM no recoge sus cañones; la cifra pública >450 sigue PENDIENTE) |
| Grandvalira | way/1575511238 | 573 | 514 | 71 controladas · 20 ambiguas (dos con nombre) · 475 ambiguas (tramo sin nombre) · 7 sin pista |
| Ordino Arcalís | way/987242424 | **0** | 29 | — |
| Pal Arinsal | way/987243867 | **0** | 65 | — |
| Font-Romeu | way/1254297385 | 0 | 86 | — |
| Les Angles | way/863006804 | 0 | 72 | — |
| Formiguères | way/1254204569 | 0 | 31 | — |
| Porté-Puymorens | way/1254211862 | 0 | 26 | — |

Lectura:
- **Cero cañones OSM no es cero cañones.** Arcalís y Pal declaran redes de innivación con caudal simultáneo de 950 y 1.640 m³/h de agua (no son número de cañones), y a La Molina se le atribuyen más de 450 cañones (PENDIENTE, sin verificar). OSM no cartografía ninguno. *(Corregido tras VI-D1/VI-D6: la versión anterior presentaba los caudales como cañones.)*
- Los 573 cañones OSM de Andorra caen todos en Grandvalira. Fuera de los límites de las nueve estaciones quedan 141 puntos, sobre todo de Ax 3 Domaines. No se reasignan.
- **Corrección aplicada:** la etiqueta `operator=Grandvalira` aparece también en los límites de Arcalís y Pal, así que la pertenencia usa solo `name`. Hay un test para ello.
- **La ambigüedad es alta en Grandvalira porque 317 de sus 514 tramos de pista no tienen nombre en OSM.** No se fusionan tramos automáticamente: cada ambigüedad lleva su motivo y se resuelve por revisión, con ortofoto o el plano oficial.
- Umbrales: D_MAX = 60 m y MARGEN = 25 m. **No están calibrados.**
- Ninguna pista lleva etiqueta de innivación en OSM, así que la cobertura lineal oficial debe venir de la propia estación (clase A, pendiente).

### Relieve, viento y radiación por cañón

`scripts/geo05_relieve.py` añade a cada cañón estas columnas, en los ficheros `*-canones-relieve.csv`:
- cota, pendiente, orientación y TPI 1.000 m del DEM V3 GLO-30 (30 m, EPSG:32631);
- índice Sx de Winstral para vientos del N, NW, W y S (DMAX 300 m, abanico ±15°);
- radiación potencial directa de cielo despejado para el 30-nov y el 21-dic, con sombreado por horizonte del DEM en un radio de 5 km. Se supone τ = 0,75 y no se incluye la difusa, así que es un índice comparativo.

Resultados (mediana y rango):

| Estación | Cota | Radiación potencial 21-dic |
|---|---|---|
| Masella | 1.922 m (1.739–2.263) | 0,73 MJ/m²/día (0–4,1); predominan orientaciones norte |
| Grandvalira | 2.286 m (1.740–2.548) | 2,9 MJ/m²/día (0–9,5) |

Sx positivo indica abrigo y negativo exposición. Es un índice geométrico, no una velocidad de viento.

### Cobertura lineal oficial (separada del inventario de máquinas)

`docs/datos/innivacion/cobertura-oficial.csv` reúne los agregados oficiales, clase A, del dossier 25-26 de Grandvalira Resorts y de la ficha de Masella:

| Estación | Cobertura oficial |
|---|---|
| Grandvalira | 66 % del dominio |
| Pal Arinsal | 70 % de las pistas o 68 % del dominio (el dossier da ambas cifras) |
| Ordino Arcalís | 60 % de las pistas (18 km); red nueva en Coma, carretera y Portella del Mig |
| Masella | 53 km |

Ninguna fuente publica el **listado por pista**. Las incoherencias internas del dossier se registran sin conciliar (45 frente a 53 cañones nuevos). La Molina y las estaciones francesas siguen PENDIENTE.
