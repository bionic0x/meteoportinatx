# VI-D5 · Forense y procedencia (23-nov → 1-dic-2026) · Revisión independiente

Revisor independiente Ante/NEXUS. Checkout de solo lectura `/home/claude/wt-ante` (main `6c473aa`, árbol limpio: `git status --porcelain` vacío tras la revisión). No he editado nada dentro del repo. Experimental: nada de esto es un aviso oficial.

## 1. Perfiles adoptados y hashes

| Perfil | SHA-256 (completo) | Esperado (16) | Estado |
|---|---|---|---|
| `testing/testing-evidence-collector.md` | `ff1868ae89f3be62f6f0da1fc8693582f18578c77751b8a65a53169ef15ececd` | `ff1868ae89f3be62` | coincide |
| `specialized/strategic-red-team.md` | `b01a3b0c0a95824500d1909f7b9f4055d6560b6f75f280490ad69538c4ce7983` | `b01a3b0c0a958245` | coincide |
| `academic/academic-statistician.md` | `4b023595c59becec2026cab38807f835e48e280885f9cd381bab7845cbf4280c` | `4b023595c59becec` | coincide |

Método que adopto: evidencia reproducible por afirmación y alcance no probado marcado como tal (evidence-collector); atacar primero los supuestos indispensables, buscar explicaciones alternativas y decir qué retiraría la objeción (red team); cadena pregunta → medida → muestra → comparación → análisis → inferencia (estadístico).

Las evidencias del paquete coinciden con los SHA-256 declarados en `docs/ante/paquetes/VI-D5.md`: `geo05_forense.py` 1dbbb6e8…, `test_geo05_forense.py` 2e4d9dd4…, `noches-modelos.csv` 2f5663f3…, `noches-xema.csv` e44b8a7e…, `evidencias.csv` c9048660…, `GEO05-FORENSE-NOV2026.md` c77ac762…

## 2. Comandos y resultados reales

### 2.1 Pruebas unitarias
```
cd /home/claude/wt-ante && python -m unittest tests.test_geo05_forense -v
test_hours_below_and_unknown_kept_apart ... ok
test_night_assignment ... ok
test_tw_from_rh ... ok
Ran 3 tests in 0.005s — OK
```
Solo cubren `noche_de`, `horas_bajo_umbral` y `tw_desde_hr`. No cubren `xema()` (agregación horaria), `previous_runs()` ni `main()`, que lleva `# pragma: no cover`.

### 2.2 Inventario de `noches-modelos.csv` (OBSERVADO)
- 729 filas OK para cada uno de `gfs_seamless`, `icon_seamless` y `meteofrance_seamless` (3 fuentes × 9 estaciones × 3 cotas × 9 noches).
- `ecmwf_ifs025` solo tiene una fila: `*,*,*,ecmwf_ifs025,*,UNKNOWN`.
- **El CSV versionado no contiene ni un dato de ECMWF.**

### 2.3 Recálculo de la tabla del informe (La Molina 2.300 m, Tw ≤ −2 °C, 17–09 UTC)
Script propio en /tmp. Lee los CSV, toma la mediana por noche y fuente de los modelos con `estado=OK` y la compara con ZD.

| Noche | ZD obs | Reconstr. (gfs/icon/mf → med.) | D-1 | D-3 |
|---|---|---|---|---|
| 23 | 16 | 16/15/16 → 16 | 16 | 16 |
| 24 | 14 | 16/15/11 → 15 | 14/9/8 → 9 | 16/12/14 → 14 |
| 25 | 16 | 16 | 16 | 16 |
| 26 | 16 | 16 | 16 | 16 |
| 27 | 10 | 16 | 16 | 16 |
| 28 | 0 | 16/12/8 → 12 | 16/11/15 → 15 | 16/13/15 → 15 |
| 29 | 0 | 9/11/11 → 11 | 10/12/13 → 12 | 9/6/15 → 9 |
| 30 | 16 | 16/14/16 → 16 | 16/12/16 → 16 | 16/15/15 → 15 |
| 1-dic | — | 16 | 16 | 16 |

- **Error medio absoluto (EMA), 8 noches:** reconstrucción 30/8 = 3,75; D-1 38/8 = 4,75; D-3 31/8 = 3,875.
- Redondeadas dan **3,8 / 4,8 / 3,9**.
- La tabla y el EMA del informe se reproducen exactamente, **pero son medianas de 3 modelos, no de 4** (OBSERVADO).

### 2.4 Re-descarga XEMA (red disponible)
- **Hora de la XEMA.** Metadatos de `nzvn-apee` (`/api/views/nzvn-apee.json`), campo `data_lectura`: «L'hora es facilita en Temps Universal (T.U.)», con los registros «etiquetats per davant».
- **Coherencia UTC.** El script pide los modelos con `timezone=GMT`. Las dos fuentes están en UTC, sin desfase horario (OBSERVADO). La noche de 17 a 09 UTC equivale a 18–10 h locales (CET).
- **Regeneración con las funciones del propio script (`gf.xema`).** He regenerado ZD (Tosa) y DP (Das), noches 23–30: **16/16 filas idénticas** a `noches-xema.csv` (horas ≤ −2, horas ≤ −4, horas con dato y Tmin).
- **Estado de validación.** `codi_estat` llega en blanco o como `T` («validació iniciada»). Son datos **no validados** definitivamente (OBSERVADO).

**Semihoras de la Tosa en las noches del 28 y 29** (descarga propia, 160 registros):

| Noche | Tw mín. | Tw máx. | Semihoras con Tw ≤ −2 | HR |
|---|---|---|---|---|
| 28 | −0,43 | +1,6 | 0 de 32 | 46–67 % |
| 29 | −2,03 | +0,32 | 2 de 32 | 71–100 % |

- **Noche 29.** Las 2 semihoras con Tw ≤ −2 son 00:00 UTC (T −2,0, HR 100 → Tw −2,0) y 06:00 UTC (T −1,6, HR 93 → Tw −2,03). La agregación horaria conserva la lectura de :30 (−1,8 y −1,65), así que el resultado queda en 0 h.
- **Sensibilidad a la HR en la noche 29.** Con HR −5 puntos salen 10 semihoras ≤ −2; con +5, 1 semihora. En la noche 28, con ±5 puntos salen 0 en los dos casos.

### 2.5 Reproducción completa del paquete
Comando: `python scripts/geo05_forense.py --out-dir /tmp/fo`, fuera del repo. Salida: «732 filas de modelos; 45 filas XEMA».

**XEMA:**
- `diff` con el CSV versionado: noches 23–30 idénticas en las 5 estaciones.
- Aparecen 5 filas nuevas del 1-dic con `estado=OK` y `h_con_dato=6`. Por ejemplo, `ZD,…,2026-12-01,OK,6,6,6,1.4`.

**Modelos:**
- **Esta vez ECMWF sí descargó y gfs, icon y meteofrance quedaron UNKNOWN.**
- Es el resultado inverso al del CSV versionado: la ejecución **no es determinista** y falla parcialmente según la red o el límite de peticiones.

**Datos IFS obtenidos** (descargados el 2-dic; supongo que Previous Runs no cambia para fechas pasadas: SUPUESTO):
- **La Molina 2.300 m:** IFS da 16 h en las noches 28 y 29 en las tres fuentes.
- **EMA solo de IFS:** reconstrucción 5,0; D-1 5,0; D-3 5,5.
- **EMA de la mediana de 4 modelos** (3 del CSV versionado + IFS de mi descarga): reconstrucción 4,06; D-1 4,69; D-3 4,38. **El orden D-3 < D-1 se mantiene, pero la cercanía entre D-3 y la reconstrucción (3,9 frente a 3,8) desaparece.**
- **Masella 1.700 m con IFS:** reconstrucción 11 h (noche 28) y 8 h (noche 29); D-3 14 h y 10 h. La mediana de 4 sigue en 0 h, pero IFS discrepa.

### 2.6 Procedencia de la evidencia operativa F03 (skiinfo)
Descarga propia de la URL de F03 a fecha 2-dic: «Les Angles 11 déc.», «Porte Puymorens 04 déc.», y Font-Romeu, Pyrénées 2000, Cambre d'Aze y Formiguères el 04 déc. F03 dice «Les Angles 27-nov; … Porté 5-dic». No sé si la página cambió o si se leyó mal: UNKNOWN. F03 no tiene captura ni hash archivados.

## 3. Hallazgos

| ID | Sev. | Hallazgo | Evidencia | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| D5-01 | **P1** | El informe dice «Mediana de 4 modelos» y F09 dice «(4 modelos)», pero el CSV no tiene ningún dato de ECMWF (fila UNKNOWN). La tabla y el EMA son de 3 modelos. Además, F01, la previsión archivada que se puntúa, es IFS, justo el modelo ausente. | `GEO05-FORENSE-NOV2026.md:24`; `evidencias.csv:10`; `noches-modelos.csv:2` | OBSERVADO | Corregir a «3 modelos (IFS UNKNOWN)» o regenerar con los 4. Con IFS (§2.5) el EMA pasa a 4,1/4,7/4,4 e IFS daba 16 h las noches 28–29, así que la conclusión se refuerza. | S |
| D5-02 | **P1** | La regeneración no es reproducible: cada ejecución puede perder modelos distintos (1-dic: falta IFS; 2-dic: faltan los otros 3). No queda registro de qué ejecución produjo cada fila ni de cuándo. | §2.5; `geo05_forense.py:86-93,133-136` | OBSERVADO | Añadir al CSV la marca temporal de descarga y el hash de la respuesta. Fallar o avisar si falta un modelo, y combinar ejecuciones en vez de sobrescribir. | M |
| D5-03 | **P1** | `estado` es «OK» con cualquier hora válida (`"OK" if c["n"]`). Una noche incompleta (1-dic, 6 de 16 h) sale como OK con 6 h ≤ −2, que se compararían con un pronóstico de 16 h. El informe la marca bien como UNKNOWN, pero el script no. | `geo05_forense.py:146,163`; `/tmp/fo/noches-xema.csv` | OBSERVADO | Usar `estado=OK` solo si `h_con_dato == 16`; si no, PARCIAL o UNKNOWN, y excluirla del EMA. Añadir una prueba. | S |
| D5-04 | **P1** | Hallazgo 1 afirma que el gradiente fijo «se equivoca por abajo» (Masella 1.700 m, 0 h, frente a «el fondo observaba frío»). No hay observación a 1.700 m. Das (1.097 m) dio 10/5 h, pero Puigcerdà (1.150 m) dio 0/0. La profundidad de la cubeta es UNKNOWN y el propio informe admite en el Hallazgo 2 que no se puede puntuar sin estación en el Pla de Masella. | `GEO05-…md:42-43` frente a `:48`; `noches-xema.csv:31-32,39-40` | OBSERVADO (falta de dato) / SUPUESTO (la conclusión) | Rebajar a «no verificable a 1.700 m; Das frío y Puigcerdà no». Mantener el fallo por arriba (sí observado) y separar el de abajo como hipótesis. | S |
| D5-05 | **P1** | Procedencia de F03: la página de skiinfo dice hoy Les Angles 11-déc y Porté 04-déc, frente a 27-nov y 5-dic en F03. No hay captura archivada. | §2.6; `evidencias.csv:4` | OBSERVADO (discrepancia) / UNKNOWN (cuál es la cierta) | Archivar captura o hash de las fuentes web en el momento de la consulta. Marcar F03 como «sin captura, no verificable». | S |
| D5-06 | P2 | El 0 h observado en la Tosa la noche 29 es marginal. Hubo 2 semihoras con Tw ≤ −2,0 (−2,0 y −2,03) que se pierden porque la agregación horaria toma una sola lectura por hora. Con HR −5 puntos salen 10 semihoras. La noche 28 es robusta (Tw ≥ −0,43). | §2.4; `geo05_forense.py:120-121` | OBSERVADO | Documentar el criterio horario y dar el resultado semihorario como sensibilidad. La conclusión (el modelo esperaba 9–12 h y hubo 0–1 h) no cambia de signo. | S |
| D5-07 | P2 | `xema()` se queda con la «última lectura» de cada hora según el orden de la API, sin `$order`. El orden de Socrata no está garantizado. Hoy sale cronológico y se reproduce, pero puede cambiar. | `geo05_forense.py:113-121` | OBSERVADO (sin `$order`) / SUPUESTO (riesgo) | Añadir `$order=data_lectura` o fijar la regla (:00, :30 o media). | S |
| D5-08 | P2 | Datos XEMA no validados (`codi_estat` en blanco o T). La licencia es propiedad de METEOCAT y el repo guarda datos derivados. | Metadatos `nzvn-apee` | OBSERVADO | Anotarlo en F08 y repetir la descarga cuando estén validados. Que `support-legal-compliance-checker` revise la redistribución de los datos derivados. | S |
| D5-09 | P2 | El §1 del informe etiqueta la clase como «Reanálisis o análisis», pero son los primeros pasos encadenados de cada ciclo (el docstring lo dice bien). No es un reanálisis. | `GEO05-…md:17` frente a `geo05_forense.py:9-10` | OBSERVADO | Llamarlo «reconstrucción de corto plazo (no reanálisis)». | S |
| D5-10 | P2 | La frase «la reducción con gradiente fijo invierte la estructura vertical» se presenta como causa. Es plausible, pero también podría ser una inversión mal resuelta en la rejilla del modelo o la elevación del punto de rejilla. E3 no está verificado (lo dice el propio informe). | `GEO05-…md:43,54` | SUPUESTO | Formularlo como hipótesis principal pendiente de E3. | S |
| D5-11 | P2 | La afirmación «8 noches en 1 punto no demuestran habilidad» es correcta y se queda corta. (a) No hay referencia (persistencia o climatología), así que no se puede hablar de habilidad. (b) El tope de 16 h satura 5 de 8 noches: el EMA está censurado y lo dominan 3 noches (27–29), de un mismo régimen y autocorreladas; n efectivo ≈ 2–3. (c) Las diferencias 3,8/3,9/4,8 salen de 1–8 h en 2–3 noches y no son distinguibles del ruido. (d) La Tosa (cima ventilada a 2.478 m) frente a 2.300 m: 178 m más alta y más mezclada. Una pista abrigada puede enfriarse radiativamente más que la cima, así que el 0 h observado puede infravalorar las horas en pista. | `noches-xema.csv:2-9`; recálculo §2.3 | OBSERVADO (b, c) / SUPUESTO (d) | No ordenar las fuentes por EMA. Usar el resultado solo como estudio de caso. Para la habilidad: referencia de persistencia, varias estaciones y temporadas, y IC por bootstrap de bloques. | M |
| D5-12 | P2 | La noche 27 (obs. 10 h frente a 16 h en todas las fuentes) también es un fallo y no se comenta. Pesa 6 h en cada EMA. | §2.3 | OBSERVADO | Mencionarla en el Hallazgo 1 o en los límites. | S |

### Comprobaciones superadas (OBSERVADO)
- **Separación de clases.** El script etiqueta cada fila con `fuente` (reconstrucción, D-1, D-3) y nunca las combina. La XEMA va en un CSV aparte. El informe da tabla y EMA por separado para cada clase. **El reanálisis o reconstrucción nunca se usa como previsión** (criterio a cumplido).
- **Evidencia no encontrada sin inventar.**
  - F05 (partes de producción), F06 (testimonio del titular sin fecha ni lugar) y F07 (webcams) están como PENDIENTE con contenido UNKNOWN.
  - La noche del 1-dic está como UNKNOWN en el informe.
  - No he encontrado evidencia operativa ni testimonial fabricada (criterio b cumplido, con la salvedad de procedencia de F03 en D5-05).
- **Inversión del 28–29 en cotas altas.**
  - Es robusta en el signo: tres estaciones independientes en cima (ZD 2.478, Z3 2.230, Z9 2.143 m) dan 0 h las dos noches.
  - Tmin de 2,7/3,2/3,6 °C la noche 28, con Das por debajo.
  - Que la Tosa no sea representativa no basta para explicar el 0 h generalizado entre 2.143 y 2.478 m.
  - Si se demostrara que una pista abrigada a 2.300 m tuvo Tw ≤ −2 esas noches, retiraría el «fallo por arriba».
- **Horas.** Modelos y XEMA en UTC (§2.4).
- **Fórmula de Tw desde HR.**
  - Inversión de Magnus para Td (17,62/243,12) y psicrométrica a presión estándar de la cota (17,67/243,5).
  - Constantes ligeramente distintas, con diferencias del orden de 0,01–0,05 °C: SUPUESTO, no medido en todo el rango.
  - Calculada sobre agua también bajo 0 °C, lo habitual para HR de estación.
  - Es correcta para el uso, con la sensibilidad a la HR de D5-06.

## 4. Lo no comprobado
- Contenido de F01 y F02 (`claude/seguimiento-pirineo-nov-2026.md`, `claude/modelo-cubeta-fria-das.md`). Son documentos del Proyecto, no están en el repo y no los puedo leer aquí: UNKNOWN. Por tanto, el «Hallazgo 2» (F01 acertó el régimen y falló el calendario) no está verificado, como tampoco la diferencia de umbral entre F01 (−2,5) y el informe (−2).
- F04 (Nevasport): no lo he descargado.
- Re-descarga XEMA completa de Z3, Z9 y YA: solo la he comparado vía `/tmp/fo` (noches 23–30 idénticas). ZD y DP también con descarga propia.
- Estabilidad de Previous Runs entre el 1 y el 2-dic para los 3 modelos versionados: no la he podido contrastar, porque fallaron en mi ejecución.
- Precisión del sensor de HR de la Tosa con HR cerca del 100 % y T < 0: UNKNOWN.
- No he ejecutado la suite del CI (`ruff`, `integrity.py`, `selftest`), que queda fuera del encargo.

## 5. Veredicto
**ACEPTA CON RESERVAS.**
- **Se mantiene:**
  - La separación de clases es correcta y el reanálisis nunca se usa como previsión.
  - No hay evidencia inventada; lo ausente está como PENDIENTE o UNKNOWN.
  - La tabla y el EMA se reproducen exactamente.
  - La inversión del 28–29 en cotas altas está bien sostenida por 3 estaciones.
- **Antes de dar el informe por bueno, corregir:**
  - D5-01: son 3 modelos, no 4, y falta IFS.
  - D5-03: una noche incompleta sale como OK.
  - D5-04: el «fallo por abajo» no es verificable.
  - D5-05: procedencia de F03.
- **Recomendado:** D5-02, para que la reproducción sea determinista.
- **Ningún P0.**
