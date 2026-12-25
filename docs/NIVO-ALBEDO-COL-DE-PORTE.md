# Albedo espectral de Col de Porte: control de calidad

Experimental. No calibra ningún modelo ni cambia avisos. Fuente: Picard, Arnaud y Dumont (2017), [DOI 10.1594/PANGAEA.874272](https://doi.org/10.1594/PANGAEA.874272), CC BY 3.0. Original archivado: `Calibrated_snow_surface_albedo.nc`, SHA-256 `630236e1c78e598e204fad0a331fa1d88c271918ce60091ef8c53e33be807c52`.

## Por qué estaba en cuarentena

El original tiene 846 espectros de 1480 longitudes de onda (enero a abril de 2014), y 381.036 de sus valores quedan fuera de 0–1. No se sabía si era un problema de lectura o del dato.

**Es del dato, no de la lectura.** No hay valores de relleno, el formato declara fracción y los espectros son suaves. Los valores imposibles se concentran en espectros enteros, casi todos por encima de 1.

**El proveedor no los filtró.** Su ficha dice que el archivo contiene el albedo calibrado con el sol a menos de 75° del cenit. Los controles de calidad que describe (error del ajuste y día despejado) se aplicaron solo a la tabla de superficie específica e impurezas.

**Causa probable:** nieve sobre el sensor que mira al cielo. Recibiría menos luz de la real y el cociente saldría demasiado alto. Encaja con que ocurra en rachas de días y con que el infrarrojo salga más brillante que el visible. Es una inferencia: no se ha contrastado con el diario de la estación.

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

## Comparación con los autores (pendiente)

La tabla de PANGAEA da las horas en que los autores aceptaron su ajuste. **Las reglas anteriores se fijaron sin haberla visto.** Serán coherentes si, con 100 coincidencias o más:

- al menos el 95 % de esas horas no es «imposible», y
- al menos el 90 % es «utilizable».

La tabla solo cubre días despejados, así que no juzga los demás. La copia archivada el 22-12-2026 no sirve: el servidor devolvió una página web en lugar de la tabla.

## Límites

- «Utilizable» significa que no hay señal de error, no que el valor sea correcto. Falta una medida independiente.
- Es un solo lugar (1325 m, Alpes franceses) y un solo invierno.
- No se ha aplicado el factor de escala de 0,943 que los autores estiman para su ajuste.
