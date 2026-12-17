# Propuesta: serie propia para Ax 3 Domaines, Ascou, Mijanès y Camurac

**Actualización.** Se implementó la opción A. [Contrato y límites](PIRINEO-V2-INTEGRACION.md). El resto recoge la propuesta original. Fecha: 16-12-2026. El borrador lo preparó un especialista
geoespacial en modo de solo lectura. Las afirmaciones que sostienen la conclusión se comprobaron después en el código.

## 0. Problema

Cuatro áreas de esquí de la tabla de relieve aparecen «sin punto» en la pestaña Nieve y esquí: no tienen nieve ni racha
del modelo. Están al norte del recuadro del motor.

| Área | Lat | Lon | Base / techo (m) | Zona | Fuente en la tabla (`src/pirineo_orografia.json`) |
|---|---|---|---|---|---|
| Ax 3 Domaines | 42,7008 | 1,8139 | 1400 / 2400 | Ariège | Wikipedia / skiinfo |
| Ascou-Pailhères | 42,7289 | 1,9569 | 1500 / 2060 | Ariège | alti-mag; punto de la D613, aproximado |
| Mijanès-Donezan | 42,7279 | 2,0164 | 1530 / 2000 | Donezan / Pays de Sault | alti-mag; punto de la D25, aproximado |
| Camurac | 42,7986 | 1,9155 | 1219 / 1800 | Donezan / Pays de Sault | alti-mag; la base es la altitud del pueblo |

Que estos valores sean exactos es SUPUESTO: la tabla marca como aproximados los de Ascou, Mijanès y Camurac. La
altitud del DEM en cada punto es UNKNOWN, porque no se ha descargado.

## 1. Hechos comprobados

- `BOX` cubre de 42,28 a 42,68 N y de 1,40 a 2,22 E (`src/pirineo.py:55`). El DEM usa teselas de zoom 11. El borde
  norte cae en la fila y = 755, y la fila 754 llega hasta 42,8115 N.
- La firma de la caché del DEM solo cubre `POIS` (`src/pirineo.py:1266`). Si se cambia `BOX` sin tocar `POIS`, el ciclo
  sigue usando el DEM viejo.
- Un punto sin altitud del DEM no bloquea el motor: `alt_dem` queda en null y se usa `alt_ref` (`src/pirineo.py:268`).
  Por eso sí se podría pedir el punto al modelo aunque quede fuera del recuadro, pero sin control de altitud.
- La malla de Open-Meteo no depende de `BOX`. Es fija: 8 × 16 = 128 celdas de 42,30 a 42,65 N (`src/pirineo.py:339`).
- Los avisos cubren Ariège, pero no Aude (`WARN_AREAS`, `src/pirineo.py:145`). Que Camurac esté en Aude es SUPUESTO,
  porque el repositorio no tiene fuente para ello.

## 2. Opciones

| Opción | Qué cambia | Coste estimado | A favor | En contra |
|---|---|---|---|---|
| **A. `BOX.lat_n` = 42,80** | +6 teselas DEM (de 24 a 30), malla DEM de 101 a 131 filas y +4 puntos | dem.json, unos +16,5 KB; series.json, unos +14,9 KB (3,7 KB por punto, medido en un ciclo real) | Los 4 puntos tienen altitud del DEM, control de desvío y verificación con Météo-France | Entran estaciones del Ariège en la verificación y en el ledger; la exposición de la D613 y la RN20 puede cambiar |
| **B. Mantener `BOX` y añadir 4 puntos fuera** | Solo `POIS` (+4 puntos) | series.json, unos +14,9 KB | Cambio mínimo | Sin altitud del DEM ni verificación; obliga a cambiar el test que exige «fuera del recuadro ⇒ sin punto» |
| **C. No hacer nada** | Nada | 0 | Ya es honesto y está documentado | Las 4 áreas siguen sin nieve ni racha |

**Comunes a A y B:**
- añadir 4 tuplas a `POIS`, con sufijo en los ids donde ya exista el pueblo (`camurac`, `ascou`);
- añadir «Ariège» y «Donezan / Pays de Sault» a `VERTIENTE_ZONA` con valor norte;
- regenerar la tabla de relieve con `scripts/build_orografia_pirineo.py`;
- actualizar `ORO_POI` en `src/pirineo_app.html`;
- ajustar `tests/test_pirineo_relieve.py` y `tests/test_spatial_pairing.py`;
- regenerar `SHA256SUMS.txt`.

**Fuera de alcance:** `CORTE` y `pirineo_meta.STATIONS`.

No conviene usar 42,81 como límite: queda a solo 0,0002° del borde de tesela, y `sample()` fallaría sin red de seguridad.
42,85 cuesta 12 teselas y no aporta nada para estas cuatro áreas.

## 3. Recomendación

**Opción A con `lat_n` = 42,80 y sin ampliar la malla. Esfuerzo M.** Hacerlo en dos cambios separados:

1. **Previo, esfuerzo S:** incluir `BOX`, `DEM_STEP` y `DEM_ZOOM` en la firma de la caché del DEM (riesgo P1). Así un
   cambio de recuadro no reutiliza el DEM viejo.
2. **Ampliación:** cambiar `BOX`, añadir los 4 puntos y los dos valores de vertiente, y regenerar la tabla de relieve.
   Comparar la tabla antes y después con `scripts/compare_orografia.py`: si cambia el DEM de origen, pueden moverse otros
   puntos (P1).

**Riesgos que hay que tratar:**
- **P1 · Aude sin cobertura de avisos.** La consola tiene que decir que los avisos de Camurac no están cubiertos, nunca
  «sin avisos».
- **P2 · Mapa sin datos al norte de 42,65 N.** El mapa no tendrá nieve ni racha por encima de 42,65 N. Hay que
  documentarlo o ampliar la malla en una segunda fase (176 celdas, unos +25,7 KB).
- **P2 · Cambios en la verificación y en la exposición viaria.** Hay que revisar los cambios en `verificacion_mf`, en el
  ledger y en `exposicion`.

**Plan de verificación:**
- un test que compruebe que los 4 puntos quedan dentro de `BOX`, con `alt_dem` no nulo y su desvío documentado;
- un test del borde de `src_dem`;
- pasar `METEO_REQUIRE_BROWSER=1 python src/nowcast.py selftest`;
- hacer un ciclo real: 30 teselas, nlat = 131 y 38 series, midiendo los tamaños y el tiempo de ciclo (hoy UNKNOWN);
- una captura de la consola con las 4 áreas ya sin «sin punto»;
- una verificación independiente.
