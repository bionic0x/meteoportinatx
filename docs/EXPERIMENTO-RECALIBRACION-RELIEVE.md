# Experimento de recalibración del relieve (diciembre de 2026)

**Estado:** EXPERIMENTAL. No modifica `src/pirineo_orografia.json` ni ningún peso que use el motor. Para aplicarlo hace falta regenerar el relieve y una aprobación expresa.

## Pregunta

¿Ordena mejor el modelo de relieve (Smith y Barstad) los rumbos que dejan nieve si se hacen dos cambios?
1. Rebajar la humedad (Cw) de los sectores NE (45°) y E (90°).
2. Alargar el tiempo de caída de los hidrometeoros (τf) con flujos de WNW a N. La nieve fría cae a ~1 m/s y deriva a sotavento de la divisoria (derrame o *spillover*). Hoy el modelo usa τc = τf = 1000 s en todas las direcciones.

Viene de las discrepancias medidas en `docs/SABER-LOCAL-PIRINEO.md`:
- el modelo sobrevalora el NE en Núria y el E en Malniu;
- el modelo pone a 0 el NW en Malniu, que sí recibe nieve.

El informe de calibración aportado por el usuario el 15-12-2026 proponía lo mismo para otro modelo.

## Método

- **Script:** `scripts/experimento_recalibracion_relieve.py`. Resultado completo en `docs/datos/experimentos/recalibracion-relieve-2026-12.json`.
- **Relieve:** Copernicus GLO-90 (AWS Open Data), muestreado a 0,01°. El script reproduce el modelo actual en los cuatro puntos de ajuste con una diferencia máxima de 0,06 mm/h.
- **Rejilla de prueba:**
  - factor de Cw del NE: 1; 0,75; 0,5; 0,35; 0,25; 0,15 y 0,1;
  - factor de Cw del E: 1; 0,75; 0,5; 0,35; 0,25 y 0,15;
  - τf de 1000 a 3500 s en 292,5°, 315°, 337,5° y 0°.
- **Ajuste:** eficiencia de nieve por rumbo en las cuatro estaciones de Meteocat (XEMA) del dominio: Malniu, Cadí Nord, Núria y Ulldeter (bloque `empirico`, 2009–2026, de noviembre a abril).
  - **Métrica:** Spearman entre la eficiencia medida y el forzamiento del modelo en los 10 rumbos. Mide el orden, no cantidades.
- **Validación espacial:** se deja fuera una estación cada vez (LOSO); la combinación se elige con las otras tres. Se limita τf a 2500 s como tope físico (copos a ~1 m/s desde ~2,5 km sobre la cresta).
- **Control independiente, no usado en el ajuste:** precipitación diaria de Météo-France (QUOT RR, departamentos 09 y 66) en 14 estaciones situadas a menos de 3 km de un punto del modelo. Se usa el mismo rumbo a 700 hPa del sondeo de Barcelona, de noviembre a abril, 2009–2024.

## Resultado

| Configuración | Cw NE | Cw E | τf N–NW | Media XEMA | Media Météo-France | Météo-France mejoran / empeoran (±0,05) |
|---|---|---|---|---|---|---|
| Actual | ×1 | ×1 | 1000 s | 0,76 | −0,07 | — |
| Prudente (la más cercana a la actual dentro de 0,02 del óptimo) | ×0,75 | ×0,5 | 2000 s | 0,89 | 0,01 | 9 / 1 |
| **Elegida con tope físico** | ×0,1 | ×0,5 | 2500 s | **0,91** | **0,14** | **12 / 0** |
| Óptimo sin tope | ×0,1 | ×0,35 | 3500 s | 0,91 | 0,15 | 12 / 1 |

**Validación dejando una estación fuera (τf ≤ 2500 s):**

| Estación fuera | Elegida con las otras tres (NE, E, τf) | ρ actual | ρ elegida |
|---|---|---|---|
| Malniu | 0,25; 0,5; 2500 | 0,72 | 0,92 |
| Cadí Nord | 0,1; 0,5; 2500 | 0,75 | 0,85 |
| Núria | 0,1; 0,5; 2500 | 0,68 | 0,89 |
| Ulldeter | 0,1; 0,5; 2500 | 0,90 | 0,95 |

La media en la estación dejada fuera pasa de 0,76 a 0,90, y las cuatro mejoran. La combinación elegida es casi la misma en los cuatro ajustes.

**Discrepancias claras** (criterio de `saber_local_eficiencia.contraste`):
- Desaparecen con la combinación elegida: Malniu NW (sombra del modelo, la estación recibe), Malniu E y Núria NE (realce del modelo, la estación recibe poco).
- Queda Ulldeter N: el modelo sigue realzando el N y la estación recibe poco. Puede ser viento en la cresta.

**Control de Météo-France** (ρ actual → elegida):

| Estación | ρ actual | ρ elegida |
|---|---|---|
| L'Hospitalet | 0,25 | 0,51 |
| Mont d'Olmes | 0,13 | 0,44 |
| Verdun | 0,10 | 0,47 |
| Ascou-Lavail | 0,09 | 0,39 |
| Formiguères | −0,46 | −0,24 |
| Orlu | −0,36 | −0,08 |
| Dorres | −0,11 | 0,10 |
| Latour-de-Carol | 0,16 | 0,14 |
| Mont-Louis | −0,24 | −0,20 |

- Ninguna empeora.
- La mejora más clara es en el Ariège.
- Coincidencia con el informe del usuario: también proponía un recorte grande del NE (−93 %) y algo menor del E (−81 %). Las cifras no son comparables, porque los modelos son distintos.

## Lectura

- **Sostenido por los datos:** con menos humedad del NE y del E y una caída más lenta de la nieve con WNW–N, el orden de rumbos mejora en las cuatro estaciones de ajuste. También mejora, sin haberse usado para ajustar, en la precipitación de 12 de 14 estaciones de Météo-France.
- **No sostenido:** el valor exacto. Hay 33 combinaciones de 252 a menos de 0,02 de la mejor media XEMA; el factor del NE y τf están mal identificados más allá de ×0,25 y de 2000 s.
- **El modelo sigue explicando mal la precipitación de los fondos y mesetas de la Cerdanya y el Capcir** (Formiguères −0,24, Mont-Louis −0,20, Targasonne −0,58). Allí manda la precipitación frontal y de otros procesos, no el realce del relieve. Ninguna de estas configuraciones lo arregla.

## Límites

- Cuatro estaciones de ajuste es una muestra pequeña.
- El rumbo es el del sondeo de Barcelona, a 150–250 km; en flujos del N puede desviarse 20–30°.
- El aumento de espesor no es nieve nueva, y la precipitación de Météo-France no es solo orográfica.
- U = 14 m/s y Nm fijos: no hay T500, número de Froude variable ni chorro. El derrame se representa solo con τf.
- No se ha comprobado el efecto en las carreteras ni en la cota.

## Siguiente paso propuesto (requiere aprobación)

1. Regenerar `src/pirineo_orografia.json` con Cw NE ×0,1, Cw E ×0,5 y τf = 2500 s en WNW–N, en un PR aparte.
2. Comprobar el cambio en las carreteras (Envalira, Puymorens, Toses) y en el selftest.
3. Volver a ejecutar `scripts/saber_local_eficiencia.py --solo-contraste`.
4. Seguir el cambio en los episodios del invierno 2026–27 antes de darlo por bueno.
