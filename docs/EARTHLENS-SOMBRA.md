# earthlens en sombra · sondeo ERA5 de 700 hPa

**Estado: PRUEBA EN SOMBRA, sin ejecutar contra el CDS.** El titular la decidió el 16-12-2026 («prueba solo en el
sondeo»), tras descartar un overhaul general de la ingesta con `serapeum-org/earthlens`. No sustituye nada:
`scripts/era5_700_sondeo.py` y su flujo siguen siendo la vía de producción.

## 1. Por qué solo aquí

| Supuesto de la propuesta | Lo verificado | Consecuencia |
|---|---|---|
| Consolidar toda la ingesta (mar, satélite, relieve, teleconexiones) | El mar de Portinatx sale de la API marina de Open-Meteo (`src/portinatx_degen.py:1166`), no de CMEMS. El satélite llama directamente a EUMETSAT desde el motor (`:1517-1534`). Las teleconexiones y el relieve ya se descargan con la biblioteca estándar | No hay ingesta que migrar: serían fuentes nuevas o metería earthlens en el motor |
| Encaja en el proyecto | earthlens exige Python ≥ 3.11.5 y el CI prueba 3.10 y 3.11. Arrastra geopandas, pyproj, shapely, pandas, numpy 2 y pyramids-core. El motor solo usa la biblioteca estándar | Fuera de `src/` y del CI general |
| Licencia | **GPL-3.0-only** en earthlens, earthlens-core y earthlens-atmosphere 0.35.1 (PyPI). El repositorio no tiene LICENSE y `scripts/build.py` distribuye un `.pyz` | Riesgo P0 si entra en `src/` o en el paquete. P2 si se limita a CI (revisión de cumplimiento del 16-12-2026, no es asesoría legal) |
| El sondeo de 700 hPa | Ya corre aparte, en un flujo manual con Python 3.11, numpy y netCDF4 | Es el único sitio donde la prueba no cambia el motor |

## 2. Hallazgos en el código de earthlens 0.35.1

Todos leídos en el paquete instalado, no supuestos.

- **Catálogo: `u`/`v` de niveles de presión mapeados a `u100`/`v100`** (`earthlens/ecmwf/catalog/era5.yaml`,
  `reanalysis-era5-pressure-levels → u-component-of-wind: nc_variable: u100`). `u100` y `v100` son el viento a 100 m
  de altura, no a 700 hPa.
  - La petición al CDS sí es correcta (`u_component_of_wind`, `pressure_level: ['700']`).
  - El nombre `nc_variable` solo se usa al agregar (`earthlens/aggregate.py:1087`). La agregación
    `AggregationConfig(op="auto")` buscaría `u100` en un NetCDF que trae `u`.
  - **La sombra descarga sin agregar.** Conviene comunicar el fallo al proyecto earthlens.
- **La caja se ajusta a múltiplos de 0,125°** (`_create_grid`): [43,05, 1,20, 42,15, 2,60] pasa a ser
  [43,125, 1,125, 42,125, 2,625]. Si el CDS devuelve celdas de más, la media de caja cambia. Por eso la comparación
  del producto derivado se hace siempre sobre **las celdas de la vía actual**. El informe da además, de forma
  informativa, el sesgo de velocidad que habría si no se recortara.
- **Horas fijas:** en modo diario pide siempre 00, 06, 12 y 18 UTC (`_build_request`), es decir, el doble de campos
  que el sondeo (00 y 12). Se filtra al leer, pero el coste en el CDS es doble.
- **Una petición por variable:** u y v son dos trabajos del CDS, frente a uno en la vía actual.
- **Credenciales:** usa `cdsapi` con `~/.cdsapirc` o `CDSAPI_URL`/`CDSAPI_KEY`, las mismas que el flujo actual. La
  vía actual usa `ecmwf-datastores`: son clientes distintos contra el mismo almacén.

## 3. Cómo se compara

Script: `scripts/era5_700_earthlens_sombra.py`. Flujo: `.github/workflows/era5-700-earthlens-sombra.yml`, que es
manual y procesa un mes cerrado.

- Descarga el mismo mes por las dos vías.
- Lee u y v a 00 y 12 UTC.
- Aplica seis puertas: la salida es 0 solo si todas pasan.

| Puerta | Comprueba |
|---|---|
| G1 MALLA | Todas las celdas de la vía actual están en earthlens. Detecta un desplazamiento de medio paso |
| G2 TIEMPOS | Todos los instantes de la vía actual están en earthlens |
| G3 UNIDADES | Misma escala de velocidad. Detecta km/h o nudos frente a m/s |
| G4 CELDAS | Máx. \|Δu\| y \|Δv\| ≤ 0,01 m/s en las celdas e instantes comunes |
| G5 DERIVADO | Rumbo (solo con ≥ 1 m/s) y velocidad (≤ 0,011 m/s) de la media de caja, con las mismas celdas. La tolerancia de rumbo es el mayor de dos valores: 0,15° o el giro que produce un error de 0,01 m/s en u y v a esa velocidad. Informa de los instantes comparados frente a los comunes y falla si no hay ninguno |
| G6 HUECOS | earthlens no deja sin dato ninguna celda que la vía actual sí tiene, tanto si falta el valor como la celda. Un hueco no se compara como 0 |

- El informe (`informe_sombra.json`, artefacto del flujo) lleva **solo métricas** y la atribución de Copernicus
  («Contains modified Copernicus Climate Change Service information …»). No incluye datos ERA5 crudos.
- No se hace ningún commit.

**Verificado sin red:** earthlens 0.35.1 real (solo core y atmosphere), con un cliente CDS falso inyectado (`client`) que escribe NetCDF
sintéticos con la estructura de ERA5.
- Con la misma rejilla de 0,25°, las seis puertas pasan.
- Con un desplazamiento de 0,125° falla G1, como debe.
- No se ha comprobado qué rejilla devuelve el CDS real para la caja ajustada: UNKNOWN hasta la primera ejecución.

## 4. Aislamiento de la licencia

Lo comprueba `tests/test_era5_700_earthlens_sombra.py` en cada CI:

- **Dónde puede aparecer:** la palabra earthlens y el nombre del módulo de la sombra solo están permitidos en el
  script de la sombra, en `scripts/requirements-earthlens-sombra.txt`, en su flujo, en su prueba y en `docs/`. La
  prueba revisa todos los archivos versionados, no solo los `.py`, así que un `earthlens==…` en un requirements o
  un pyproject también falla. No detecta ofuscaciones deliberadas: eso queda para la revisión de código.
- **Qué se instala:** solo `earthlens-core` y `earthlens-atmosphere[ecmwf]`, con versión fija `==0.35.1`. No se
  instala el metapaquete, que arrastra las suites de imagen, océano, territorio y riesgos.
- **Cómo se importa:** de forma perezosa, solo en `descargar`.
- **Límites:** las dependencias no llevan hash fijado (`--require-hashes`) y se ejecutan en el paso que tiene la
  clave del CDS. Es un riesgo aceptado para una prueba manual. Si la vía se adopta, hay que fijar los hashes.

## 5. Criterio para seguir o parar

- **Seguir** (y estudiar otra fuente reanalizada): las seis puertas pasan en al menos tres meses distintos de
  invierno, por ejemplo 2025-01, 2024-12 y 2025-03. Aun así, la vía actual solo se retira con decisión expresa del
  titular.
- **Parar:** si falla G1, G4 o G5 por diferencias de datos y no de configuración. También si el coste doble en el CDS
  (4 horas y 2 trabajos por mes) no compensa frente a la vía actual, que ya funciona.
- **Pendiente:** añadir «ERA5 en niveles de presión» a `SOURCE_CATALOG` (`src/knowledge_base.py`), con su licencia
  CC-BY, y aclarar la licencia de `era5land_pirineo`, que figura «por verificar». Va en un cambio aparte, porque
  toca `src/`.

## 6. Revisión independiente (16-12-2026)

La revisión no encontró ningún P0 ni ningún PASS falso con datos realistas. Se corrigieron estos hallazgos:

- **H2 · cerco de licencia incompleto:** ahora revisa todos los archivos versionados y el nombre del módulo.
- **H3 · celda ausente:** cuenta como hueco.
- **H4 · instantes sin dato:** se informa de los instantes comparados frente a los comunes.
- **H6 · falso FAIL de rumbo con poco viento:** la tolerancia depende de la velocidad.
- **H7 · instalación y tiempo:** se instala lo mínimo y el paso de descarga tiene un límite de 200 minutos.

Quedan abiertos:

- **H1 · CDS real:** no se ha ejecutado contra el CDS real, que aplica restricciones que la prueba sin red se salta.
  Tampoco se sabe qué rejilla devuelve el CDS para la caja ajustada.
- **H5 · huecos parciales:** `_media` exige u y v a la vez, mientras que la producción usa `nanmean` por componente.
  Sin huecos parciales no cambia nada.
- **H8 · instalación en el CI:** la instalación con Python 3.11 no se ha probado en GitHub Actions.
