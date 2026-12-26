# Albedo espectral de Col de Porte: control de calidad

Experimental. No calibra ningún modelo ni cambia avisos. Fuente: Picard, G., Arnaud, L. y Dumont, M. (2017), *Time-series of snow spectral albedo and superficial snow specific surface area and impurity content at Col de Porte, French Alps, 2014*, PANGAEA, [DOI 10.1594/PANGAEA.874272](https://doi.org/10.1594/PANGAEA.874272), licencia [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Las clasificaciones y los resúmenes de esta ficha son un derivado propio, no de los autores. Original archivado: `Calibrated_snow_surface_albedo.nc`, SHA-256 `630236e1c78e598e204fad0a331fa1d88c271918ce60091ef8c53e33be807c52`.

## Por qué estaba en cuarentena

El original tiene 846 espectros de 1480 longitudes de onda (enero a abril de 2014), y 381.036 de sus valores quedan fuera de 0–1. No se sabía si era un problema de lectura o del dato.

**Es del dato, no de la lectura.** No hay valores de relleno, el formato declara fracción y los espectros son suaves. Los valores imposibles se concentran en espectros enteros, casi todos por encima de 1.

**El proveedor no los filtró.** Su ficha dice que el archivo contiene el albedo calibrado con el sol a menos de 75° del cenit. Los controles de calidad que describe (error del ajuste y día despejado) se aplicaron solo a la tabla de superficie específica e impurezas.

**Causa posible de los casos extremos:** nieve sobre el sensor que mira al cielo. Recibiría menos luz de la real y el cociente saldría demasiado alto. Encaja con que ocurra en rachas de días y con que en 136 de los 285 espectros imposibles el infrarrojo salga más brillante que el visible. No explica todos y no se ha contrastado con el diario de la estación.

## Reglas

`scripts/nivo_albedo_qc.py` clasifica cada espectro. No corrige, recorta ni rellena nada.

| Estado | Motivo |
|---|---|
| Imposible | Algún valor fuera de 0–1 entre 400 y 900 nm |
| Dudoso | A 90 minutos o menos de un espectro con el visible por encima de 1,05 |
| Dudoso | Salto de más de 0,10 en el visible respecto a los válidos de ±3 h del mismo día |
| Dudoso | Forma impropia de la nieve: cociente 1030/870 nm fuera de 0,40–0,90, o 870 nm por encima del visible en más de un 5 % |
| Utilizable | Ninguno de los anteriores |

Los límites son criterios propios, no umbrales de los autores. Entre 900 y 1050 nm el ruido crece: ahí cada valor necesita además su propia comprobación de rango.

## Resultado

| Estado | Espectros |
|---|---:|
| Utilizable | 486 (57 %) |
| Dudoso | 75 (9 %) |
| Imposible | 285 (34 %) |

Hay espectros utilizables en 76 de los 103 días, y tres o más en 65. El detalle por espectro está en [`nivo-albedo-qc-20261225.json`](datos/geo-obs/nivo-albedo-qc-20261225.json).

**Los días perdidos no son al azar.** Faltan 27 días en rachas, probablemente de nevada, así que lo utilizable representa mal la nieve recién caída.

## Comparación con los autores: no superada

La [tabla de PANGAEA](https://doi.pangaea.de/10.1594/PANGAEA.874272?format=textfile) (SHA-256 `f0a516b064131da0572115c5da90ba5330b8a243d23b34c6a4ffee6a2b02fa29`) da las 1548 horas en que los autores aceptaron su ajuste. Las reglas y los límites se guardaron en el commit `1a51a61` antes de descargarla. La copia archivada el 22-12-2026 no servía: era una página web.

| Comprobación (321 horas coincidentes) | Resultado | Exigido | ¿Cumple? |
|---|---:|---:|---|
| No «imposible» | 89,1 % | 95 % | No |
| «Utilizable» | 79,8 % | 90 % | No |

**Veredicto: incoherente.** Y no parece que fallen las reglas: a horas que los autores dan por buenas, el archivo contiene albedos de 2 a 6, incompatibles con un ajuste de error menor de 0,022.

### Los dos ficheros están desfasados un día

Se repitió la comparación corriendo la tabla días enteros, sin tocar las reglas:

| Tabla corrida | Horas en el mismo segundo que un espectro | No «imposible» | «Utilizable» |
|---:|---:|---:|---:|
| −1 día | 35 | 85,4 % | 77,4 % |
| 0 | 31 | 89,1 % | 79,8 % |
| **+1 día** | **315** | **97,8 %** | **90,2 %** |
| +2 días | 27 | 92,1 % | 86,6 % |

**El desfase es seguro.** Con +1 día, las 315 horas emparejadas coinciden al segundo con un espectro, en los cuatro meses. Con cualquier otro desfase de hasta tres días son unas 30, lo esperable por azar.

**La fecha corrida es la de la tabla**, que marca el día anterior al real. Lo indican dos pruebas independientes.

**1. Ángulo solar.** El proveedor filtró a 75°, y ese corte se puede reconstruir:

- Con las fechas del archivo separa sin ningún fallo la primera medida de cada mañana de la que faltaría justo antes, a 75,05°. Retrasando el archivo un día hay al menos 2 fallos.
- Con sus propias fechas, 5 horas de la tabla superan ese corte. Corrida +1 día, ninguna.

Supone que el filtro se aplicó con la fecha real.

**2. Meteorología del lugar.** Los autores solo aceptaron días despejados. Se comparó con el reanálisis ERA5 en Col de Porte (consultado el 26-12-2026 en Open-Meteo):

| Tabla corrida | Precipitación media en las horas aceptadas | Relación entre horas aceptadas y tiempo seco |
|---:|---:|---:|
| −1 día | 0,086 mm/h | 0,32 |
| 0 | 0,056 mm/h | 0,45 |
| **+1 día** | **0,019 mm/h** | **0,65** |
| +2 días | 0,142 mm/h | 0,31 |

Al remuestrear por semanas, +1 día es el mejor desfase de la tabla el 92 % de las veces. El archivo de albedo encaja con la precipitación del mismo día (0,52) y del anterior (0,55), como cabe esperar si la nieve tarda en irse del sensor. ERA5 es un modelo con celdas de unos 25 km, no una medida en la estación.

Los autores no lo han confirmado.

**El veredicto no cambia.** Con +1 día se cumplirían los dos límites, pero el de «utilizable» por un solo espectro (284 de 315), y en enero se queda en el 57 %. Además, el desfase se encontró después de ver los datos.

## Límites

- **Las fechas de la tabla de los autores no deben usarse tal cual.** Hay que sumarles un día. Las del archivo de albedo son coherentes con el sol y con la meteorología.
- ERA5: contiene información modificada de Copernicus Climate Change Service (2014), vía Open-Meteo (CC BY 4.0).
- «Utilizable» significa que no hay señal de error, no que el valor sea correcto. Falta una medida independiente.
- Es un solo lugar (1325 m, Alpes franceses) y un solo invierno.
- No se ha aplicado el factor de escala de 0,943 que los autores estiman para su ajuste.
