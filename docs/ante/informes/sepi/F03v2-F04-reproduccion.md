# SEPI F03 v2 y F04: reproducción independiente y veredicto (testing-reality-checker)

Fecha: 02-12-2026. Revisor: agente independiente Ante/NEXUS, solo lectura sobre el repositorio, los datos y la carpeta del verificador previo. Este informe acredita **el cálculo**, no que S2M represente la realidad observada.

## 1. Perfil y arranque
- Perfil: `/tmp/ante/testing/testing-reality-checker.md`, SHA-256 `6d32fcdb114233e13902ec6372d50293b120e85d490b5e81d372c29808f988a1` (coincide con el prefijo `6d32fcdb114233e1` exigido). OBSERVADO.
- Método adoptado: escepticismo por defecto, ninguna afirmación aceptada sin comprobarla contra ficheros o una ejecución propia; los pasos de capturas Playwright del perfil no aplican (no hay interfaz) y se sustituyen por comparación byte a byte y reimplementaciones independientes.

## 2. Bases de partida
| Elemento | Referencia | Estado |
|---|---|---|
| Protocolo SEPI-P congelado | `git show 1ae92c1:docs/SEPI-P-PROTOCOLO.md`, SHA-256 `e67718d3…` | Leído íntegro |
| Protocolo F03 (congelado aparte) | `docs/SEPI-PROTOCOLO.md` (commit `1a99afe`, 28-11 09:57; concreciones añadidas en `cbf7f21`) | Leído §4, §5, §10 |
| Código | `wt-sepi/scripts/sepi/phase03_v2.py`, `phase04_climatology.py`, `phase04_transitions.py`, `f04_core.py` (idénticos a los del commit `a0044f4`) | OBSERVADO |
| Entrada S2M | `sepi-data/s2m_ref_v2_69_74.csv.gz`, SHA-256 `c3103469e3b7abe0…`, igual al del manifiesto F04 | OBSERVADO |
| Otras entradas | `sepi-data/out_f03_ranking.csv` (SHA `b3b6b7ab…`), `sepi-data/mfquot/` (8 ficheros QUOT 66/09) | OBSERVADO |
| Verificador previo | `/home/claude/verif-f03v2/` (sin `INFORME.md`; rutas a `/home/claude/wt-sepi-f03v2/`, que ya no existe) | Re-ejecutado con rutas corregidas en copia |

Entorno: Python 3.13.18, pandas 3.0.5, numpy 2.5.3.

## 3. Comandos ejecutados y resultado real
```bash
mkdir /tmp/sepi-repro && ln -s /home/claude/sepi-data/{s2m_ref_v2_69_74.csv.gz,out_f03_ranking.csv,mfquot} /tmp/sepi-repro/
cd /home/claude/wt-sepi
SEPI_DATA=/tmp/sepi-repro python3 scripts/sepi/phase03_v2.py          # 61 s, sin error
SEPI_DATA=/tmp/sepi-repro python3 scripts/sepi/phase04_climatology.py # «4176 filas de métricas», 3 s
python3 scripts/sepi/phase04_transitions.py --sintetico               # imprime 2 matrices sintéticas 3×3
SEPI_DATA=/tmp/sepi-repro python3 scripts/sepi/phase04_transitions.py # sale con código 1: redirige a phase05 (no calcula nada sobre S2M)
cmp /tmp/sepi-repro/{f03v2,f04}/* /home/claude/sepi-data/{f03v2,f04}/*
cmp /home/claude/sepi-data/{f03v2,f04}/* /home/claude/wt-sepi/docs/datos/{sepi-f03-v2,sepi-f04}/*
# verificador previo (copias en /tmp/sepi-repro/verif con rutas corregidas): verif.py, idx.py, idx2.py, v1.py, boot.py
# reimplementaciones propias: /tmp/sepi-repro/chk/f04indep.py, cls_indep.py, f03text.py, cls.py
```

## 4. Tabla de reproducción
### 4.1 Reejecución del código sobre las entradas originales
| Salida | ¿Idéntica a `sepi-data`? | ¿`sepi-data` idéntica a `docs/datos`? | Diferencia máxima |
|---|---|---|---|
| f03v2/season_metrics_v2.csv | Sí, byte a byte | Sí | 0 |
| f03v2/rankings_v2.csv | Sí | Sí | 0 |
| f03v2/sensitivity_analysis.csv | Sí | Sí | 0 |
| f03v2/ranking_uncertainty.csv (bootstrap, semilla 20261128) | Sí | Sí | 0 |
| f03v2/ranking_delta.csv | Sí | Sí | 0 |
| f03v2/exceptional_winters_delta.csv | Sí | Sí | 0 |
| f03v2/validation_classes_v2.csv | Sí | Sí | 0 |
| f03v2/coverage_v2.csv | Sí | Sí | 0 |
| f03v2/resumen_v2.txt | Sí | Sí | 0 |
| f04/bimonthly_metrics.csv | Sí | Sí | 0 |
| f04/bimonthly_coverage.csv | Sí | Sí | 0 |
| f04/bimonthly_climatology.csv | Sí | Sí | 0 |
| f04/bimonthly_percentiles.csv | Sí | Sí | 0 |
| f04/degenerate_variables.csv | Sí | Sí | 0 |
| f04/manifest.json | **No** (esperado) | Sí | Difieren solo `generado_utc`, `commit_repo` y `protocolo.sha256/congelado` (ver RC-03) |

### 4.2 Reimplementaciones independientes (sin importar el código del proyecto)
| Comprobación | Implementación | Resultado (OBSERVADO) |
|---|---|---|
| F03 v2 métricas estacionales (2.088 filas) | `verif.py` + `idx.py` del verificador previo | HSmed, HSmax, d30, d100: diferencia 0; n_dias sin discrepancia |
| F03 v2 índice, P90, puesto, excepcional | `idx2.py` | 2.088 filas: dif. máx. de I = 0; 0 discrepancias de puesto, de excepcional y de P90 |
| F03 v2 sensibilidades | `idx2.py` | 0 discrepancias de «excepcional»; entran/salen 3/5, 35/31, 45/46 |
| Réplica v1 | `v1.py` | 0 discrepancias en excepcional y métricas; 28 en puesto (los empates documentados) |
| Bootstrap `prob_excepcional` | `boot.py` (otra semilla, 12345) | dif. máx. 0,030, media 0,0016, 0 filas > 0,05: compatible con ruido Monte Carlo |
| Clases de validación A/B/C | `cls_indep.py` (propio) | 348 filas: 0 discrepancias en anclas concordantes, discordantes y clase |
| F04 objetivos por periodo (4.176 filas) | `f04indep.py` (propio, pandas, desde SEPI-P §2–§3) | swe0, ΔSWE, G_SWE, L_SWE, G_HS, d30, d100, SWE y HS al cierre: dif. máx. 0 y 0 discrepancias de ausencia; fecha de formación: 0 discrepancias |
| F04 percentiles ΔSWE (estrato primario) | `f04indep.py` | dif. máx. 3,6·10⁻¹⁵ |
| F04 identidad ΔSWE = G − L | tabla | error máx. 0 |

Las salidas del verificador previo reejecutadas (`metricas_verif.csv`, `ranking_verif.csv`) son byte a byte iguales a las que dejó en `/home/claude/verif-f03v2/`.

## 5. Contraste texto ↔ tablas
### 5.1 `docs/SEPI-FASE03-V2.md`
| Línea | Afirmación | Tabla | Estado |
|---|---|---|---|
| 8 | 58 inviernos, 8.772 días por serie | 8.772 en las 36 series | Correcto |
| 9 | Todas las series S2M cumplen cobertura | `valida` todo True | Correcto |
| 15 | 36 estratos | 36 | Correcto |
| 21 | d100 P90 = 0 «a 1.800 m en Andorra, Capcir y Cerdagne» | P90 = 0 en Andorra 1.800 (llano, N20, NO20), **Andorra 2.100 llano**, Capcir 1.800 llano, Cerdagne 1.800 llano | **Incompleto** (RC-05) |
| 31 | 5–6 excepcionales por estrato, media 5,9 | 5–6, media 5,89 | Correcto |
| 32 | Cerdagne 2025–26: puesto 1 en 6 estratos, 100 % bootstrap, 4 variantes, clase B con dos nivosas de cresta | Puesto 1 ×6, prob 1,000 ×6, 4/4; anclas válidas 2025: Canigou y Puigmal nivose, ambas concordantes | Correcto |
| 33 | Capcir 2025–26: 5 de 6, prob 0,76–1,00; N20 1.800 puesto 7, 0,44 | 0,7575–0,9995; N20 puesto 7, 0,435 | Correcto (redondeo) |
| 34–35 | Orlu solo llano 1.800; Andorra y Haute-Ariège ninguno; H-A puestos 25–39 | Coincide | Correcto |
| 38–44 | Excepcionales llano 1.800, dominios 70–74 | Coincide; Andorra 1970–71/1973–74 empatan en puesto 3 | Correcto |
| 48–59 | Candidatos históricos y 2003–04 sin excepcionalidad | Coincide; 2003–04 no es excepcional en ninguno de los 36 estratos | Correcto |
| 61–63 | Sensibilidades 0,4 % (3/5), 3,2 % (35/31), 4,4 % (45/46) | 0,38 %, 3,16 %, 4,36 % | Correcto |
| 67–71 | Clases por tramo B/C 18/62, 49/41, 54/66; ninguna A | Coincide | Correcto |

### 5.2 `docs/SEPI-FASE03-COMPARATIVA.md`
| Afirmación | Tabla | Estado |
|---|---|---|
| 1.392 filas comparables; 1.191 / 173 / 28 por causa; \|Δ\| medio 1,9, máx. 7 | 1.191 / 173 / 28; 1,87; 7 | Correcto |
| Mayores desplazamientos (Capcir 47→54, Cerdagne 4→9, Andorra 6→11) | Coincide | Correcto |
| 44 excepcionales v1, ninguna salida, 98 entradas (94 + 4) | 44, 0, 98 (94 + 4) | Correcto |
| v1 entre 0 y 3 excepcionales por estrato compartido | 0–3 | Correcto |
| Línea 25: «reproduce la v1 al 100 % … salvo en 28 filas» | 98,0 % exacto; 100 % salvo empates | Redacción contradictoria en sí misma (RC-06) |
| Línea 59: «Ninguna sensibilidad mueve los puestos más altos de cada estrato» | De 42 filas con puesto 1 en la principal, **22 cambian de puesto** en alguna sensibilidad (sin tendencia: 16, hasta el puesto 7; ref. 1991–2020: 6; sin degeneradas: 3). Tres dejan de ser excepcionales sin tendencia (Orlu 2.100 N20 1971–72; Capcir 2.100 N20 y NO20 1971–72). Cerdagne 2.100 N20 2025–26 pasa al puesto 2 sin tendencia | **Falso** (RC-01) |
| Clase A en v1: 230 filas (92 a 1.800/2.100) | 230 / 92 | Correcto |
| Sección «Verificación independiente (parcial)» | Reproducida en este informe | Correcto; queda cerrada por este informe |

### 5.3 `docs/SEPI-FASE04-CLIMATOLOGIA.md`
| Línea | Afirmación | Tabla | Estado |
|---|---|---|---|
| 5 | Transiciones «no se han ejecutado sobre S2M»; el script «se niega mientras el protocolo no esté congelado» | El protocolo está congelado y el script ahora redirige a `phase05_persistence.py` | **Desfasado** (RC-04) |
| 9 | 24 estratos completos, 0 UNKNOWN; ΔSWE = G − L error 0 | Todos los indicadores de cobertura True; 0 NaN; error 0 | Correcto |
| 16–21 | Tabla P10·P50·P90 de ΔSWE | 18 celdas coinciden; los ,5 se redondean alejándose de cero (156,5→157, −14,5→−15) | Correcto |
| 27–32 | Sin formación: 16/22/28/59/64/71 % | 15,5/22,4/27,6/58,6/63,8/70,7 % | Correcto |
| 35 | Orientales ganan menos de la mitad en P1 y P2 | Cociente de medianas máx. oriental / mín. occidental: 0,43 (P1), 0,46 (P2) | Correcto |
| 36 | Mediana P3 negativa salvo Couserans | Coincide | Correcto |
| 37 | P10 de −214 a −279; P90 de 50 a 277; P3 más variable | Coincide; desviación típica y rango P90−P10 de P3 mayores en los 6 dominios | Correcto |
| 42 | d100 degenerado solo en Andorra (2.100 llano, P2 y P3) | Coincide | Correcto |
| 43 | La concreción de degeneración «hay que anotarla en el registro» | Ya consta en §13 del texto congelado `1ae92c1` | Desfasado (RC-04) |
| 48 | Verificación pendiente | Este informe | Desfasado (RC-04) |

## 6. Revisión de las clases de evidencia A/B/C (F03 v2)
- **Cálculo:** reproducido de forma independiente sin discrepancias (§4.2). OBSERVADO.
- **Clase A = 0:** coherente con el protocolo F03 §5 y la decisión registrada de independencia UNKNOWN. OBSERVADO.
- **Clase B con discrepancia mayoritaria:** 28 filas B tienen alguna ancla discordante, y en 24 el número de discordantes es igual o mayor que el de concordantes. El código asigna B con una sola concordante, sin mirar las discordantes, y la marca `discrepancia` solo existe para C. El protocolo («una ancla directa concordante») no resuelve el caso. OBSERVADO (RC-02).
- **Sin ancla → C en vez de UNKNOWN:** el texto congelado del §5 tiene una clase UNKNOWN «sin comparabilidad». La concreción «sin ancla válida → C» se añadió en el mismo commit que los resultados (`cbf7f21`), no antes. Andorra (71) queda con 58/58 inviernos C sin ninguna ancla. Está declarada como concreción, pero no es previa a los resultados. OBSERVADO (RC-02).
- **Poder discriminante de B:** la concordancia es por tercil del HS medio. Con independencia, el azar daría ≈1/3 por ancla. La tasa observada es 0,656 en 250 pares, así que hay señal, pero una sola ancla concordante es evidencia débil. La asignación de anclas a macizos y la independencia siguen en UNKNOWN, como dice el documento. OBSERVADO/UNKNOWN.

## 7. Hallazgos
| ID | Sev. | Hallazgo | Evidencia | Estado | Recomendación | Esfuerzo |
|---|---|---|---|---|---|---|
| RC-01 | P1 | La comparativa afirma que ninguna sensibilidad mueve los primeros puestos; es falso en 22 de 42 filas con puesto 1, y en 3 se pierde la excepcionalidad | `SEPI-FASE03-COMPARATIVA.md:59`; `sensitivity_analysis.csv` (variante `S_sin_tendencia`) | OBSERVADO | Sustituir por la cifra real (22/42; sin tendencia hasta el puesto 7; Cerdagne 2.100 N20 2025–26 pasa al 2.º sin tendencia, aunque sigue excepcional) | S |
| RC-02 | P2 | Reglas de clase B/C: B ignora las anclas discordantes (24 filas con discordantes ≥ concordantes) y «sin ancla → C» sustituye la clase UNKNOWN del protocolo; esa concreción se registró junto con los resultados | `phase03_v2.py` (bloque «clases de validación v2»); `SEPI-PROTOCOLO.md:139-145, 222`; `validation_classes_v2.csv` | OBSERVADO | Añadir la marca `discrepancia_parcial` a B; declarar que la concreción es posterior a la congelación, o publicar UNKNOWN para «sin ancla» como variante | S |
| RC-03 | P2 | Trazabilidad F04: el manifiesto registra el SHA del protocolo `67a26218…`, que es el **borrador v0.3 (solo SEAS5, commit `616387a`)**, presente en el árbol de `a0044f4`, y no la v0.4 que el código implementa; `congelado: false` | `sepi-data/f04/manifest.json`; `git show a0044f4:docs/SEPI-P-PROTOCOLO.md \| sha256sum` | OBSERVADO | Regenerar el manifiesto (el contenido de los CSV no cambia; reproducido byte a byte) o anotar la discrepancia en el README de `docs/datos/sepi-f04/` | S |
| RC-04 | P2 | Texto F04 desfasado: «transiciones bloqueadas hasta la congelación», «hay que anotar en el registro» y «verificación pendiente» ya no son ciertos | `SEPI-FASE04-CLIMATOLOGIA.md:5,43,48`; `phase04_transitions.py` | OBSERVADO | Actualizar el estado y enlazar este informe | S |
| RC-05 | P2 | Lista incompleta de estratos con d100 degenerado (omite Andorra 2.100 llano) | `SEPI-FASE03-V2.md:21`; `season_metrics_v2.csv` | OBSERVADO | Completar la lista, como ya hace la comparativa (línea 36) | S |
| RC-06 | P2 | «Reproduce la v1 al 100 % … salvo en 28 filas» es contradictorio (98,0 % exacto) | `SEPI-FASE03-COMPARATIVA.md:25`; `resumen_v2.txt:2` | OBSERVADO | «98,0 % exacto; 100 % salvo 28 empates exactos» | S |
| RC-07 | P2 | Requisitos del protocolo F03 §4 no producidos ni declarados como pendientes: sensibilidad de cobertura al 80 % y al 95 % (afecta solo a las anclas; S2M está completo) y excepcionalidad de cada métrica por separado | `SEPI-PROTOCOLO.md:82,92`; columnas de `rankings_v2.csv`; ninguna mención en los documentos F03 | OBSERVADO | Añadirlos o declararlos como desviación en el registro §10 | M |
| RC-08 | P2 | El texto del commit congelado `1ae92c1` dice en su línea de estado «todavía no congelado»; `protocol_frozen()` devolvería False sobre ese texto. La congelación se anotó después (`1e96ce3`) | `git show 1ae92c1:docs/SEPI-P-PROTOCOLO.md` línea 3; `f04_core.py` (`FROZEN_MARK`) | OBSERVADO | Ninguna acción sobre F04; tenerlo en cuenta en verificadores que lean el texto congelado | S |
| RC-09 | Info | El verificador previo apuntaba a `/home/claude/wt-sepi-f03v2/`, que ya no existe; sus resultados se reprodujeron con rutas corregidas | `/home/claude/verif-f03v2/*.py` | OBSERVADO | Ninguna | — |

No hay P0: ningún número publicado en las tablas es incorrecto ni irreproducible.

## 8. Lo no comprobado
- Que S2M represente la realidad (fuera del alcance; la reproducción no valida el modelo).
- La ruptura de 2002 y su contraste con CERRA-Land.
- La descarga original (`fetch_hist.py`): se partió de los ficheros ya descargados; solo se confirmó el SHA-256 de la entrada S2M frente al manifiesto. `out_f03_ranking.csv` (v1) no se regeneró con `phase03.py`.
- La asignación de las anclas a los macizos y su independencia (UNKNOWN).
- La comparación de la fecha de formación con la definición física del manto (es un criterio SEPI).
- La reproducibilidad entre versiones de librerías: solo se probó con pandas 3.0.5 y numpy 2.5.3.
- F05 y todo cálculo de habilidad: fuera del encargo.

## 9. Veredicto
**ACEPTA CON RESERVAS.**
- **Cálculo:** F03 v2 y F04 se reproducen byte a byte desde las entradas originales, y una reimplementación independiente sin el código del proyecto da diferencia 0 en métricas, índices, puestos, clases y objetivos bimestrales. Las copias versionadas son idénticas a las salidas.
- **Reservas:** una afirmación falsa en la comparativa (RC-01, P1) y desviaciones menores de trazabilidad, redacción y cumplimiento del protocolo (RC-02 a RC-08, P2). Ninguna cambia las tablas, pero RC-01 y RC-02 afectan a la lectura de robustez y a las clases de evidencia.
- **Alcance:** este veredicto certifica la reproducibilidad del cálculo, **no** la validez física de S2M ni la existencia de habilidad predictiva.
