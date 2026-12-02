# Revisión independiente SEPI-GEO-01: geografía y coherencia espacial

- **Revisor:** perfil Ante `academic/academic-geographer.md` ("Geographer"). SHA-256 `4acf4a6ee6ae96ce562323c8ce508db9f2eb0ece016fc754214be9587c071c0d`, que empieza por `4acf4a6ee6ae96ce` como se pidió (OBSERVADO). Método adoptado: primero el relieve; después la hidrología (por dónde drena cada punto) y la coherencia entre la posición geográfica y el papel que se le asigna a cada punto.
- **Fecha:** 2-12-2026. Revisión de solo lectura. No se ha escrito en `wt-sepi`, `meteoportinatx` ni `sepi-data`. Los scripts propios están en `/tmp/geo01rev/`.
- **Objeto revisado:** `docs/SEPI-GEO-01.md`, `docs/SEPI-GEO-01b.md`, `docs/datos/sepi-geo01/*`, `scripts/build_terrain_derivatives.py`, `geo_terrain_core.py`, `compare_orografia.py`, `verify_terrain.py` y `geo01b_cubetas.py` (parcial), además de `SEPI_DATA/terrain/`.
- **No-objeto:** validación térmica (GEO-03), los MDT nacionales (GEO-02), el diseño de GEO-07 y el código operativo de `src/pirineo.py`, que solo se ha leído para entender cómo se usan las cotas.

## 0. Qué debía demostrar GEO-01 según el protocolo congelado

`git show 1ae92c1:docs/SEPI-P-PROTOCOLO.md` (306 líneas) **no define GEO-01** y no contiene la cadena "GEO" (OBSERVADO, con grep). La única exigencia espacial es la de §1, en el no-objeto: *"Ninguna predicción para una estación concreta … necesitan una reducción de escala orográfica validada (EK-03b)"*. Por tanto:
- GEO-01 es un diagnóstico autorizado aparte, no un entregable del protocolo. El documento lo dice ("No modifica … el protocolo SEPI-P").
- La vara de medir que se aplica aquí es la que GEO-01 se fija a sí mismo: reproducir el motor, separar el efecto del DEM del efecto de la escala, y comprobar cotas, NODATA y proyección. Se añade una comprobación más: que nada de GEO-01 se presente como la reducción de escala EK-03b.

## 1. Comandos ejecutados y resultados reales

| # | Comando (resumido) | Resultado |
|---|---|---|
| 1 | `sha256sum /tmp/ante/academic/academic-geographer.md` | `4acf4a6e…c071c0d` ✓ |
| 2 | Lectura de los metadatos de las teselas con rasterio | GLO-30: EPSG:4326, 3600², paso 1″, `AREA_OR_POINT=Point`, origen desplazado medio píxel (0,99986 / 43,00014), así que GDAL ya corrige el registro de punto. GLO-90: paso 3″. Derivados: EPSG:32631, 30 m y 90 m, con el mismo origen (325080, 4790070). **Las teselas no declaran `nodata`** (nodata=None) |
| 3 | SHA-256 de las 24 teselas frente a `manifest.json` | 0 discrepancias en GLO-30 y 0 en GLO-90 ✓ |
| 4 | NaN y ceros en el núcleo de `V1_z.tif` y `V3_z.tif` (recorte de 22 km) | 0 NaN y 0 ceros. z del núcleo: V1 de 93,2 a 3089,9 m; V3 de 91,3 a 3112,8 m. Coincide con `verify_report.json` ✓ |
| 5 | Recálculo de las tablas §1–§5 del documento desde `terrain_statistics.csv` y `summit_validation.csv` | **Todas las cifras se reproducen**: CPI V1k→V3k MAE 0,046 y ρ 1,000; V0→V0r MAE 0,183 y ρ 0,992; pendiente, orientación, TPI y SVF de §3; tabla de cimas (GLO-30 máx. 250 m: mediana −9,4, MAE 20,7, 4 casos > 50 m). Una excepción menor en GG-03 |
| 6 | `sample.py`: GLO-30 bruto (4326, píxel) y V3 en los 129 puntos, frente a `alt_ref` y al CSV | \|bruto − V3 del CSV\|: mediana 2,9 m, máximo 41 m (reproyección bilineal en ladera). Sesgo del bruto respecto a la referencia: cimas −40 m, collados −11, pueblos −7,2 (MAE 14,7), estaciones +8,1 |
| 7 | `basins.py`: *priority-flood* sobre V1 agregado a 180 m y trazado del desagüe de cada punto hasta el borde | Salidas: 73 al S (Segre–Ebro), 21 + 3 al N (Ariège/Hers, Atlántico), 14 al N-E (Aude), 10 al E (Têt), 6 al SE (Ter), 1 al O (Noguera Pallaresa) y 1 al S (Llobregat) |
| 8 | GLO-90 frente a GLO-30 en la tesela N42 E001 | GLO-90 − GLO-30[0::3,0::3] (píxel alineado): **MAE 1,63 m**, P95 4,85 m. GLO-90 − media de 3×3: MAE 10,3 m |
| 9 | `d8test.py`: D8 a 30 m sobre una ventana de V3 en la Cerdanya (1,55–2,15 E; 42,25–42,62 N), con y sin relleno de depresiones | Área drenada máxima de toda la ventana: **36,6 km² sin relleno** y 1111 km² con relleno. Máximo en 1 km (sin / con relleno): Bellver 0,93 / 776; Llívia 0,56 / 146; Martinet 1,6 / 920; Alp 0,20 / 53; Bourg-Madame 8,6 / 265 km² |
| 10 | Profundidad hasta el collado de salida (D1 de GEO-01b) en la misma ventana, a 30 m | Mediana 0 y P99 0. 0,27 % de celdas > 1 m. **D1 = 0,00 m en el punto** en Bellver, Das, Puigcerdà, Llívia, Martinet y Saillagouse (máximo en 1 km: 0,2–3,3 m) |
| 11 | `cub.py`: altura sobre el fondo en 5 km (V1) de los pueblos de la Cerdanya, el Capcir y el Carol | Bellver 51 m, Llívia 67 m, Puigcerdà 131 m (TPI de 1 km en V3 = **+52 m**)… Lles 580 m, St-Pierre-dels-Forcats 525 m (desagua al **Têt**), Targasonne 421, Odeillo 381, Bolquère 325, Eyne 309 m; todos con `cubeta_calibrable=True` |
| 12 | `peaks.py`: máximo de GLO-30 en 1 km y 2 km alrededor de cada cima | Noufonts: la cota de referencia aparece a **780 m** de la coordenada (Δ +5 m). Tossa d'Alp: a 496 m (Δ +2). Pic de la Mina: a 989 m. Roc Colom: en 1 km hay 2911 m a 988 m, que es la cima de Puigpedrós. Pic d'Envalira: referencia 2664 m, con 2797 m a 907 m y 2862 m a 1,67 km |
| 13 | Puntos duplicados (< 300 m) | 9 de los 17 `estacion_esqui` están a ≤ 272 m de otro punto, y 5 en la misma coordenada exacta (masella, camurac, el_tarter/gv_soldeu, arinsal/pal_arinsal, st_pierre/cambre_aze) |
| 14 | Lectura con ventana en el borde de la tesela (Baxouillade, 42,6619 N; 1,9993 E, a 78 m del meridiano 2° E) | Las ventanas se recortan a 25×15 (GLO-30) y 25×13 (GLO-90). Falta el lado este |
| 15 | Convergencia de cuadrícula UTM 31N | −1,43° en 0,88 E y −1,25° en 1,15 E; ≈ 0 en 2,9 E |

También se ejecutaron comandos de git **de solo lectura**: el `git show` indicado y un `git log --oneline` del documento. Ninguno escribe.

## 2. Hallazgos

### GG-01 · P1 · GLO-90 no es un DEM independiente de GLO-30: el "efecto del DEM" está mal etiquetado
- **Evidencia:** comando 8. En la tesela N42 E001, GLO-90 coincide con el submuestreo de GLO-30 en el píxel alineado (MAE 1,63 m), pero no con su media de 3×3 (MAE 10,3 m). Afecta a `SEPI-GEO-01.md:34`, `:41-46` y `:49-50` (la columna "V1→V2 (DEM, 90 m)").
- **Estado:** OBSERVADO en 1 de 12 teselas. Para las otras 11 es SUPUESTO. Que ambos productos procedan de la misma fuente WorldDEM es también SUPUESTO por documentación del producto, no verificado aquí.
- **Implicación:** V1→V2 y V1k→V3k no comparan dos DEM. Comparan **submuestreo frente a promedio del mismo dato**. Que a 1 km "cambiar de DEM casi no cambia nada" (ρ = 0,9996) es casi una identidad por construcción, no una prueba de que la fuente no importe. Coincide con el propio hallazgo del documento de que "muestrear frente a promediar mueve más que el DEM": es el mismo efecto con otro nombre.
- **Recomendación:** renombrar el efecto como "submuestreo puntual frente a agregación" y reservar "efecto del DEM" para GEO-02 (MDT de ICGC, RGE ALTI y Andorra, que sí son independientes). Repetir el comando 8 en las 12 teselas y documentarlo.
- **Esfuerzo:** S.

### GG-02 · P1 · La inestabilidad del CPI nativo se debe sobre todo al D8 sin relleno de depresiones sobre un modelo de superficie, no a la cercanía al cauce
- **Evidencia:** comando 9 y `build_terrain_derivatives.py:167` (D8 sobre `gaussian_filter(z, 0.7)`, sin *fill* ni *breach*). Sin relleno, el Segre se fragmenta: el área drenada máxima en una ventana de unos 40×45 km es 36,6 km², cuando con relleno es ≥ 1111 km². En Bellver y en Llívia el máximo en 1 km queda por debajo de 1 km², así que log10 < 0 y el CPI vale 0. Eso explica directamente "Llívia 0,0 en V3" y que Bellver tenga CPI 0 en V3, con V1 = 1,76 y V0 = 4,69.
- **Estado:** OBSERVADO. La ventana recorta la cuenca alta, así que los valores con relleno son cotas inferiores.
- **Implicación:** la explicación de `SEPI-GEO-01.md:65` ("depende de que el punto caiga o no cerca del cauce D8") es incompleta, y el diagnóstico de §4 ("no se traslada bien") mezcla un defecto del algoritmo con un efecto de escala. El D8 del motor a 1 km (`build_orografia_pirineo.py:295-314`) tampoco rellena; el efecto allí es menor, pero su magnitud es UNKNOWN.
- **Recomendación:** aplicar *priority-flood* con épsilon, o *breaching*, antes de D8 en V1, V2 y V3; recalcular §4 y corregir el texto de §4 y de GEO-01b §1 antes de usar esa inestabilidad como motivación.
- **Esfuerzo:** S–M.

### GG-03 · P1 · Representatividad de los pueblos de referencia: Puigcerdà no está en el fondo, y `cubeta_calibrable` mezcla fondo y ladera
- **Evidencia:** comando 11.
  - Puigcerdà tiene un TPI de 1 km en V3 de +52 m y está 131 m sobre el fondo en 5 km: es un promontorio. Que su CPI nativo sea ≈ 0 es **geomorfológicamente coherente** (el aire frío drena), no necesariamente inestable.
  - El documento dice "≈ 0 en V1 y V3", pero V3 = 0,871 (`points_comparison.csv`). Discrepancia menor.
  - Hay 6 pueblos `cubeta_calibrable=True` a 300–580 m sobre el fondo: Lles, St-Pierre, Targasonne, Odeillo, Bolquère y Eyne.
  - St-Pierre-dels-Forcats, con zona "Cerdagne", **desagua al Têt** (comando 7), no a la cubeta del Segre.
- **Estado:** OBSERVADO.
- **Implicación:** el subconjunto "pueblo" (n = 56) mezcla fondos de valle, terrazas, solanas y collados. GEO-01b §3 exige que "ningún pueblo de referencia (Das, Puigcerdà, Llívia, Bellver, Martinet) cambie de cuartil", e incluye a Puigcerdà, que no representa un fondo de cubeta. La ubicación de la estación termométrica de Puigcerdà es UNKNOWN.
- **Recomendación:** antes de congelar GEO-01b y GEO-03, clasificar los puntos por posición geomorfológica (fondo, terraza, ladera, collado) con la altura sobre el fondo y el TPI multiescala. Sustituir Puigcerdà por la coordenada real de la estación de observación. Revisar `cubeta_calibrable` en el motor; es un cambio fuera de este PR, se propone por separado.
- **Esfuerzo:** S.

### GG-04 · P1 · Faltan la vertiente y la cuenca: las zonas son políticas, no hidrográficas
- **Evidencia:** comando 7 y `terrain_statistics.csv` (subconjuntos solo por `tipo`).
  - Pas de la Casa, `est_gv_pas` y Port d'Envalira (zona "Andorra") desaguan al **Ariège, en la vertiente atlántica**, igual que Pic Cabaneta y Pic d'Escobes.
  - El Capcir va al Aude; Mont-Louis, La Llagonne y St-Pierre al Têt; Núria, Ribes, Toses y Planoles al Ter; Pedraforca al Llobregat; y Porté y el Col de Puymorens (punto) al Segre.
- **Estado:** OBSERVADO para los desagües; la identidad de cada río por su salida es SUPUESTO razonable.
- **Implicación:** para el föhn, el bloqueo y la sombra pluviométrica (GEO-07), y para cualquier contraste entre vertientes, el atributo decisivo es la vertiente. Hoy no existe, y `zona` puede inducir a error, por ejemplo al tratar Pas de la Casa como Andorra-sur.
- **Recomendación:** añadir a cada punto `cuenca` y `vertiente` (Atlántico / Mediterráneo-Ebro / Mediterráneo directo / divisoria) calculadas del DEM, más un indicador `en_divisoria` para cimas y collados, e informar las estadísticas también por vertiente.
- **Esfuerzo:** S.

### GG-05 · P1 · Errores de coordenada y de cota de referencia, también en pueblos
- **Evidencia:** comandos 6 y 12.
  - **Cimas:** la cota de referencia aparece a 0,5–1 km de la coordenada en Noufonts (780 m), Tossa d'Alp (496 m) y Pic de la Mina (989 m). En Pic d'Envalira la cota de referencia no corresponde a ningún máximo cercano: hay 2797 m a 0,9 km.
  - **Pueblos no señalados en el documento:** Núria tiene referencia 2180 m y GLO-30 1968 m (mínimo en 500 m: 1952). Ribes tiene 1077 frente a 908 m. Es el máximo de 217 m de la fila "pueblo" en `terrain_statistics.csv`.
- **Estado:** OBSERVADO como discrepancia con el DEM. Que el error esté en la referencia y no en el DEM es SUPUESTO, aunque muy probable: el DEM concuerda con el resto de puntos con una mediana de 5,8 m.
- **Implicación:** con errores de 0,5–1 km, las métricas a 30 m (pendiente, orientación, TPI de 250 m y CPI nativo) **no describen el lugar nombrado**. Parte del cambio V1→V3 en cimas es ruido de localización. El documento lo apunta para las cimas (§5); en los pueblos no.
- **Recomendación:** auditar las coordenadas y cotas con nomenclátores oficiales (ICGC, IGN-F, Andorra) antes de GEO-03. Marcar Núria y Ribes. Informar las métricas nativas solo en puntos con coordenada verificada.
- **Esfuerzo:** M.

### GG-06 · P1 · Sesgo cima/fondo del sistema actual que el documento no destaca
- **Evidencia:** `terrain_statistics.csv`, filas 1–8.
  - A escala del motor, la altitud V0r rebaja las cimas con un sesgo de **−230 m** (V1k −255) y eleva los pueblos **+31 m** (V1k +52).
  - V3 deja el sesgo en −44 m en cimas y −8 m en pueblos.
- **Estado:** OBSERVADO.
- **Implicación:** es el resultado geográfico más relevante de la comparación, porque el suavizado a 1 km aplana el relieve: hunde las cimas y rellena los fondos. Sin embargo, el documento solo lo analiza para el CPI y el TPI. El motor operativo usa `alt_dem` (otras teselas de unos 76 m y `snap_peak` en 1,5 km, `src/pirineo.py:216-253`), no la malla de 1 km. Esa ruta no la evalúa GEO-01. Con el radio de 1,5 km, `snap_peak` podría saltar a una cima vecina: en GLO-30, Roc Colom → Puigpedrós (2911 m a 988 m). Es SUPUESTO para el DEM del motor y UNKNOWN su efecto real.
- **Recomendación:**
  - Añadir a §5 la tabla de sesgos por tipo a escala del motor.
  - Comparar en GEO-03 también la cota que realmente usa el motor (`alt_dem`).
  - Proponer aparte, fuera de alcance, que `snap_peak` limite el salto (por ejemplo a 300–500 m) o exija prominencia.
- **Esfuerzo:** S (documento) y M (motor).

### GG-07 · P2 · Pseudo-replicación y subconjuntos sin informar
- **Evidencia:** comando 13. Además, los tipos `collado` (4) y `estacion` (8) no tienen fila propia en `terrain_statistics.csv` y solo entran en "todos".
- **Estado:** OBSERVADO.
- **Implicación:** las "estaciones de esquí" representan la base o el pueblo, no el dominio esquiable. Se cuentan dos veces en "todos". El ρ de "todos" sube además por la heterogeneidad entre cimas y fondos: un ρ ≥ 0,996 con 129 puntos de 465 a 3143 m es poco exigente.
- **Recomendación:** quitar los duplicados exactos de las estadísticas agregadas; informar los collados (claves para Envalira y Puymorens); dar el ρ dentro de cada tipo como métrica principal.
- **Esfuerzo:** S.

### GG-08 · P1 (sobre GEO-01b) · D1 "profundidad hasta el collado de salida" es ≈ 0 en una cuenca abierta
- **Evidencia:** comando 10. La Cerdanya drena al Segre y no es una depresión hidrológica cerrada: D1 = 0 en los 6 pueblos de referencia. Los máximos locales, de 1–30 m, son con toda probabilidad artefactos del DSM (puentes, dosel, presas; SUPUESTO).
- **Estado:** OBSERVADO en la ventana. GEO-01b declara que aún no se ha calculado sobre el DEM real, y esto lo anticipa.
- **Implicación:** el embalse de aire frío lo controla el estrechamiento a la salida (gargantas y desfiladeros) y la estabilidad, no un umbral hidrológico. D1 no discriminará y premiará artefactos.
- **Recomendación:** redefinir D1 antes de congelar GEO-01b. Por ejemplo, como altura del fondo sobre la cota del estrechamiento de salida aguas abajo dentro de un radio, o como profundidad del valle a partir del horizonte multidireccional. Si se mantiene, exigir un DTM (GEO-02) o un umbral mínimo de profundidad y área.
- **Esfuerzo:** M.

### GG-09 · P2 · Lectura recortada en el borde de tesela (validación de cimas)
- **Evidencia:** comando 14 y `build_terrain_derivatives.py:255-268`, que lee con ventana sin `boundless` y en una sola tesela.
- **Estado:** OBSERVADO. Solo afecta a 1 de 44 cimas (Pic de Baxouillade): el máximo en 250 m y en 90 m omite el lado este, y en GLO-90 casi todo el disco.
- **Recomendación:** leer del mosaico o con `boundless=True`.
- **Esfuerzo:** S.

### GG-10 · P2 · Proyección y orientación: convergencia de cuadrícula y anisotropía de GLO-30
- **Evidencia:** comando 15 y `build_terrain_derivatives.py:97-107` y `:350-351`.
  - La orientación y los 16 sectores de exposición se miden respecto al **norte de cuadrícula UTM**. El desfase respecto al norte geográfico llega a −1,25° en 1,15 E y a −1,43° en el margen oeste.
  - GLO-30 tiene un paso de 1″ (≈ 22,8 m E-O y 30,9 m N-S a 42,5° N), y se remuestrea bilinealmente a 30 m cuadrados. Eso suaviza en la dirección E-O e influye algo en la pendiente de V3.
- **Estado:** OBSERVADO. El impacto es menor: unos 1,4° frente a sectores de 22,5°.
- **Recomendación:** documentarlo en el manifiesto y, si GEO-07 usa la orientación con fines físicos, corregir la convergencia (rotar por γ = Δλ·sen φ).
- **Esfuerzo:** S.

### GG-11 · P2 · Detalles de método
- **(a) Desfase del P75 interpolado.** `zoom(p75k, f, order=1)` (`build_terrain_derivatives.py:166`) alinea esquina con esquina, no centro con centro. El P75 interpolado se desplaza hasta unos 0,5 km en los bordes del dominio. Es SUPUESTO por el comportamiento de scipy; el impacto es bajo porque la ventana es de 13 km.
- **(b) Fórmula del factor de vista del cielo.** El código usa la media de cos²(horizonte), es decir, 1 − media de sen². Es la forma de superficie horizontal con radiancia isótropa. GEO-01b §2 la atribuye a Zakšek et al. (2011), cuya formulación es 1 − media de sen γ. OBSERVADO en `geo_terrain_core.py:105` y `SEPI-GEO-01b.md`. Hay que corregir la cita o la fórmula; el SVF debe ser coherente entre GEO-01 y GEO-01b.
- **(c) Teselas sin nodata declarado.** No es un problema en el dominio (0 NaN en el núcleo), pero conviene dejarlo escrito en el manifiesto.
- **Esfuerzo:** S.

### GG-12 · P2 · Trazabilidad con el protocolo y el dominio
- **Evidencia:**
  - El protocolo congelado `1ae92c1` solo exige EK-03b para predecir por estación. GEO-01 no enlaza EK-03b ni aclara que **no** la satisface; GEO-04 ("corrección orográfica") podría confundirse con ella.
  - El dominio del motor (lon_w 1,15 E, más 22 km hasta unos 0,88 E) cubre solo en parte los macizos S2M 69 (Couserans) y 70 (Haute-Ariège) del protocolo. Es SUPUESTO por la extensión aproximada de los macizos.
- **Recomendación:** añadir una línea en "Límites": *"GEO-01 no constituye la reducción de escala EK-03b exigida por SEPI-P §1; no habilita predicciones por estación"*. Declarar la cobertura parcial de los macizos 69 y 70 si GEO-01 se usara para SEPI-P.
- **Esfuerzo:** S.

## 3. Lo que se sostiene (OBSERVADO)
- Integridad de las entradas: SHA-256 de las 24 teselas; NODATA tratado como NaN y nunca como cero; registro de punto tratado bien por GDAL; EPSG:32631 adecuado para 0,88–2,92 E (zona 31); la vertical EGM2008 se declara y la comparación con las referencias nacionales se difiere con prudencia.
- Las cifras del documento se reproducen desde los CSV, y los CSV del repositorio son idénticos byte a byte a los de `SEPI_DATA/terrain/geo01/`.
- Las conclusiones prudentes son correctas: no sustituir el CPI, no usar el máximo en 250 m como altitud del punto, y que un cambio grande de índice no demuestra mejora.
- La alineación de las rejillas V1/V2/V3 (mismo origen UTM y bloques de 3×3) es correcta.

## 4. No comprobado
- Las otras 11 teselas en el comando 8 (GLO-90 frente a GLO-30).
- El D8 con relleno en todo el dominio y el recálculo completo del CPI nativo. Solo se hizo en una ventana de la Cerdanya y los valores con relleno son cotas inferiores.
- El DEM y el `snap_peak` reales del motor (`alt_dem`).
- Las cotas y coordenadas oficiales en nomenclátores, ni la ubicación real de las estaciones termométricas.
- `exposure_by_sector.csv`: solo se revisó la cabecera y el algoritmo, no los valores por sector.
- `compare_orografia.py` y `verify_terrain.py`: no se ejecutaron (no se reescriben salidas); se verificaron sus resultados de forma independiente.
- GEO-01b sobre el DEM real, salvo D1 en la ventana.

## 5. Veredicto

**ACEPTA CON RESERVAS.**

Los datos, la proyección, el tratamiento de NODATA y las cifras son correctos y reproducibles, y no hay ningún P0. Pero tres conclusiones espaciales necesitan corregirse antes de servir de base a GEO-01b y GEO-03:
1. "El efecto del DEM es nulo a 1 km" compara el mismo DEM consigo mismo (GG-01).
2. "El CPI nativo es inestable por la cercanía al cauce" se debe sobre todo a un D8 sin relleno (GG-02).
3. Los puntos de referencia mezclan fondo, ladera y vertientes distintas, con errores de coordenada y de cota no señalados (GG-03, GG-04 y GG-05).

Además, D1 de GEO-01b debe redefinirse antes de congelarlo (GG-08).
