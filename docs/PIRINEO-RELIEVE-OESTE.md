# Relieve del Pirineo central (oeste) · fichas en un dominio aparte

**Estado:** EXPERIMENTAL. Es HIPÓTESIS sin calibrar con observaciones del oeste, y los resultados de SEPI no se extienden a estos puntos.
**Fecha:** 17/12/2026.
**Script:** `scripts/build_orografia_oeste.py`.

## Qué resuelve

`src/pirineo_orografia.json` cubre 42,15–43,05 N × 1,15–2,65 E. Las seis áreas de esquí que se añadieron al motor el 16/12/2026 no tenían ficha de relieve. Baqueira, Cerler, Boí Taüll y Espot quedan al oeste de 1,15° E. Port Ainé y Tavascan están dentro, pero en el borde. Por eso su cota efectiva salía UNKNOWN.

Ahora cada una tiene ficha completa, en el punto de `POIS` y en su área `est_*`:

- realce de relieve de Smith y Barstad (`p_oro_mmh`);
- ascenso, `cpi` y `tpi_m`;
- realce sobre el relieve que el modelo no resuelve (`p_oro_residual_mmh`);
- barrera entre el punto y los nodos del ensemble (`barrera_nodos`);
- abrigo por rumbo (`abrigo_grados`, `barrera_m`).

## Método

Decisión del titular: **no tocar el dominio oriental**. Los valores de las 137 fichas que ya había son idénticos byte a byte; solo se añaden 12 fichas y el bloque `relieve_oeste`.

- **Dominio aparte:** 42,15–43,05 N × −0,60–2,65 E, a 0,01°. Incluye el dominio oriental entero y deja ≥0,9° (unos 75 km) de relieve a barlovento al oeste de Cerler.
- **Mismo método y parámetros** que `build_orografia_pirineo.py`:
  - U = 14 m/s, Cw y Hw por sector, τf por dirección, con la recalibración de diciembre de 2026;
  - ascenso, CPI y TPI con las mismas funciones (el script las importa).
- **Relieve residual y barrera hacia los nodos:** las funciones de `build_relieve_residual.py`, con GLO-30 promediado a 0,01° y la superficie del ECMWF IFS ENS 0,25° de la API de ensemble de Open-Meteo. Los 42 nodos nuevos se guardan en `relieve_oeste.orografia_modelo_nodos_m`.
- **Abrigo:** variante V3 de `build_abrigo_extra.py`, con GLO-30 en UTM 31N a 30 m, 20 km y paso de 90 m. Si falta algún rumbo, el campo no se escribe (UNKNOWN, nunca 0).
- **DEM:** Copernicus GLO-90 y GLO-30 (AWS Open Data, mismas teselas que `scripts/fetch_dem_pirineo.py`), fuera del repositorio. La tabla oriental usó GLO-90 a través de la API de elevación de Open-Meteo. Aquí se muestrea bilinealmente de las teselas, así que la equivalencia se ha medido, no supuesto (abajo).
- **Perfil vertical:** el relieve del oeste se combina con el perfil de su zona (`PERFIL_ZONA`: `aran` o `pallars`), nunca con el de la Cerdanya ni el del Ariège. Sin ese perfil, el diagnóstico es UNKNOWN.
- **Marca:** las fichas llevan `"dominio_relieve": "oeste"`. Cuatro scripts del dominio oriental no las recalculan ni las borran:
  - `build_orografia_pirineo.py` las conserva al regenerar;
  - `build_relieve_residual.py`, `build_abrigo_sector.py` y `aplica_recalibracion_relieve.py` se las saltan.

## Controles (medidos)

| Control | Resultado |
|---|---|
| Muestreo del DEM. Dominio oriental recalculado con este script frente a los 40 puntos publicados | `p_oro`: correlación ≥0,994 y error medio ≤0,022 mm/h. Ascenso: error medio ~0,015 m/s. CPI: hasta 1,7 de diferencia. TPI: hasta 42 m. |
| Orografía del ECMWF en los 48 nodos comunes | diferencia máxima de 0 m |
| Solape. Los 40 puntos orientales recalculados en el dominio oeste | `p_oro`: correlación mediana 0,993 (mínima 0,917, en Arcalís) y error medio mediano de 0,069 mm/h. Residual: error medio mediano de 0,026 mm/h. |
| Abrigo V3 en puntos publicados | error medio de 0,2–0,9° (Envalira y Pas de la Casa 0,21°; Arcalís 0,93°) |
| Estabilidad. Fichas del oeste con el dominio hasta 1,95 E frente al dominio hasta 2,65 E | máximos de `p_oro` iguales a ±0,01 mm/h |

El CPI es la variable más sensible al DEM, pero en las áreas de esquí no se usa para la cubeta (`cubeta_calibrable` es falso).

## Hallazgo sobre la tabla oriental (no corregido)

En el solape, las diferencias mayores son las de Arcalís, Pal Arinsal y La Massana, y se concentran en flujos de 225° a 315° (WSW a NW). Ahí el dominio oeste da entre 0,6 y 1,2 mm/h menos que la tabla publicada. Lo más probable es que el borde oeste de la tabla oriental (1,15° E) recorte el relieve del Pallars a barlovento: en su dominio, el modelo lineal no ve la sombra pluviométrica que produce ese relieve.

Por eso es probable que la tabla oriental **sobrestime el realce de relieve en el oeste de Andorra con viento del oeste**. No se ha corregido, porque el titular decidió no tocar el oriente. Para corregirlo hay que regenerar la tabla con un dominio que llegue más al oeste. Eso cambia valores ya contrastados en `docs/EXPERIMENTO-RECALIBRACION-RELIEVE.md`, así que es una decisión aparte.

## Fichas nuevas

Realce máximo de `p_oro` y su rumbo de procedencia, abrigo máximo, CPI y TPI:

| Área | `p_oro` máx. (mm/h) | Rumbo | Abrigo máx. | CPI | TPI (m) |
|---|---|---|---|---|---|
| Baqueira Beret | 2.96 | 0° | 21.6° | 5.48 | -260 |
| Cerler | 4.29 | 202.5° | 18.5° | 5.29 | -227 |
| Boí Taüll | 6.27 | 157.5° | 22.3° | 0.63 | -40 |
| Espot | 3.49 | 180° | 21.8° | 4.4 | -234 |
| Port Ainé | 4.24 | 225° | 26.2° | 0.87 | -3 |
| Tavascan | 3.25 | 0° | 35.6° | 2.54 | -191 |

Boí Taüll da el realce más alto entre los puntos de esquí (6,27 mm/h con flujo del SSE); el máximo oriental de estaciones es el de La Molina, con 4,78. En toda la tabla lo superan algunas cimas orientales, como el Pic de l'Infern (7,5). Un punto de esquí con este realce queda fuera de lo que se contrastó en la recalibración. El motor limita el realce aplicado (`REALCE_MAX`), pero el valor debe leerse como HIPÓTESIS.

## Reproducir

```bash
SEPI_DATA=/ruta/fuera/del/repo python3 scripts/build_orografia_oeste.py --control     # mide el muestreo del DEM
SEPI_DATA=/ruta/fuera/del/repo python3 scripts/build_orografia_oeste.py --out oeste.json
SEPI_DATA=/ruta/fuera/del/repo python3 scripts/build_orografia_oeste.py --aplicar oeste.json
```

Requisitos fuera del CI:

- numpy, scipy y rasterio;
- las teselas GLO-90 y GLO-30 N42 y N43 × W001–E002 en `$SEPI_DATA/terrain/copernicus-glo90` y `copernicus-glo30`.

`--aplicar` solo añade o sustituye fichas marcadas como del oeste, y se niega a sobrescribir una ficha oriental.
