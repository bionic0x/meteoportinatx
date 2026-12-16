# ASI-01: campos atmosféricos 2D y perfiles 3D (base de la v0.7 «Atmospheric Spatial Intelligence»)

**16-12-2026.** ASI 0.3 alimenta la consola de forma opcional. [Resolución y criterios actuales](PIRINEO-V2-INTEGRACION.md).

**Estado histórico (30-11-2026):** generador implementado y probado con datos sintéticos (`scripts/atmos_fields.py`). La
primera ejecución real se lanza con `atmos-fields.yml` en GitHub Actions. Este entorno tiene agotada la cuota
diaria gratuita de Open-Meteo (OBSERVADO a las 15:40 UTC). No se publica.

## 1. Qué produce (un JSON, un modelo y una emisión declarados)

| Bloque | Malla | Variables | Uso en el laboratorio |
|---|---|---|---|
| `meso` | 13 × 23 puntos, 0,04° (≈ 4 km), dominio publicado con margen | Cota del modelo; T, Td y **Tw** a 2 m; viento y racha a 10 m; precipitación; nieve; isocero | Relieve, mapa de Tw y nieve, flechas de viento |
| `sinoptica` | 11 × 17 puntos, 0,5° (40–45 N, 3 W–5 E) | T, HR, viento y geopotencial en 850 hPa; presión a nivel del mar; **θe (850)**, **\|∇θe\|** (K/100 km), **TFP** y **zona frontal** | Animación de frentes y contexto sinóptico |
| `perfiles` | 13 puntos del corte Andorra → Cerdanya, 10 niveles (1000–500 hPa) | T, HR, viento y altura geopotencial | Corte vertical y atmósfera 3D |

Cada 3 h hasta 48 h (configurable). Un valor ausente es `null`, nunca 0.

## 2. Método y límites

- **Tw** psicrométrica con la presión estándar de la **cota del modelo** en cada nodo. Open-Meteo devuelve su
  propia cota de terreno (DEM de 90 m, reducido a la rejilla). No es la cota de una estación.
- **Zona frontal** (v0.2) = |∇θe| ≥ 3 K/100 km, TFP ≥ 0 **y** máximo local de |∇θe| en la dirección del
  gradiente (Renard y Clarke, 1965; Hewson, 1998). Es un umbral **propuesto, sin calibrar** y un diagnóstico
  objetivo, no un análisis frontal oficial. La malla de 0,5° suaviza los frentes estrechos.
  - La v0.1 marcaba toda la banda de gradiente: el 30-11 salían 19–33 celdas por hora sobre la Península,
    demasiado permisivo.
  - Donde el terreno del modelo supera **1300 m**, 850 hPa queda bajo el terreno o muy cerca, y el valor es
    extrapolado. Esas celdas son «sin dato» y nunca zona frontal (`bajo_terreno_850`).
- La cota de cada nodo de la rejilla de mesoescala es la de Open-Meteo en ese punto exacto (DEM de 90 m), **no**
  la media de la celda: el relieve sale ruidoso a 4 km. Para el relieve fino está GEO-06.
- ICON-EU no tiene los niveles de 750, 650 y 550 hPa: el corte usa solo los niveles con dato en todas las
  columnas.
- Un modelo por ejecución (`--modelo`); el JSON lo declara. Comparar modelos supone ejecutarlo para cada uno.
- Coste: unas 600 llamadas a Open-Meteo por ejecución (los puntos cuentan como llamadas). Por eso es manual y no
  periódico.
