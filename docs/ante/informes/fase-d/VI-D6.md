# VI-D6 · QA independiente: reproducibilidad y cifras inventadas (GEO-05, PR #125–#129)

**Revisor:** `testing-reality-checker` con el método de `specialized-strategic-assurance-lead`. Revisión independiente y de solo lectura: el revisor no construyó nada de lo que revisa.
**Objeto revisado:** checkout `/home/claude/wt-ante`, `main` 6c473aa (fusión del #130). `git status` sigue limpio antes y después (0 cambios). Las pruebas se ejecutaron con `PYTHONDONTWRITEBYTECODE=1` para no generar ficheros dentro del checkout.
**Fecha:** 2026-12-02.

## 1. Perfiles y hashes

| Perfil | SHA-256 medido | Esperado (16) | Resultado |
|---|---|---|---|
| `/tmp/ante/testing/testing-reality-checker.md` | `6d32fcdb114233e13902ec6372d50293b120e85d490b5e81d372c29808f988a1` | `6d32fcdb114233e1` | coincide |
| `/tmp/ante/specialized/specialized-strategic-assurance-lead.md` | `c13d8e16b60c0bfa071738a5fc0966148b54d617432279d9fcb083effb3ad1fe` | `c13d8e16b60c0bfa` | coincide |

Los 7 ficheros de evidencia del paquete coinciden con los prefijos SHA-256 de `docs/ante/paquetes/VI-D6.md`: `90d10816…`, `f9467068…`, `2945e2c0…`, `b5eaf48b…`, `c8751a5c…`, `c9b13404…` y `c77ac762…` (OBSERVADO).

Cómo se aplicó el método:
- **Reality Checker:** el veredicto parte de «NEEDS WORK» y cada afirmación se contrasta con los ficheros.
- **Assurance:** se separa lo OBSERVADO de lo SUPUESTO y lo UNKNOWN.
  - Objeto: que cada cifra publicada sea trazable y que UNKNOWN no se convierta en cero.
  - No-objeto: que los tests salgan en verde.

## 2. Comandos y resultado real

| Comando (en `/home/claude/wt-ante`) | Última línea |
|---|---|
| `python scripts/integrity.py --check` | `PASS: 663 SHA-256 files match current tree` (rc=0) |
| `python -m unittest discover -s tests -p 'test_*geo05*' -v` | `Ran 18 tests in 0.003s` → `OK` |
| `python -m unittest tests.test_osm_estaciones tests.test_innivacion_esquema -v` | `Ran 11 tests in 0.007s` → `OK` (con 3 `ResourceWarning` por ficheros CSV sin cerrar en los tests; inocuo) |

Las 29 pruebas son **sintéticas o de esquema**. Ninguna vuelve a ejecutar el pipeline contra datos reales.

Recálculos propios con Python, leyendo directamente los ficheros del repositorio:
- `osm/*.csv`, `osm/resumen.json` y `*-canones-relieve.csv`;
- `lab/v07/datos/innivacion.json` y `lab/v07/datos/simulacion.json`;
- `forense-nov2026/*.csv`.

## 3. Trazabilidad de la muestra (34 cifras)

| # | Cifra | Documento:línea | Origen en el repo | ¿Coincide? |
|---|---|---|---|---|
| 1 | 587 cañones Masella | INNIVACION-INVENTARIO.md:16 | agregados-20261130.csv (Masella, canones, A, masella.com) | Sí |
| 2 | 53 km | INNIVACION:16 | agregados y cobertura-oficial.csv (URL masella.com) | Sí |
| 3 | 935 m (1600–2535) | INNIVACION:16 | agregados (desnivel_cubierto 935, nota «1600–2535 m») | Sí |
| 4 | −25 % energía / +30 % nieve | INNIVACION:17 | agregados, B_operador, URL de Nevasport | Sí. Los nombres de sector (La Tosa, La Pleta, Bosc d'Alp) no están en el CSV |
| 5 | 6.250 m³/h | INNIVACION:18 · SNOWMAKING:65, 131 | agregados (caudal_simultaneo, A_operador_prensa, URL de Diari de la Neu) | Sí |
| 6 | 795 cañones simultáneos | INNIVACION:18, 23 | agregados (URL de RàdioSeu, nota «NO total instalado») | Sí |
| 7 | Arcalís 350 → 950 m³/h | INNIVACION:19 | agregados (950, nota «Antes 350») | Sí |
| 8 | Pal 1.640 m³/h (+15 %) | INNIVACION:20 | agregados | Sí |
| 9 | +22 % de capacidad instantánea | INNIVACION:21 | **Sin fila en el CSV.** Solo aparece en el *slug* de la URL de Diari de la Neu | Parcial (ver D6-06) |
| 10 | 66 % de cobertura | INNIVACION:21 · SEPI:79 | agregados («Grandvalira Resorts») frente a cobertura-oficial («Grandvalira, dominio») | Cifra igual, ámbito distinto (ver D6-06) |
| 11 | ~1.150 cañones Grandvalira | INNIVACION:24 · SNOWMAKING:149 | agregados, clase C, verificado=no | Sí, y está marcada |
| 12 | >450 cañones y 323.500 m³/año (La Molina) | INNIVACION:48 | agregados, PENDIENTE y sin URL | Sí, y está marcada |
| 13 | 573 cañones OSM en Andorra | INNIVACION:51 · SEPI:41, 51 | osm/grandvalira-canones.csv (573 filas) y resumen.json | Sí |
| 14 | TR9/TR10/TT10 18,3/21,8/22 kW | INNIVACION:95 | fichas-fabricantes.csv (URL, B, verificado=si) | Sí |
| 15 | −25 ÷ +2 °C y 8 ÷ 40 bar | INNIVACION:95 | fichas (TR10, TT10) | Sí |
| 16 | TL8 15–60 bar | INNIVACION:96 | fichas (verificado=parcial, URL de terceros declarada) | Sí |
| 17 | Titan 4.0: 8–50 bar, 12 l/s, 120 m³/h, 18,5 kW | INNIVACION:97 · SNOWMAKING:145 | fichas (parcial, URL y nota sobre robots.txt) | Sí |
| 18 | PEAK+ 310 boquillas, 8 bar | INNIVACION:98 | fichas (nota y valor) | Sí |
| 19 | Masella: 51 cañones · 105 pistas · 33/16/2 | SEPI:39 | resumen.json y CSV | Sí |
| 20 | Grandvalira: 514 pistas · 71/20/475/7 | SEPI:41 | resumen.json (473 sin nombre no contiguas + 2 contiguas = 475) | Sí, agregado |
| 21 | 0 cañones OSM y pistas 65/29/65/86/72/31/26 | SEPI:40–47 | resumen.json y `*-pistas.csv` | Sí |
| 22 | 141 puntos fuera de límites, «sobre todo de Ax 3 Domaines» | SEPI:51 | fuera-de-limites.csv: 141 filas, **todas** en lat 42,66–42,70 y lon 1,79–1,81 | Sí. En realidad son todos, no «sobre todo» |
| 23 | 317 de 514 tramos sin nombre | SEPI:53 | grandvalira-pistas.csv (317 con nombre vacío) | Sí |
| 24 | D_MAX 60 m y MARGEN 25 m, sin calibrar | SEPI:54 | resumen.json (`calibrados: false`) | Sí |
| 25 | Cota Masella 1.922 m (1.739–2.263) | SEPI:68 | masella-canones-relieve.csv: mediana 1.921,7 (1.739,2–2.262,7) | Sí |
| 26 | Radiación 21-dic Masella 0,73 (0–4,1); predominio norte | SEPI:68 | Recálculo: 0,73 (0,0–4,08); 37 de 51 con orientación entre 315° y 45°, 0 al sur | Sí |
| 27 | Grandvalira 2.286 m (1.740–2.548), 2,9 (0–9,5) | SEPI:69 | Recálculo: 2.285,6 (1.740,2–2.548,2); 2,90 (0–9,52) | Sí |
| 28 | 0 de 624 modelos de máquina | SNOWMAKING:119 | innivacion.json: 624 activos con `modelo_maquina=UNKNOWN`; `modelo_osm` vacío en 624 de 624 | Sí |
| 29 | 624 cañones en 10 celdas, 4 modelos | SNOWMAKING:123 | innivacion.json (10 celdas con el `round` de 0,04°; los 4 modelos «OK») | Sí |
| 30 | «Grandvalira tiene ventanas de 5 a 15 h en cotas altas» | SNOWMAKING:123 | innivacion.json (`ventanas`): duraciones de **4 a 22 h**. En cañones a 2.300 m o más, la ventana máxima por cañón va de 15 a 22 h | **No** (ver D6-03) |
| 31 | Masella ×11,5 (51 → 587) | SNOWMAKING:149 | simulacion.json (`factor_escala` 11,51) | Sí |
| 32 | Masella 0/0/305 m³ (muestra) · 3.514 m³ (flota) | SNOWMAKING:155 | simulacion.json (`agua_m3`) | Sí. Son m³ **de agua**, y la tabla no lo dice |
| 33 | Grandvalira 9.100 / 43.053 / 142.065 m³; 10 h al techo | SNOWMAKING:156 | simulacion.json (`agua_m3`, `horas_limitadas_hidraulica`=10) | Sí, también m³ de agua |
| 34 | Tabla del forense (Tosa obs. 16/14/16/16/10/0/0/16; mín. +2,7 y −1,9) | FORENSE:28–36 | noches-xema.csv (ZD) | Sí |
| 35 | Reconstrucción, D-1 y D-3 en La Molina a 2.300 m | FORENSE:28–36 | noches-modelos.csv: mediana de **3** modelos; los valores coinciden | Los valores sí; «4 modelos» no (ver D6-02) |
| 36 | Das 10 y 5 h; Malniu, Cadí y Puigcerdà 0 h | FORENSE:41–42 | noches-xema.csv | Sí |
| 37 | Error medio absoluto 3,8 / 4,8 / 3,9 | FORENSE:50 | Recálculo: 3,75 / 4,75 / 3,88 (8 noches) | Sí |
| 38 | Fechas de apertura (Les Angles 27-nov, … Porté 5-dic) | FORENSE:15 | evidencias.csv F03 (URL de skiinfo) | Sí |

**Balance:** de 38 cifras, 34 coinciden sin reservas; 2 coinciden con un problema de ámbito o etiqueta (#10 y #32-33); 1 está mal descrita (#35); 1 no coincide (#30); y 1 solo es trazable a un *slug* de URL (#9).

## 4. Hallazgos

### D6-01 · P1 · Caudales presentados como si fueran número de cañones
- **Evidencia:** `docs/SEPI-GEO-05.md:50`, «Cero cañones OSM no es cero cañones. Arcalís declara 950, Pal 1640 y La Molina más de 450.»
- **Qué pasa:** en `agregados-20261130.csv`, 950 y 1.640 son `caudal_simultaneo` en **m³/h**, no unidades. La frase los pone junto a «>450», que sí son cañones (y además PENDIENTE), así que el lector entiende «950 cañones».
- **Estado:** OBSERVADO.
- **Recomendación:** reescribir como «Arcalís declara 950 m³/h y Pal 1.640 m³/h de caudal simultáneo; La Molina, >450 cañones (PENDIENTE)».
- **Esfuerzo:** S.

### D6-02 · P1 · El forense dice «mediana de 4 modelos», pero ECMWF está UNKNOWN
- **Evidencia:**
  - `docs/GEO05-FORENSE-NOV2026.md:24` dice «Mediana de 4 modelos».
  - `forense-nov2026/noches-modelos.csv` trae una única fila `*,*,*,ecmwf_ifs025,*,UNKNOWN`. Los otros modelos (icon, meteofrance y gfs) tienen 729 filas cada uno.
  - El recálculo con 3 modelos reproduce exactamente la tabla y el error medio absoluto.
  - El script sí pide 4 modelos (`scripts/geo05_forense.py:38`).
- **Qué pasa:** la cifra es correcta, pero la descripción del método no lo es, y la ausencia de ECMWF, que es un UNKNOWN, no se declara en el documento.
- **Estado:** OBSERVADO.
- **Recomendación:** escribir «mediana de 3 modelos (ECMWF IFS sin datos en Previous Runs: UNKNOWN)» y añadirlo a §4 Límites.
- **Esfuerzo:** S.

### D6-03 · P1 · Cifra no reproducible: «ventanas de 5 a 15 h en cotas altas» en Grandvalira
- **Evidencia:** `docs/SNOWMAKING-INTELLIGENCE.md:123`, comparado con `lab/v07/datos/innivacion.json`, que tiene la misma emisión (2026-12-01T15:09).
  - Las 1.838 ventanas de Grandvalira duran entre 4 y 22 h.
  - En los 262 cañones a 2.300 m o más, la ventana más larga de cada cañón va de 15 a 22 h.
- **Qué pasa:** no hay ningún corte del fichero que dé «5–15 h».
- **Estado:**
  - OBSERVADO: la discrepancia.
  - UNKNOWN: cómo se obtuvo la cifra. Quizá con otra clase o con otra ejecución.
- **Recomendación:** recalcular la cifra a partir del JSON y citar el filtro usado (cota, clase y estadístico), o retirarla.
- **Esfuerzo:** S.

### D6-04 · P1 · La reproducibilidad depende de artefactos efímeros o externos que el repositorio no guarda
- **Evidencia:**
  - **Capa OSM.** `docs/SEPI-GEO-05.md:35` afirma que «la respuesta cruda de Overpass se conservó y el reproceso es reproducible con `--desde`». Pero `.github/workflows/osm-snow-cannons.yml:4` la guarda como «30-day artifact, not committed», y ningún fichero `overpass*.json` está versionado.
  - **Relieve.** `scripts/geo05_relieve.py:92` necesita un DEM GLO-30 local, que no está en el repositorio.
  - **Microclima, simulador y forense.** `geo05_microclima.py` y `geo05_forense.py` descargan de las API de Open-Meteo y de XEMA sin guardar la respuesta cruda.
  - **Ruta fuera del checkout.** `simulacion.json` registra `fuente_meteo: /home/claude/wt-e4/lab/v07/datos/innivacion.json`, una ruta de otro worktree.
- **Consecuencia:** hoy se pueden reproducir las **cifras derivadas** a partir de los CSV y JSON versionados; eso es lo que se ha hecho en §3. Lo que no se puede reproducir es la **captura**: hacia el 30-dic-2026 el reproceso de la capa OSM deja de ser posible tal como lo describe SEPI-GEO-05.
- **Estado:** OBSERVADO. Que el artefacto del run 46498302675 exista todavía es UNKNOWN: no se consultó GitHub.
- **Recomendación:**
  - versionar `overpass.json` (pesa poco) o archivarlo con su SHA-256 en el manifiesto;
  - guardar las respuestas crudas de Open-Meteo y XEMA del forense;
  - registrar rutas relativas en `fuente_meteo`;
  - corregir la frase de SEPI.
- **Esfuerzo:** M.

### D6-05 · P2 · UNKNOWN convertido en un valor neutro o en cero sin declararlo, en el simulador y el microclima
- **Evidencia:**
  - `scripts/geo05_simulador.py:131`: `pr = m.get("pr") or 0.0`. Una precipitación UNKNOWN se trata como 0 mm y no hay fusión por lluvia.
  - `geo05_simulador.py:142`: `(v or 0.0)`. Un viento UNKNOWN se trata como 0 y no hay sublimación.
  - `geo05_simulador.py:141`: déficit imputado a 0,5 cuando Tw es UNKNOWN.
  - `geo05_simulador.py:100`: con viento UNKNOWN, el cañón **no** se detiene y sigue produciendo.
  - `geo05_microclima.py:99`: con viento o TPI UNKNOWN, el enfriamiento microclimático es 0 y la banda no se ensancha.
  - `geo05_relieve.py:54`: las celdas sin DEM no hacen sombra en el horizonte.
  - El factor de viento con `sx_UNKNOWN` (=1,0) **sí** queda marcado (`marcas_horas`). Las sumas de `limitar_hidraulica` y `agua` ignoran los None, pero los cuentan en `canon_horas_tw_UNKNOWN`. Ambos casos son correctos.
- **Impacto:** las cifras actuales no cambian. `canon_horas_tw_UNKNOWN`=0 en todas las estaciones simuladas. Si faltan horas de viento o precipitación (por ejemplo, las 2 últimas de AROME), el resultado sale sesgado hacia más producción y más conservación, sin ninguna marca.
- **Estado:**
  - OBSERVADO: el código.
  - UNKNOWN: cuántas horas de viento o precipitación faltan en la ejecución del 1-dic. No se midió por cañón.
- **Recomendación:**
  - contar y publicar `horas_viento_UNKNOWN` y `horas_pr_UNKNOWN`;
  - o propagar el None (conservación UNKNOWN);
  - añadir un test que demuestre que una precipitación o un viento None no se convierten en 0.
- **Esfuerzo:** S–M.

### D6-06 · P2 · Ámbito y unidades ambiguos en cifras que sí tienen fuente
- **(a) Ámbito del 66 %.** La misma fuente da 66 % como «Grandvalira Resorts · % dominio» en `agregados-20261130.csv` y como «Grandvalira · dominio» en `cobertura-oficial.csv:2` y en SEPI:79. El grupo y la estación no son el mismo ámbito. Cuál es el correcto queda UNKNOWN sin abrir el dossier.
- **(b) El +22 %** (INNIVACION:21) no tiene fila propia en el CSV: solo aparece en el *slug* de la URL de Diari de la Neu.
- **(c) Unidades de la tabla del simulador.** SNOWMAKING:153–156 pone «m³» sin decir que es **agua** consumida (`agua_m3`). Se lee fácilmente como volumen de nieve; el volumen de nieve es 2–2,5 veces mayor (p. ej., 80.725 frente a 43.053).
- **(d) Etiqueta de «mediana».** La «mediana» es `v[len(v)//2]` (`geo05_microclima.py:223, 228`; `geo05_simulador.py:229`). Con 4 modelos toma el valor medio **superior**, no la media de los dos centrales. Sesga la Tw central hacia el lado más cálido, pero no se declara.
- **Estado:** OBSERVADO.
- **Recomendación:**
  - fijar el ámbito del 66 % contra el dossier;
  - añadir una fila para el +22 %;
  - titular la tabla como «m³ de agua»;
  - llamar a la Tw central «mediana superior» o calcular la mediana real.
- **Esfuerzo:** S.

### D6-07 · P2 · Supuesto respaldado por una cita que no corresponde
- **Evidencia:** en `simulacion.json` y en `MOTIVOS` de `geo05_simulador.py`, `tw_arranque` aparece como «SUPUESTO alineado con el rango de inicio de −2 a −4 °C de la literatura citada en INNIVACION §2».
- **Qué pasa:** en INNIVACION §2 (línea 34), ese −2 a −4 °C es el **inicio de congelación de suspensiones concentradas de feldespato** (Canet et al., 2026), no la Tw de arranque de un cañón. El valor de −2,5 °C del fabricante sigue PENDIENTE (INNIVACION:49).
- **Estado:** OBSERVADO.
- **Recomendación:** dejar el motivo como «SUPUESTO sin fuente; −2,5 °C del fabricante PENDIENTE (INNIVACION §3)».
- **Esfuerzo:** S.

### D6-08 · P2 · Incoherencias de nomenclatura y de métrica entre documentos
- **Clases de Tw:**
  - En SNOWMAKING §4 (línea 32), Tw ≤ −2 es «producción marginal posible».
  - En §8 (línea 115), de −4 a −2 es «limitada» y de −2 a −1 es «marginal».
  - Hay dos escalas en el mismo documento sin nota de cuál reemplaza a cuál.
- **Métrica del forense frente a SEPI-GEO-05:**
  - El forense cuenta horas totales con Tw ≤ −2.
  - SEPI-GEO-05 §2 pre-registra «≥ 4 h **seguidas**».
  - El forense no dice que su métrica es distinta. No se presenta como evaluación SEPI, pero conviene explicitarlo para que nadie compare las dos cifras.
- **Estado:** OBSERVADO.
- **Recomendación:** añadir una nota de equivalencia o de reemplazo en las dos partes.
- **Esfuerzo:** S.

### D6-09 · P2 · Fallo latente: el fabricante puede acabar como «modelo»
- **Evidencia:** `scripts/osm_estaciones.py:160` hace `"modelo_osm": t.get("model") or t.get("manufacturer") or ""`. Si en OSM un cañón solo tiene `manufacturer=TechnoAlpin`, se guardaría como modelo y `modelo_maquina` dejaría de ser UNKNOWN.
- **Impacto hoy:** ninguno. `modelo_osm` está vacío en 624 de 624 cañones y en los 141 de fuera de límites.
- **Estado:** OBSERVADO.
- **Recomendación:** separar `fabricante_osm` y `modelo_osm`, y añadir un test.
- **Esfuerzo:** S.

### Comprobaciones con resultado negativo (no son hallazgos)
- **(b) Ni coordenadas ni modelos inventados.**
  - Los 51 + 573 cañones tienen `osm_id` del tipo `node/…`.
  - Sus coordenadas en el CSV coinciden exactamente (tolerancia 1e-7) con las del GeoJSON.
  - `tipo=unknown` y `modelo_osm` vacío en el 100 %.
  - En `innivacion.json`, `modelo_maquina=UNKNOWN` en 624 de 624.
  - La potencia de 22 kW que se aplica a todos los cañones está declarada como clase B y con modelo UNKNOWN.
  - No se contrastó con OSM en vivo.
- **(c) Las estaciones sin cañones quedan UNKNOWN, no a cero.** Ocurre en el simulador (`"estado": "UNKNOWN"`), en `flota_declarada` de Grandvalira (UNKNOWN, porque ~1.150 es clase C) y en los caudales no publicados de las fichas (UNKNOWN, con test).
- **Fichas de fabricantes.** Las 24 filas tienen URL, `clase_evidencia`, `verificado` (si/parcial/no) y la fecha de consulta.

## 5. Lo no comprobado
- **Webs, PDF y prensa.** No se abrió ninguna URL, como indicaba el encargo. Que las fuentes digan lo que recogen los CSV es SUPUESTO; la trazabilidad llega solo hasta la fila con URL.
- **OSM, Open-Meteo, XEMA y DEM.** No se volvió a ejecutar ningún script con red ni con el DEM. Las cifras derivadas se recalcularon desde los ficheros versionados, no desde las fuentes primarias.
- **Workflow.** No se comprobó que exista el run 46498302675 ni su artefacto.
- **Documentos del Proyecto.** F01 y F02 están fuera del repositorio (`claude/seguimiento-pirineo-nov-2026.md` y `claude/modelo-cubeta-fria-das.md`). Su contenido citado en el forense es UNKNOWN para este revisor.
- **Otras comprobaciones del CI.** No se ejecutaron `ruff`, `compileall`, `nowcast.py selftest` ni los tests `.cjs`; quedaban fuera del encargo.
- **Física de los modelos.** No se validaron la conservación, el factor de viento ni los umbrales. Están declarados como supuestos sin calibrar y no hay verdad observada (E5 PENDIENTE).
- **Equipo del paquete.** No intervino `strategic-red-team`, que figura en el paquete.

## 6. Veredicto

**ACEPTA CON RESERVAS.**

Lo que se sostiene:
- La disciplina de procedencia es real: 34 de 38 cifras se trazan a una fila con URL o a una salida de script.
- No hay coordenadas ni modelos de máquina inventados.
- Las estaciones sin datos quedan UNKNOWN y no a cero.
- El manifiesto y las 29 pruebas pasan.

Reservas que conviene cerrar antes de citar estas cifras fuera del laboratorio:
- **Las tres P1 de documentación** (D6-01 a D6-03). Se arreglan rápido (esfuerzo S).
- **D6-04 antes del 30-dic-2026**, cuando caduca el artefacto de Overpass; si no, la afirmación de reproducibilidad de SEPI-GEO-05 deja de ser cierta.
- **D6-05 a D6-09**: mejoras sin impacto en las cifras actuales.

Ninguna reserva concede autoridad. La decisión de fusionar o corregir es del titular.
