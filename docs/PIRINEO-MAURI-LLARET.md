# Serra de Mauri y Mont Llaret: puntos de control del cierre oeste del Capcir (EXPERIMENTAL)

Se añaden a `pirineo.POIS` (tipo «cima», zona Capcir, vertiente norte) y a `src/pirineo_orografia.json` con la misma estructura que el resto de puntos (realce orográfico Smith–Barstad por 16 rumbos, ascenso forzado, CPI y TPI).

## Qué es SUPUESTO
- **Coordenadas**: no están en el repo ni en ninguna fuente toponímica contrastada. Se ubicaron buscando en el DEM Copernicus GLO-30 (`lab/terrain`) los máximos locales cercanos a las cotas citadas (2412 y 2376 m): Mauri 42,6259 N 2,0215 E (DEM 2408 m) y Llaret 42,6643 N 2,0462 E (DEM 2367 m). Coincide la altitud, no hay confirmación del nombre. Si se facilitan las coordenadas reales, se sustituyen y se regeneran.
- **Altitudes de referencia**: 2412 y 2376 m, tomadas de la descripción del usuario, sin contrastar.
- **Relieve de los dos puntos**: calculado con el DEM GLO-30 promediado a ~1 km, no con el GLO-90 de la API del resto de puntos. En cuatro puntos de control ya existentes la correlación de `p_oro_mmh` entre ambos DEM es 1,00 y la media difiere ≤2 %, pero el TPI sale ~15 % menor. El resto del JSON no se regeneró (no existe el `dem_full.npz` original).

## Lo que dice la geometría (OBSERVADO en el DEM; es geometría, no precipitación)
- Con el DEM de 0,004° las cimas quedan en 2388 m (Mauri) y 2346 m (Llaret), unos 25–30 m bajo las cotas citadas, como es de esperar al remuestrear.
- Mauri queda a 2,5 km al oeste (274°) del punto de Formiguères del prototipo y Llaret a 4,5 km al norte (354°). Respecto al pueblo de Formiguères de `POIS` (2,1036 E) Mauri queda ~6,6 km al oeste.
- TPI (relieve sobre el entorno): Mauri +190 m a 1 km y +482 m a 10 km; Llaret +144 m y +587 m. Son cimas aisladas respecto a su entorno, no collados.
- Mauri: abrigo (Sx 1–5 km ≥3°, HIPÓTESIS) del WSW al W; barrera ≥200 m a barlovento a 5–25 km en SW, WSW y W. No dispara el indicador compuesto de embudo + pared (umbrales HIPÓTESIS).
- Llaret: sin abrigo marcado ni embudo + pared en ningún sector; barrera a barlovento ≥250 m en SW–WSW.
- Realce de Smith–Barstad (mm/h forzados, comparables solo entre rumbos y puntos, sin calibrar): Mauri y Llaret tienen máximos de 3,8–4,7 mm/h para flujos entre el N y el NE (3,8–4,3 mm/h en el ENE de Llaret) y ≈0 para flujos del SE al SSW. Hay que leer esto como patrón del modelo lineal, no como precipitación prevista.

## Lo que NO se afirma
- Que esos picos «canalicen» o «concentren» la nieve del Capcir: no hay estación ni observación de precipitación en la zona. La hipótesis de la estación (valles que convergen hacia una pared) queda sin contrastar; el análisis de relieve la respalda solo parcialmente (ver el informe del prototipo).
- No se han añadido a F3: el ensemble de 25 km los pondría en la misma celda que Formiguères, Les Angles y Font-Romeu y no aportaría información distinta.
- Nada de esto es aviso oficial ni sustituye a AEMET, Meteocat, SMA o Météo-France.
