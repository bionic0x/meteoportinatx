# Informe VI-D1 · GIS: OSM, DEM y asociación cañón-pista

**Revisor:** independiente Ante/NEXUS, solo lectura. **Checkout:** `/home/claude/wt-ante`, rama `main`, commit `6c473aa`. **Fecha:** 2026-12-02.
**Paquete:** `docs/ante/paquetes/VI-D1.md` (PR #126).

## 1. Perfiles usados y hashes

| Perfil | SHA-256 medido | Esperado (16) | Resultado |
|---|---|---|---|
| `/tmp/ante/gis/gis-spatial-data-scientist.md` | `03254a9fa2a9522800eddf743b8305bc2d4b2093e233e6c9b593da6f0746c657` | `03254a9fa2a95228` | coincide |
| `/tmp/ante/gis/gis-qa-engineer.md` | `f7247c7df478d963db720562af361394454c20b6af3fc78a02791ec6624bfc38` | `f7247c7df478d963` | coincide |

Método adoptado: control de calidad por compuertas con veredicto claro y evidencia reproducible (QA), más análisis de sensibilidad a parámetros y comprobación independiente de la geometría (científico de datos espaciales).

Hashes de las evidencias del paquete: los 9 ficheros coinciden con los 16 primeros caracteres declarados (OBSERVADO).

## 2. Comandos ejecutados y resultado real

| # | Comando | Última línea / resultado |
|---|---|---|
| 1 | `cd /home/claude/wt-ante && python -m unittest tests.test_osm_estaciones tests.test_geo05_relieve -v` | `OK` (`Ran 11 tests in 0.005s`). Un `ResourceWarning` por fichero sin cerrar en `tests/test_osm_estaciones.py:93` |
| 2 | `python -I scripts/osm_estaciones.py --desde /tmp/osmest2/overpass.json --out-dir /tmp/re_vid1` + `diff -r` | Los CSV son idénticos. Los 9 GeoJSON y `resumen.json` difieren solo en `metadata.consultado_utc`: comparados sin ese campo, todos `IGUAL`. Sobran en el repo los `*-relieve.csv`, que genera otro script |
| 3 | `/tmp/ekvenv/bin/python -I scripts/geo05_relieve.py --dem-dir /home/claude/sepi-data/terrain/derived --entrada …/masella-canones.csv …/grandvalira-canones.csv --salida-dir /tmp/re_rel` + `cmp` | `masella IDENTICO`, `grandvalira IDENTICO` (51 y 573 filas) |
| 4 | Comprobaciones propias en Python (sección 3) | Ver cada hallazgo |

Nota sobre la procedencia (SUPUESTO): el volcado `/tmp/osmest2/overpass.json` (SHA-256 `f3990f2989d438a9…`) es una copia local. No he comprobado que sea el artefacto del run 46498302675. Lo que sí está OBSERVADO es que reproduce exactamente los datos versionados.

Ningún fichero de `/home/claude/wt-ante` se modificó (`git status --porcelain` vacío). Las salidas fueron a `/tmp/re_vid1` y `/tmp/re_rel`.

## 3. Comprobaciones y hallazgos

### 3.1 Comprobaciones superadas (OBSERVADO)

- **Pertenencia por polígono.** Hice un punto-en-polígono independiente por número de giro sobre los límites de los GeoJSON. Resultado: 0 de los 141 cañones de `fuera-de-limites.csv` caen dentro de alguno de los 9 límites. Los 141 están dentro del límite OSM `Ax 3 Domaines` (way/860985207); el más cercano a una de las 9 estaciones queda a unos 10,8 km del límite de Porté-Puymorens. Los 624 cañones asignados caen exactamente en su estación (0 incoherencias). Además, 624 + 141 = 765, que es el total de cañones extraídos: no se pierde ninguno.
- **`operator` no decide.** `_nombre` (`scripts/osm_estaciones.py:125-127`) solo concatena `name` y `name:*`. Lo cubre el test `test_operator_tag_does_not_assign_resort`. En los datos, los 15 límites `landuse=winter_sports` son vías (`way`) y ninguno lleva un nombre que coincida con dos estaciones.
- **Solapes.** Ningún par de los 9 límites se solapa. Con un límite sintético llamado «La Molina - Masella», un cañón queda `ambigua_estacion` con las dos candidatas y no se asigna. Es correcto.
- **Umbrales D_MAX/MARGEN.** En `masella-canones.csv` (51) y `grandvalira-canones.csv` (573) hay 0 incoherencias entre el estado y `d1`/`d2` frente a 60 y 25 m. Recalculé `d1` con los radios de curvatura WGS84 (M, N) en lugar de 111 320 / 110 540 m/°: la diferencia máxima es 0,51 m.
- **DEM.** Los 4 rásteres V3 comparten CRS EPSG:32631, resolución de 30 m, extensión y nodata NaN. El DEM no tiene celdas NaN. El cañón más próximo al borde está a 42 km, así que el horizonte de 5 km y el Sx de 300 m nunca salen del DEM. Recalculé orientación y pendiente con el método de Horn sobre `V3_z`: diferencia mediana de 0,0° y p95 de 0,0°. La orientación es el acimut cuesta abajo desde el N en sentido horario, la misma convención que usa `radiacion_potencial` (`geo05_relieve.py:86`). No hay ningún `UNKNOWN` en los CSV de relieve.
- **Cifras de relieve del doc.** Las medianas y rangos de `docs/SEPI-GEO-05.md:68-69` coinciden con los CSV: Masella 1.921,7 m (1.739,2–2.262,7) y 0,73 MJ/m²/día (0–4,08); Grandvalira 2.285,6 m (1.740,2–2.548,2) y 2,90 MJ/m²/día (0–9,52). Los ceros de radiación (14 en Masella y 33 en Grandvalira el 21-dic) son ceros geométricos reales (orientaciones norte con pendiente ≥ elevación solar), no datos ausentes.
- **Cifras de la tabla OSM del doc.** Masella 33/16/2, Grandvalira 71/20/475/7 y 317 de 514 tramos sin nombre coinciden con `resumen.json` y con mi recálculo.

### 3.2 Tabla de hallazgos

| ID | Sev. | Evidencia | Marca | Hallazgo | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| D1-01 | **P1** | `docs/SEPI-GEO-05.md:50` frente a `docs/datos/innivacion/agregados-20261130.csv:9-10,16` | OBSERVADO | «Cero cañones OSM no es cero cañones. **Arcalís declara 950, Pal 1640** y La Molina más de 450». Pero 950 y 1640 son `caudal_simultaneo` en **m³/h de agua**, no número de cañones: así figuran en el CSV y en `INNIVACION-INVENTARIO.md:19-20` y `SNOWMAKING-INTELLIGENCE.md:131`. Además, «>450» de La Molina está como `PENDIENTE, verificado=no` y aquí se presenta como «declara». Son cifras con la magnitud cambiada y una no verificada presentada como declarada, justo en el párrafo que defiende «UNKNOWN no es cero». | Reescribir: «Arcalís y Pal declaran caudal (950 y 1.640 m³/h), no un recuento de cañones: su número de cañones es UNKNOWN. La Molina >450 sigue PENDIENTE (no verificado)». | S |
| D1-02 | P2 | `scripts/osm_estaciones.py:201-207` (pistas por punto medio) y `:214` (candidatas solo de la estación) | OBSERVADO | Solo cuentan como candidatas las pistas cuyo vértice medio cae dentro del límite. Hay pistas con vértices dentro pero excluidas (Masella 6, Grandvalira 6, La Molina 2). Caso real: `node/12554715582` (Grandvalira) queda `asociada_controlada` a way/758475193 «Solanella XL» con d1 = 2,6 m. Sin embargo, way/758795069 «Bordes II» está a 6,2 m, con 2 de sus 12 vértices dentro del límite, y no entra en la comparación. Con todas las pistas, el margen sería 3,6 m < 25 m, así que debería ser `ambigua`. Es una asociación sin el control de margen completo (1 de 104 asociadas en las dos estaciones). | Evaluar el margen frente a **todas** las pistas OSM (o las que intersecan el límite más un buffer de D_MAX) y añadir un motivo `pista_fuera_de_limite`. Añadir un test. | S |
| D1-03 | P2 | `scripts/osm_estaciones.py:188-191` | OBSERVADO | La contigüidad solo compara extremos con extremos. De los 473 casos `tramo_sin_nombre_no_contiguo` de Grandvalira, en 104 las dos candidatas **comparten algún vértice** (uniones en T o por un vértice interior). La etiqueta «no_contiguo» engaña al revisor que resuelva con ortofoto. Desglose: p1 sin nombre / p2 con nombre 299; p1 y p2 sin nombre 101; p1 con nombre / p2 sin nombre 73. | Usar «comparten vértice» en lugar de solo extremos, o un motivo `tramo_sin_nombre_conectado`. | S |
| D1-04 | P2 | Medida de sensibilidad con `asociar_pista` | OBSERVADO | En Grandvalira, el resultado depende mucho de MARGEN: 71 asociadas con 25 m, **201** con 15 m y **31** con 35 m. En Masella: 33, 37 y 25. D_MAX apenas influye (Grandvalira `sin_pista` 9/7/5 con 40/60/80 m). Hay 75 cañones de Grandvalira y 9 de Masella a menos de 5 m de un umbral. Los umbrales se declaran «no calibrados» (`resumen.json`, `SEPI-GEO-05.md:54`), así que no es un defecto, pero la cifra de 71 «controladas» no es robusta. | Publicar la tabla de sensibilidad junto a los recuentos y no usar «asociada_controlada» como verdad sin revisar con ortofoto. | S |
| D1-05 | P2 | `scripts/osm_estaciones.py:233,235` y `docs/datos/innivacion/osm/resumen.json` | OBSERVADO | `canones_osm: 0` (7 estaciones) y `pistas_con_innivacion_osm: 0` (las 9) son ceros numéricos legibles por máquina. La advertencia «UNKNOWN no es cero» solo está en `metadata`, y el doc (`SEPI-GEO-05.md:44-47`) muestra 0 sin nota para Font-Romeu, Les Angles, Formiguères y Porté. El consumidor actual (`scripts/geo05_microclima.py:8-9`) declara que muestra esas estaciones como UNKNOWN; no lo verifiqué en ejecución. Cumple el criterio de forma marginal. | Añadir un campo por estación `canones_osm_significado: "recuento OSM; 0 = no cartografiado, inventario UNKNOWN"`, o emitir `inventario: "UNKNOWN"` junto al recuento. | S |
| D1-06 | P2 | `scripts/osm_estaciones.py:43,127`; prueba sintética | OBSERVADO | El patrón `^grandvalira$` se aplica al texto concatenado de `name` y `name:*`. Si OSM añade `name:ca=Grandvalira`, el texto pasa a «grandvalira grandvalira» y el límite queda `limite_UNKNOWN` (lo reproduje). El fallo es seguro (no asigna mal), pero puede vaciar la estación principal en una nueva consulta sin que lo note ningún test. | Evaluar el patrón contra cada valor de nombre por separado, no contra la concatenación. Añadir un test con `name:*`. | S |
| D1-07 | P2 | `scripts/osm_estaciones.py:140` | OBSERVADO | En multipolígonos, el rol `""` cuenta como exterior y los anillos `inner` se ignoran: un cañón dentro de un hueco contaría como dentro. Hoy no tiene efecto, porque los 15 límites son vías y no hay relaciones. | Restar los anillos `inner` en `estacion_de` o marcarlos. Añadir un test. | S |
| D1-08 | P2 | `scripts/geo05_relieve.py:48-57` | OBSERVADO (latente) | `horizonte` ignora las celdas `None` y arranca en `mejor = 0.0`: un horizonte fuera del DEM o con NaN se trata como horizonte plano, es decir, un UNKNOWN convertido en 0°, y sobreestima la radiación. Hoy no tiene efecto (0 NaN, 42 km mínimo hasta el borde), pero contradice la regla que `sx` sí cumple. | Devolver `None` (y `rad_pot = UNKNOWN`) si algún rayo pierde datos, o registrar la fracción del horizonte sin datos. Añadir un test. | S |
| D1-09 | P2 | `docs/ante/paquetes/VI-D1.md:51` frente a la salida del test | OBSERVADO | El paquete declara «8 + 4 pruebas». Hay **7** en `tests/test_osm_estaciones.py` + 4 en `tests/test_geo05_relieve.py` = 11, que es lo que se ejecuta. Faltan tests para `ambigua_estacion`, para los motivos `tramo_sin_nombre_*` y para la regla del punto medio. | Corregir la cifra a 7 + 4 y añadir los tests de D1-02, D1-03, D1-06 y D1-07. | S |
| D1-10 | P2 | `scripts/geo05_relieve.py:5-6` frente a `:96` | OBSERVADO | La docstring de uso dice `--salida masella-canones-relieve.csv`, pero el argumento real es `--salida-dir` (directorio). Si se sigue la docstring, el comando falla. | Corregir la docstring. | S |
| D1-11 | P2 | `docs/SEPI-GEO-05.md:51` | OBSERVADO | «Fuera … quedan 141 puntos, **sobre todo** de Ax 3 Domaines». En realidad están los 141 dentro del límite OSM de Ax 3 Domaines. Es conservador, no erróneo. | Precisar: «los 141 caen dentro del límite OSM de Ax 3 Domaines, estación fuera del alcance». | S |
| D1-12 | P2 | `tests/test_osm_estaciones.py:93` | OBSERVADO | `ResourceWarning`: fichero abierto sin cerrar. | Usar `with open(...)`. | S |

No encontré ninguna asignación de estación por vecino más próximo (OBSERVADO). La única asociación cañón-pista sin control completo es D1-02.

## 4. Qué NO pude comprobar

- Que `/tmp/osmest2/overpass.json` sea el artefacto del run 46498302675 de Actions (UNKNOWN). No usé la red para descargarlo.
- La exactitud real frente a terreno: posición de cañones y pistas OSM frente a ortofoto o plano oficial, y la resolución de las 495 + 18 ambigüedades (UNKNOWN; la clase C declara «sin validar con ortofoto»).
- La calidad del DEM V3 GLO-30 frente a puntos de control (RMSE) y la procedencia de las capas derivadas V3 (pendiente, orientación, TPI). Solo comprobé su coherencia interna con `V3_z`.
- La fidelidad de Sx a Winstral et al. (2002) en la elección de DMAX = 300 m y el abanico de ±15°, y el supuesto τ = 0,75. No consulté el artículo; la implementación es coherente con su docstring y los tests sintéticos pasan.
- El tratamiento de `canones_osm = 0` en el consumidor `geo05_microclima.py` y en la interfaz del laboratorio v0.7: solo leí su docstring.
- Los rasterizados y las capturas: no se aportaron.

## 5. Veredicto: **ACEPTA CON RESERVAS**

Frente a los criterios de aceptación del paquete:

| Criterio | Resultado | Base |
|---|---|---|
| Ningún cañón fuera de límite asignado | **CUMPLE** | 0 de 141 dentro de algún límite; 624 asignados coherentes; 765 = 624 + 141 (comprobación independiente) |
| `operator` no decide estación | **CUMPLE** | `_nombre` solo usa `name`/`name:*`; test específico; ningún límite real ambiguo |
| 0 en OSM nunca presentado como 0 real | **CUMPLE CON RESERVA** | El doc lo dice expresamente y el consumidor declara UNKNOWN, pero `resumen.json` lleva ceros numéricos sin calificador por estación (D1-05). El mismo párrafo del doc contrapone esos ceros a cifras mal atribuidas (D1-01) |

La reproducibilidad es bit a bit tanto para la capa OSM (salvo la marca de tiempo) como para el relieve. Reservas para el cierre: corregir D1-01 (P1, documental) antes de citar ese párrafo, y tratar D1-02 y D1-05 en el siguiente cambio. El resto son P2.
