# Experimento de recalibración del relieve (diciembre de 2026)

**Estado:** APLICADO el 15-12-2026 a petición expresa del usuario («Adelante con la implementación total»), con la configuración «elegida»: Cw del NE ×0,1, Cw del E ×0,5 y τf = 2500 s en WNW–N. Sigue siendo HIPÓTESIS con apoyo independiente débil a moderado. Detalle de la aplicación al final de este documento.

## Pregunta

¿Ordena mejor el modelo de relieve (Smith y Barstad) los rumbos que dejan nieve si se hacen dos cambios?
1. Rebajar la humedad (Cw) de los sectores NE (45°) y E (90°). Por la interpolación entre sectores, el factor afecta también a 22,5°, 67,5° y 112,5°.
2. Alargar el tiempo de caída de los hidrometeoros (τf) con flujos de WNW a N. La nieve fría cae a ~1 m/s y deriva a sotavento de la divisoria (derrame o *spillover*). Hoy el modelo usa τc = τf = 1000 s en todas las direcciones.

Viene de las discrepancias medidas en `docs/SABER-LOCAL-PIRINEO.md`:
- el modelo sobrevalora el NE en Núria y el E en Malniu;
- el modelo pone a 0 el NW en Malniu, que sí recibe nieve.

El informe de calibración aportado por el usuario el 15-12-2026 proponía lo mismo para otro modelo.

## Método

- **Script:** `scripts/experimento_recalibracion_relieve.py`. Resultado completo en `docs/datos/experimentos/recalibracion-relieve-2026-12.json`.
- **Relieve:** Copernicus GLO-90 (AWS Open Data), muestreado a 0,01°. El script reproduce el modelo actual en los cuatro puntos de ajuste con una diferencia máxima de 0,06 mm/h.
- **Rejilla de prueba:**
  - factor de Cw del NE: 1; 0,75; 0,5; 0,35; 0,25; 0,15; 0,1; 0,05 y 0,02;
  - factor de Cw del E: 1; 0,75; 0,5; 0,35; 0,25 y 0,15;
  - τf de 1000 a 3500 s en 292,5°, 315°, 337,5° y 0°.
- **Ajuste:** eficiencia de nieve por rumbo en las cuatro estaciones de Meteocat (XEMA) del dominio: Malniu, Cadí Nord, Núria y Ulldeter (bloque `empirico`, 2009–2026, de noviembre a abril).
  - **Métrica:** Spearman entre la eficiencia medida y el forzamiento del modelo en los 10 rumbos. Mide el orden, no cantidades.
- **Validación espacial:** se deja fuera una estación cada vez (LOSO); la combinación se elige con las otras tres. Se limita τf a 2500 s como tope físico (copos a ~1 m/s desde ~2,5 km sobre la cresta).
- **Control independiente, no usado en el ajuste:** precipitación diaria de Météo-France (QUOT RR, departamentos 09 y 66) en 14 estaciones situadas a menos de 3 km de un punto del modelo y con al menos 2200 días de datos. Se usa el mismo rumbo a 700 hPa del sondeo de Barcelona, de noviembre a abril, 2009–2024.

## Resultado

| Configuración | Cw NE | Cw E | τf N–NW | Media XEMA | Media Météo-France | Météo-France mejoran / empeoran (±0,05) |
|---|---|---|---|---|---|---|
| Actual | ×1 | ×1 | 1000 s | 0,76 | −0,07 | — |
| Prudente (la más cercana a la actual a ≤0,02 del óptimo XEMA) | ×0,75 | ×0,5 | 2000 s | 0,89 | 0,01 | 9 / 1 |
| **Elegida con tope físico** | ×0,1 | ×0,5 | 2500 s | **0,91** | **0,14** | **12 / 0** |
| Óptimo sin tope (τf en el borde de la rejilla) | ×0,1 | ×0,35 | 3500 s | 0,91 | 0,15 | 12 / 1 |

**Validación dejando una estación fuera (τf ≤ 2500 s):**

| Estación fuera | Elegida con las otras tres (NE, E, τf) | ρ actual | ρ elegida |
|---|---|---|---|
| Malniu | 0,25; 0,5; 2500 | 0,72 | 0,92 |
| Cadí Nord | 0,1; 0,5; 2500 | 0,75 | 0,85 |
| Núria | 0,1; 0,5; 2500 | 0,68 | 0,89 |
| Ulldeter | 0,02; 0,35; 2500 | 0,90 | 0,94 |

La media en la estación dejada fuera pasa de 0,76 a 0,90, y las cuatro mejoran. Los cuatro ajustes eligen NE de ×0,02 a ×0,25, E de ×0,35 a ×0,5 y τf en el tope de 2500 s.

**Discrepancias claras** (criterio de `saber_local_eficiencia.contraste`):
- Desaparecen con la combinación elegida: Malniu NW (sombra del modelo, la estación recibe), Malniu E y Núria NE (realce del modelo, la estación recibe poco).
- Queda Ulldeter N: el modelo sigue realzando el N y la estación recibe poco. Puede ser viento en la cresta.

**Control de Météo-France** (ρ actual → prudente → elegida; las 14 estaciones):

| Estación | Actual | Prudente | Elegida |
|---|---|---|---|
| Ascou-Lavail | 0,09 | 0,21 | 0,39 |
| Carcanières | −0,50 | −0,44 | −0,30 |
| L'Hospitalet | 0,25 | 0,51 | 0,51 |
| Mont d'Olmes | 0,13 | 0,19 | 0,44 |
| Orlu | −0,36 | −0,28 | −0,08 |
| Savignac (Ax) | 0,30 | 0,45 | 0,56 |
| Tarascon | 0,09 | 0,29 | 0,37 |
| Verdun | 0,10 | 0,30 | 0,47 |
| Dorres | −0,11 | −0,12 | 0,10 |
| Formiguères | −0,46 | −0,44 | −0,24 |
| Latour-de-Carol | 0,16 | 0,14 | 0,14 |
| Mont-Louis | −0,24 | −0,34 | −0,20 |
| Sainte-Léocadie | 0,23 | 0,34 | 0,36 |
| Targasonne | −0,68 | −0,68 | −0,58 |

- **La mejora en Météo-France depende de la combinación.** Con la elegida mejoran 12 y no empeora ninguna. Con la prudente, que casi iguala la media de Meteocat, la media de Météo-France apenas pasa de −0,07 a 0,01. Sobre las 324 combinaciones, la correlación entre la media de Meteocat y la de Météo-France es baja (0,14 en la verificación independiente). Lo que más mejora el control es el recorte fuerte del NE.
- **Aun con la elegida, 5 de 14 siguen con ρ negativo**, y la media de 0,14 es una concordancia débil.
- Coincidencia con el informe del usuario: también proponía un recorte grande del NE y algo menor del E. Las cifras no son comparables y no se han podido verificar con los datos del repositorio.

## Lectura

- **Sostenido por los datos:** con menos humedad del NE y del E y una caída más lenta de la nieve con WNW–N, el orden de rumbos mejora en las cuatro estaciones de ajuste, también al dejar cada una fuera. El control de Météo-France lo apoya solo con el recorte fuerte del NE, y débilmente.
- **No sostenido:** el valor exacto. Hay 49 combinaciones de 324 a menos de 0,02 de la mejor media de Meteocat. El factor del NE queda entre ×0,02 y ×0,25, y τf va al tope de 2500 s (sin tope seguiría subiendo, hasta el borde de la rejilla).
- **El modelo sigue explicando mal la precipitación de los fondos y mesetas de la Cerdanya y el Capcir** (Formiguères −0,24, Mont-Louis −0,20, Targasonne −0,58). Allí manda la precipitación frontal y de otros procesos, no el realce del relieve. Ninguna de estas configuraciones lo arregla.

## Límites

- Cuatro estaciones de ajuste es una muestra pequeña. Con 10 rumbos por estación, el Spearman tiene un error típico de ~0,2–0,3: ninguna mejora por estación es significativa por sí sola; el argumento es que mejoran las cuatro.
- **La hipótesis salió de las mismas estaciones.** Los sectores que se tocan (NE, E y τf con NW–N) se eligieron por las discrepancias de estas cuatro estaciones. La validación dejando una fuera protege el valor, no la elección de qué tocar, así que 0,76 → 0,90 sobrestima la mejora fuera de muestra. El contraste real es el de Météo-France, que es débil.
- Las 14 estaciones de Météo-France no son independientes entre sí: muchas están en el mismo valle del Ariège.
- La equivalencia del script con `build_orografia_pirineo.py` (misma fórmula salvo τc/τf separados) y la linealidad en Cw las comprobó el verificador independiente; no hay test automático, porque el CI no tiene numpy.
- El rumbo es el del sondeo de Barcelona, a 150–250 km; en flujos del N puede desviarse 20–30°.
- El aumento de espesor no es nieve nueva, y la precipitación de Météo-France no es solo orográfica.
- U = 14 m/s y Nm fijos: no hay T500, número de Froude variable ni chorro. El derrame se representa solo con τf.
- No se ha comprobado el efecto en las carreteras ni en la cota.

## Contraste independiente con espesores de Météo-France (15-12-2026)

Aquí no se ajusta nada: se evalúan configuraciones fijadas antes de mirar estas estaciones. Son la actual, la prudente, la elegida y las ocho esquinas del rango candidato.

- **Script:** `scripts/contraste_independiente_relieve.py`. Resultado en `docs/datos/experimentos/contraste-nivosas-2026-12.json`.
- **Datos:** espesor de nieve diario a las 06 UTC (NEIGETOT06) de Météo-France, de noviembre a abril, de 2009 a 2026. Cinco estaciones a ≤3,6 km de un punto del modelo.
- **Asignación al rumbo:** el aumento entre las 06 UTC de un día y las del siguiente (centrado hacia las 18 UTC) se asigna al rumbo del día de llegada, que está centrado hacia las 00 UTC: 6 h de desfase. Como sensibilidad se asigna el aumento un día después (18 h de desfase).

| Estación | Actual | Prudente | Elegida |
|---|---|---|---|
| Puigmal, nivosa (2461 m) | 0,30 | 0,49 | 0,52 |
| Canigou, nivosa (2160 m) | 1,00 | 0,94 | 0,88 |
| Formiguères (1495 m) | 0,69 | 0,72 | 0,80 |
| Les Angles (2108 m, serie corta) | 0,24 | 0,40 | 0,45 |
| Font-Romeu Galinera (2144 m, serie corta) | −0,16 | −0,38 | −0,21 |
| **Media** | **0,41** | **0,43** | **0,49** |

- **Las ocho esquinas del rango** dan medias de 0,46 a 0,55. No se distinguen entre sí ni de la elegida: con cinco estaciones y un error típico de ~0,2–0,3 por estación, esa diferencia es ruido. No hay ganador.
- **Sensibilidad (aumento un día después):** las medias caen a −0,18 (actual), 0,00 (elegida) y −0,02 a 0,11 (rango). El orden entre configuraciones se mantiene: la actual es la peor y la mejora hasta la elegida es mayor (+0,19 frente a +0,07).

**Lectura: apoyo independiente de débil a moderado.**
- Con la elegida mejoran tres de cinco estaciones: Puigmal, Formiguères y Les Angles. La media pasa de 0,41 a 0,49.
- Empeora Canigou, que con el modelo actual ya ordenaba perfectamente sus rumbos (1,00 → 0,88). Empeora un poco Font-Romeu Galinera, de serie corta.

**Límites de este contraste:**
- **Independencia parcial.** El punto del modelo del Puigmal está a 3,4 km del de Núria, que es una estación de ajuste y fue de donde salió la discrepancia del NE. Les Angles, Font-Romeu Galinera y Formiguères comparten el Capcir y su entorno, así que no son cinco muestras independientes. Formiguères ya estaba en el control de precipitación; aquí se usa su espesor.
- **El sector que se recalibra es el peor muestreado.** El E tiene entre 18 días (Font-Romeu Galinera) y 61 (Puigmal); el NE, de 53 a 199. Con menos de 50 días, la eficiencia de un sector es muy ruidosa.
- **Sigue pendiente:** el rumbo de ERA5 a 700 hPa, que requiere clave del CDS. El contraste con el SMA de Andorra está en la sección siguiente.

## Contraste con el Servei Meteorològic d'Andorra (16-12-2026)

Estas estaciones no intervinieron ni en la hipótesis ni en el ajuste. No se ajusta nada: se evalúan las mismas configuraciones que con las nivosas de Météo-France.

- **Script:** `scripts/contraste_sma_andorra.py`. Resultado en `docs/datos/experimentos/contraste-sma-andorra-2026-12.json`.
- **Datos:** formulario público de climatología del SMA (www.meteo.ad, datos diarios, se cita la fuente: Servei Meteorològic Nacional d'Andorra).
  - La variable `neu` está rotulada en la web como «nieve nueva (cm)», pero sus valores son el espesor total en metros (Ransol pasó de 0,23 a 0,49 durante Gloria). Se trata como espesor, con el mismo método que XEMA.
  - El espesor solo cubre 2018-19 a 2023-24 (4 a 6 temporadas); la precipitación es más larga.
  - El SMA declara su base de datos en revisión.
- **Estaciones:** 13, a ≤3,6 km de un punto del modelo. Con espesor útil, 8; con precipitación, 11.

| Red | Actual (noviembre) | Prudente | Elegida (aplicada) | Esquinas del rango |
|---|---|---|---|---|
| SMA, espesor (8) | 0,53 | 0,63 | 0,64 | 0,64–0,65 |
| SMA, precipitación (11) | 0,20 | 0,17 | 0,24 | 0,23–0,25 |

**Espesor, por estación (actual → elegida):**
- Mejoran seis: Ransol 0,52 → 0,66, Bony de les Neres 0,48 → 0,78, Sorteny 0,70 → 0,77, Coll d'Ordino 0,19 → 0,55, Grau Roig 0,57 → 0,70 y La Solana 0,66 → 0,71.
- Empeoran dos: Engolasters 0,34 → 0,24 y Tossa d'Espiolets 0,80 → 0,73.

**Precipitación:**
- Mejoran las estaciones altas y de collado: Envalira 0,47 → 0,75, Les Salines 0,47 → 0,76 y Grau Roig 0,17 → 0,39.
- Empeoran las de fondo de valle: La Comella 0,77 → 0,62, Engolasters 0,43 → 0,12, La Margineda 0,65 → 0,57 y FEDA 0,63 → 0,33.
- Las cumbres con pluviómetro (Sorteny, Tossa d'Espiolets, Ransol, Bony de les Neres) siguen con ρ negativo. Probablemente es subcaptación de la nieve: Sorteny marca 0 mm durante Gloria mientras su espesor sube casi 90 cm.

**Lectura:**
- En espesor, el apoyo independiente es moderado: es la red de espesor más numerosa (8 estaciones) y su mejora media (+0,11) es la mayor entre los controles de espesor. Pero no distingue el recorte del NE: la prudente (0,63) y la elegida (0,64) quedan casi igual. Además, Bony de les Neres y Coll d'Ordino comparten el punto de Encamp, así que son 7 vectores del modelo, no 8.
- En precipitación es mixto. El cambio ayuda arriba y perjudica en los fondos de Andorra, donde el punto del modelo puede estar a cientos de metros de altitud de la estación.
- La prudente empeora la precipitación: otra vez, el apoyo viene del recorte fuerte del NE.

**Límites:**
- Varias estaciones comparten punto del modelo (Encamp, Escaldes, Andorra la Vella), así que no son independientes.
- Las series de espesor son cortas.
- La interpretación de `neu` como espesor es un SUPUESTO razonado, no documentado por el SMA.

## Contraste con el rumbo de ERA5 a 700 hPa (preparado, pendiente de ejecutar)

Todos los contrastes usan el rumbo del sondeo de Barcelona, a 150–250 km. Para comprobar que no dependen de él:
- `scripts/era5_700_sondeo.py` pide al CDS u y v a 700 hPa (00 y 12 UTC, noviembre–abril 2009-10 a 2025-26, caja del Pirineo oriental) y escribe la media vectorial de la caja con el formato del sondeo.
- El workflow manual `.github/workflows/era5-700-sondeo.yml` lo ejecuta con el secreto `CDSAPI_KEY` (y la licencia de ERA5 aceptada en el CDS). Publica la serie como artefacto y en la rama `datos/era5-700`, nunca en main.
- `scripts/contrastes_por_rumbo.py` repite los cinco contrastes (XEMA, espesor y precipitación de Météo-France, espesor y precipitación del SMA) con cualquier serie de rumbo. Con el sondeo de Barcelona reproduce las cifras publicadas:

| Red | Actual | Elegida |
|---|---|---|
| XEMA | 0,76 | 0,91 |
| Espesor Météo-France | 0,41 | 0,49 |
| Precipitación Météo-France | −0,07 | 0,14 |
| Espesor SMA | 0,53 | 0,64 |
| Precipitación SMA | 0,20 | 0,24 |

La API de Open-Meteo no sirve para esto: su archivo histórico devuelve vacío el viento a 700 hPa.

## Siguiente paso propuesto (requiere aprobación)

1. No fijar todavía una cifra. Rango candidato: Cw del NE ×0,1–0,25, Cw del E ×0,35–0,5 y τf de 2000–2500 s con WNW–N.
2. Contraste con nivosas de Météo-France: hecho (sección anterior), con apoyo de débil a moderado. SMA de Andorra: hecho (apoyo moderado en espesor, mixto en precipitación). Rumbo de ERA5: preparado; falta ejecutar el workflow con la clave del CDS.
3. Si el rango se sostiene, regenerar `src/pirineo_orografia.json` en un PR aparte y comprobar carreteras (Envalira, Puymorens, Toses), selftest y `scripts/saber_local_eficiencia.py --solo-contraste`.
4. Seguir el cambio en los episodios del invierno 2026–27 antes de darlo por bueno.

## Aplicación al relieve operativo (15-12-2026)

**Por qué la «elegida» y no otra del rango.** Es la que se fijó antes del contraste independiente. Elegir ahora la mejor esquina con las nivosas de Météo-France sería ajustar con el control y se perdería su independencia.

**Cómo se aplicó** (`scripts/aplica_recalibracion_relieve.py`). Solo cambian `p_oro_mmh` y `p_oro_residual_mmh` de los 131 puntos y las 475 muestras de carretera, y los metadatos del modelo (`modelo.calibracion`, `tau_c_s`, `tau_f_s`, `humedad_por_sector`). CPI, ascenso, abrigo, barreras y carreteras no se rehacen.
- **Donde solo cambia Cw** (22,5° a 112,5°): el valor antiguo se multiplica por Cw nuevo / Cw antiguo. Es exacto, porque el campo es lineal en Cw.
- **Donde cambia τf** (292,5°, 315°, 337,5° y 0°): se suma la diferencia entre Smith y Barstad con τf nuevo y con τf antiguo. Se calcula en el mismo tipo de relieve de cada campo: GLO-90 para el completo; GLO-30 menos la orografía del ECMWF guardada en el JSON para el residual.
- **Generadores actualizados con los mismos parámetros:** `build_orografia_pirineo.py` (SECTOR_MOIST, `tau_f()`) y `build_relieve_residual.py`, para que una regeneración futura dé el mismo modelo.

**Comprobación.** Tras aplicar, el contraste del bloque `empirico` (`scripts/saber_local_eficiencia.py --solo-contraste`) reproduce la predicción del experimento:

| Estación | ρ antes | ρ después |
|---|---|---|
| Malniu | 0,72 | 0,93 |
| Cadí Nord | 0,75 | 0,85 |
| Núria | 0,68 | 0,89 |
| Ulldeter | 0,90 | 0,95 |

Desaparecen tres de las cuatro discrepancias claras. Queda la de Ulldeter con N: el modelo da 2,35 mm/h y la eficiencia medida es 0,49.

**Efecto en puntos** (mm/h a U = 14 m/s, relieve completo):
- Derrame nuevo a sotavento con NW: Malniu (Puigpedrós) 0 → 0,74; Porté 0,03 → 1,06; Formiguères 0,32 → 1,09; Font-Romeu 0 → 0,45.
- Con NNW: Font-Romeu 0,39 → 1,41 y Mont-Louis 0,06 → 1,11.
- Puigcerdà recibe por primera vez algo con N (0 → 0,29).
- Barlovento con N: baja, porque parte de la nieve cae más lejos (Porté 3,96 → 2,96; Formiguères 3,50 → 2,50).
- NE: casi desaparece (Núria 3,74 → 0,37; Formiguères 2,68 → 0,27).
- E: se reduce a la mitad (Ulldeter 6,87 → 3,44).
- El SE no cambia.

**Efecto en carreteras** (máximo del realce residual, el que usa la previsión, en mm/h):

| Carretera | N | NNW | NW | NE | E | SE |
|---|---|---|---|---|---|---|
| CG-2 Envalira | 1,8 → 1,1 | 1,2 → 0,8 | 0,3 → 0,6 | 1,4 → 0,1 | 0,0 → 0,0 | 3,1 → 3,1 |
| RN20 Puymorens | 1,7 → 0,9 | 1,1 → 0,8 | 0,8 → 0,6 | 0,4 → 0,0 | 0,5 → 0,2 | 2,1 → 2,1 |
| N-260 Toses | 0,9 → 0,5 | 1,1 → 0,4 | 1,5 → 0,5 | 0,5 → 0,1 | 0,6 → 0,3 | 2,5 → 2,5 |
| D118 Capcir | 1,2 → 0,6 | 1,0 → 0,5 | 0,4 → 0,5 | 0,5 → 0,1 | 3,3 → 1,7 | 2,4 → 2,4 |

**Límite nuevo.** En el realce residual, el que usa la previsión de carretera, el τf largo reparte la nieve a sotavento y rebaja los máximos de N–NW en los puertos. La validación se hizo con el relieve completo, no con el residual: este efecto no está validado por separado. Hay que seguirlo en los episodios de norte del invierno 2026–27. Revertir es volver a los parámetros de `PREV_MOIST` y `PREV_TAU_F` del script de aplicación, o al JSON del commit anterior.
