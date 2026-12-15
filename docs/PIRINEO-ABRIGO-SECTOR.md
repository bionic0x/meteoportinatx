# Abrigo del viento por rumbo de procedencia (EXPERIMENTAL)

Para 129 de los 131 puntos de `src/pirineo_orografia.json` (Capcir, Cerdanya, Andorra y zonas adyacentes) se guardan `abrigo_grados[16]` y `barrera_m[16]` por rumbo de procedencia (0°, 22,5° … 337,5°). `relieve_diag` los expone en `orografia.puntos.<id>.abrigo` con el rumbo del viento a 700 hPa de la hora actual.

## Origen y reproducción
- Fuente: `docs/datos/sepi-geo01/exposure_by_sector.csv`, variante V3 (Copernicus GLO-30 nativo, hasta 20 km a barlovento, `geo_terrain_core.directional_exposure`).
- `python3 scripts/build_abrigo_sector.py` reescribe los campos en el JSON (solo biblioteca estándar).

## Clases (HIPÓTESIS sin calibrar)
Elevación angular máxima del relieve a barlovento: ≥ 10° abrigado, < 4° expuesto, entre ambos intermedio. Los umbrales no están validados con observaciones.

## Qué NO es
- No es viento previsto ni medido: es geometría del relieve. Un punto «abrigado» puede tener viento fuerte por canalización o por otra dirección.
- Sin dato es UNKNOWN, nunca «expuesto» ni cero. **Serra de Mauri y Mont Llaret quedan UNKNOWN**: no están en GEO-01 (el abrigo ≥3° de `PIRINEO-MAURI-LLARET.md` es otro cálculo, Sx a 1–5 km).
- Los puntos del DEM usan 20 km con un ángulo máximo; no distingue crestas cercanas de lejanas.
- La consola (`pirineo_app.html`) aún no muestra esta línea: hoy solo está en la salida de datos (`abrigo.texto`).
- No es un aviso oficial ni sustituye a AEMET, Protección Civil, Meteocat, SMA o Météo-France.

## Ampliación 15-12-2026: cimas de remonte y carreteras
- `scripts/build_abrigo_extra.py` (numpy y rasterio, fuera del núcleo) aplica el mismo método V3 a tres cimas de OpenStreetMap (Roc de la Calma, Roc d'Aude y Tossa dels Espiolets) y a las 475 muestras de carretera. Escribe `docs/datos/sepi-geo01/exposure_extra.csv`. Control: frente a la tabla V3 publicada, en cinco puntos de GEO-01, la diferencia media es de 0,13° y la máxima de 0,84°.
- `build_abrigo_sector.py` escribe además:
  - `cimas` y `cima_de_estacion`;
  - `abrigo_grados` y `barrera_m` en cada muestra de carretera;
  - `tuneles` (Envalira y Puymorens);
  - `cubeta_candidata` en Les Angles y Formiguères.
- Lo usan `relieve_prevision.py`, F3 y F3-C: `docs/RELIEVE-PREVISION.md` y `docs/CARRETERAS-F3C.md`.
