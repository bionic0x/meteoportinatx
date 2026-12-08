# SEPI · Teleconexiones sobre el ranking de 58 inviernos (diagnóstico)

Paso 3 de los «Siguientes pasos» de `docs/SEPI.md`, dentro de las hipótesis H1 y H5 del protocolo congelado (`docs/SEPI-PROTOCOLO.md`, §6). Es un análisis **diagnóstico**: los índices son del mismo invierno y el protocolo prohíbe usarlos como predictores (§6 y §7, «fuga de información»). Nada de esto es un pronóstico estacional.

## 1. Plan fijado antes de calcular (7-12-2026)

Esta sección se escribió y se subió al repositorio (commit `92e5727`) **antes** de ejecutar el análisis. Los resultados de la §2 no pueden cambiarla.

**Objetivo.** Medir cuánto se asocian los índices de teleconexión de CPC con el índice de invierno `I` de SEPI F03 v2 (`docs/datos/sepi-f03-v2/rankings_v2.csv`, variante principal) en los seis dominios, y si esa asociación cambia entre la vertiente oriental-mediterránea y la septentrional-atlántica (H1). Describir los inviernos de El Niño y La Niña (H5).

**Variables objetivo (12).** `I` en el estrato llano a 1.800 m y a 2.100 m de cada dominio: Couserans (control), Haute-Ariège, Orlu–St-Barthélemy, Andorra, Capcir–Puymorens y Cerdagne–Canigou. Las orientaciones N20 y NO20 no entran en las familias de pruebas.

**Índices (NOAA CPC, mismo invierno).**
- Familia H1 (sinóptica): media de diciembre a marzo de NAO, EA, EA/WR y SCA (`tele_index.nh`), y número de días con NAO diaria ≤ −1 de diciembre a marzo (`norm.daily.nao.cdas.z500`).
- Familia H5 (remota): ONI de diciembre a febrero (`oni.ascii.txt`).
- El invierno que empieza el año Y usa diciembre de Y y enero a marzo de Y+1; el ONI de DJF es la fila con año Y+1.

**Contraste de vertiente (familia H1-V).** Por invierno, `ΔEO` = media de `I` en los tres dominios orientales (Andorra, Capcir–Puymorens y Cerdagne–Canigou) menos la media en los tres septentrionales (Couserans, Haute-Ariège y Orlu–St-Barthélemy), llano a 1.800 m. Se prueba la asociación de `ΔEO` con los seis índices.

**Estadística.**
- Spearman ρ para cada par índice × objetivo.
- Intervalo del 95 % por bootstrap de bloques móviles (bloques de 3 inviernos, 5.000 réplicas, semilla 20261207).
- p bilateral por permutación de inviernos (10.000 permutaciones, misma semilla).
- Corrección FDR de Benjamini–Hochberg **por familia**: H1 (5 índices × 12 objetivos = 60 pruebas), H5 (12) y H1-V (6). Se considera asociación solo si q < 0,10.
- Se publican todas las pruebas, también las nulas.

**Composites ENSO (H5, descriptivo).** Para cada dominio, percentil medio de `I` (llano 1.800 m) en los inviernos con ONI DJF ≥ 1,0 (El Niño moderado o mayor), ≥ 1,5 (fuerte) y ≤ −1,0 (La Niña moderada o mayor), con intervalo bootstrap de los inviernos del grupo. Con tan pocos casos es una descripción, no una prueba.

**Sensibilidad fijada de antemano.** Repetir las correlaciones con 1985–86 a 2025–26, porque entre 1968 y 1984 la vertiente sur es sobre todo modelo (clase C del protocolo).

**Lo que este análisis no hace.** No predice el invierno 2026–27. No usa estos índices como predictores. No afirma causalidad. No mira otros estratos ni variantes para buscar una señal.

## 2. Resultados (ejecutado el 8-12-2026)

Datos: NOAA CPC descargados el 8-12-2026 (índices hasta noviembre de 2026). Tablas en `docs/datos/sepi-telecon/`: `correlaciones.csv` (las 78 pruebas del análisis principal y las 78 de la sensibilidad), `indices_invierno.csv`, `composites_enso.csv`, `inviernos_referencia.csv` y `resumen.txt`. Reproducción: `SEPI_DATA=<carpeta con los tres ficheros de CPC> python scripts/sepi/teleconexiones.py` (unos 80 s).

### 2.1 Lo que no aparece

- **NAO media de diciembre a marzo:** ρ entre −0,07 y −0,23 en los seis dominios a 1.800 m (q ≥ 0,17). El signo es el esperado (NAO negativa, más nieve), pero la magnitud es pequeña y ningún intervalo la separa con claridad de cero.
- **Días con NAO ≤ −1:** ρ entre −0,10 y +0,10; nada.
- **El Niño (ONI de DJF):** ρ entre −0,03 y −0,20 (q ≥ 0,51); nada.
- **Contraste entre vertientes (H1-V):** ningún índice explica la diferencia entre los dominios orientales y los septentrionales. El mejor es EA/WR (ρ = 0,27, q = 0,24).

### 2.2 Lo único que pasa la corrección, y su fragilidad

Seis de las 78 pruebas tienen q < 0,10, todas de la familia H1:

| Índice | Objetivo | ρ [IC 95 %] | q |
|---|---|---|---|
| SCA | Orlu–St-Barthélemy, 1.800 m | +0,39 [+0,18; +0,59] | 0,076 |
| SCA | Orlu–St-Barthélemy, 2.100 m | +0,37 [+0,15; +0,58] | 0,076 |
| SCA | Andorra, 2.100 m | +0,36 [+0,12; +0,58] | 0,091 |
| SCA | Capcir–Puymorens, 2.100 m | +0,35 [+0,10; +0,57] | 0,091 |
| EA/WR | Couserans, 2.100 m | −0,40 [−0,58; −0,17] | 0,076 |
| EA/WR | Couserans, 1.800 m | −0,34 [−0,54; −0,13] | 0,099 |

- **En la sensibilidad 1985–2026 (41 inviernos) ninguna pasa** la corrección (mejor q = 0,11), aunque el signo de SCA es positivo en los 12 objetivos: ρ de +0,27 a +0,45 en cinco dominios, y más débil en Cerdagne–Canigou (+0,17 y +0,20). En el análisis principal Cerdagne a 1.800 m es justo el más bajo (+0,09).
- Lectura: el patrón escandinavo positivo (bloqueo sobre Escandinavia, vaguadas hacia el Mediterráneo occidental) se asocia de forma **débil pero consistente** con más nieve. Es compatible con H1 y con el resultado previo de SEPI sobre EA/WR, pero **no está confirmado**: explica en torno a un 10–15 % de la varianza de los rangos y no resiste el recorte de la serie.

### 2.3 El Niño y La Niña (descriptivo)

Percentil medio del índice de invierno (llano a 1.800 m; 50 = mediana de los 58 inviernos):

| Grupo | Inviernos | Couserans | Haute-Ariège | Orlu | Andorra | Capcir | Cerdagne |
|---|---|---|---|---|---|---|---|
| El Niño, ONI ≥ 1,0 | 8 | 38 | 40 | 38 | 35 [24; 46] | 39 | 39 |
| El Niño fuerte, ONI ≥ 1,5 | 6 | 37 | 36 | 35 | 32 [19; 46] | 40 | 36 |
| La Niña, ONI ≤ −1,0 | 9 | 50 | 50 | 41 | 39 | 36 | 40 |

- Los inviernos de El Niño quedan **por debajo de la mediana en todos los dominios**, pero el intervalo solo excluye 50 en Andorra. Con 6–8 casos es una tendencia descriptiva, no una prueba, y la correlación con el ONI (§2.1) no es significativa.
- La Niña tampoco favorece: en el este también queda por debajo de la mediana.

### 2.4 Los inviernos de referencia

| Invierno | NAO DJFM | Días NAO ≤ −1 | SCA | ONI DJF | Percentil en Andorra / Capcir / Cerdagne (1.800 m) |
|---|---|---|---|---|---|
| 1995–96 | −0,87 | 19 | +0,98 | −0,88 | 98 / 85 / 96 |
| 1996–97 | +0,03 | 22 | −0,58 | −0,41 | 65 / 64 / 78 |
| 1997–98 | −0,27 | 11 | +0,15 | +2,22 | 15 / 1 / 3 |
| 2015–16 | +0,84 | 1 | −0,34 | +2,50 | 20 / 30 / 43 |
| 2025–26 | +0,28 | 16 | +0,08 | −0,39 | 89 / 99 / 99 |

- **1995–96 y 2025–26 no comparten una NAO media negativa:** −0,87 frente a +0,28. Sí comparten muchos días sueltos de NAO muy negativa (19 y 16, frente a 11 en 1997–98 y 1 en 2015–16), lo que encaja con la hipótesis H6 de SEPI: importan los episodios y su secuencia más que la media del invierno.
- **1997–98**, el peor invierno de la serie en Capcir y Cerdagne, tuvo una NAO media ligeramente negativa. La NAO media no lo anticipaba.

### 2.5 Conclusión

- En 58 inviernos, **ningún índice medio de teleconexión explica de forma robusta la nieve del Pirineo oriental**, ni la NAO ni El Niño. Confirma, con una serie más larga, el resultado de la fase 01 de SEPI (17–19 inviernos).
- La única señal que supera la corrección, el patrón escandinavo, es débil y no resiste la sensibilidad.
- Los inviernos de El Niño tienden a quedar por debajo de la mediana, sin significación.

**Para el invierno 2026–27:** el ONI de septiembre a noviembre de 2026 es +2,73 (CPC). Estos resultados **no permiten pronosticar** la temporada: son índices del mismo invierno, y el protocolo los admite solo para diagnóstico. La evaluación predictiva es la fase 6 (SEPI-P), con fechas de emisión y validación fuera de muestra.

### 2.6 Límites

- S2M es una reconstrucción que asimila observaciones; no es una medición independiente (ver `docs/SEPI.md`, «Límites»).
- Medias de diciembre a marzo: ocultan la variabilidad dentro del invierno.
- 2006–07 queda fuera del recuento de días de NAO negativa: CPC tiene un día de enero de 2007 sin valor, y la serie no se rellena.
- No incluye WeMO ni el catálogo de calentamientos estratosféricos, previstos en `docs/SEPI.md` (paso 3); quedan pendientes.
- Los índices de CPC están estandarizados con la climatología 1981–2010 y pueden revisarse en futuras descargas.
